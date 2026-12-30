#!/bin/bash
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
#
# Build BFOS with buildsyspp inside the build container.
#
#   ./build.sh [target] [buildsyspp options...] [-- feature=value...]
#   ./build.sh --shell        open a shell in the build container
#   ./build.sh --run CMD...   run a command in the build container
#   ./build.sh --xwm CMD...   run a command in one that also has xw-server (see scripts/xwm)
#   ./build.sh --image        build the container if needed and print its name
#
# target defaults to bfos-x86 (targets/bfos-x86.lua).
#
# Environment:
#   BFOS_REPOS  directory holding local clones of the component repositories
#               (one directory per repository, named like the repository).
#               When set, components are fetched from there instead of
#               github.com.
#   BFOS_KVM    0: the tests don't use KVM, even if there is a /dev/kvm (which
#               is much faster, but its timing isn't the same).
set -euo pipefail

TOP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "${TOP}"

# shellcheck source=config/buildsyspp.version
. config/buildsyspp.version

die() {
	echo "build.sh: $*" >&2
	exit 1
}

# --- Build container -------------------------------------------------------
for t in i686-elf x86_64-elf; do
	[ -f "docker/toolchains/toolchain-$t.tar.xz" ] ||
		die "no $t toolchain in docker/toolchains/ (build toolchain/$t.config with crosstool-ng and copy toolchain-$t.tar.xz here)"
done

image_id() {
	# Tag the image by the content of its build context, so a change to the
	# Dockerfile or the toolchain gives a new image.
	(cd docker && find . -type f ! -name .gitignore -print0 | sort -z |
		xargs -0 sha256sum | sha256sum | cut -c1-16)
}
IMAGE="bfos-build:$(image_id)"
if ! docker image inspect "${IMAGE}" > /dev/null 2>&1; then
	echo "build.sh: building container ${IMAGE}"
	docker build -t "${IMAGE}" docker
fi
if [ "${1:-}" = "--image" ]; then
	echo "${IMAGE}"
	exit
fi

# --- buildsyspp ------------------------------------------------------------
BSPP="${TOP}/tools/buildsyspp"
if [ ! -d "${BSPP}/.git" ]; then
	mkdir -p tools
	git clone -q "${BUILDSYSPP_URL}" "${BSPP}"
fi
if [ "$(git -C "${BSPP}" rev-parse HEAD)" != "${BUILDSYSPP_COMMIT}" ]; then
	git -C "${BSPP}" cat-file -e "${BUILDSYSPP_COMMIT}^{commit}" 2> /dev/null ||
		git -C "${BSPP}" fetch -q origin
	git -C "${BSPP}" checkout -q --force --detach "${BUILDSYSPP_COMMIT}"
fi
# Our fixes, which upstream doesn't have yet (see docs/buildsyspp.md)
BSPP_VERSION="${BUILDSYSPP_COMMIT} $(cat patches/buildsyspp/*.patch | sha256sum | cut -c1-16)"
if [ "$(cat "${BSPP}/.patched" 2> /dev/null)" != "${BSPP_VERSION}" ]; then
	git -C "${BSPP}" checkout -q --force --detach "${BUILDSYSPP_COMMIT}"
	for p in "${TOP}"/patches/buildsyspp/*.patch; do
		git -C "${BSPP}" apply "$p"
	done
	echo "${BSPP_VERSION}" > "${BSPP}/.patched"
fi

# --- Run -------------------------------------------------------------------
REPOS=${BFOS_REPOS:-}

DOCKER_ARGS=(
	--rm --init
	-e BUILD_UID="$(id -u)" -e BUILD_GID="$(id -g)"
	-e HOME=/tmp/home
	-v "${TOP}:${TOP}" -w "${TOP}"
)
[ -t 0 ] && DOCKER_ARGS+=(-it)
if [ -c /dev/kvm ] && [ "${BFOS_KVM:-1}" != 0 ]; then
	DOCKER_ARGS+=(--device /dev/kvm -e KVM_GID="$(stat -c %g /dev/kvm)")
fi
if [ -n "${REPOS}" ]; then
	DOCKER_ARGS+=(-v "$(cd "${REPOS}" && pwd):/repos:ro")
fi
if [ -d "${HOME}/.ssh" ]; then
	DOCKER_ARGS+=(-v "${HOME}/.ssh:/tmp/home/.ssh:ro")
fi
if [ -n "${SSH_AUTH_SOCK:-}" ]; then
	DOCKER_ARGS+=(-v "${SSH_AUTH_SOCK}:/tmp/ssh-agent" -e SSH_AUTH_SOCK=/tmp/ssh-agent)
fi

in_container() {
	docker run "${DOCKER_ARGS[@]}" "${IMAGE}" "$@"
}

case "${1:-}" in
--shell)
	in_container /bin/bash
	exit
	;;
--run)
	shift
	in_container "$@"
	exit
	;;
--xwm)
	shift
	XWM="bfos-xwm:$(cat scripts/xwm/* <(echo "${IMAGE}") | sha256sum | cut -c1-16)"
	if ! docker image inspect "${XWM}" > /dev/null 2>&1; then
		echo "build.sh: building container ${XWM}"
		docker build -t "${XWM}" --build-arg "BASE=${IMAGE}" scripts/xwm
	fi
	IMAGE=${XWM}
	in_container "$@"
	exit
	;;
esac

TARGET=bfos-x86
if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then
	TARGET=$1
	shift
fi
[ -f "targets/${TARGET}.lua" ] || die "unknown target ${TARGET}"

# Pass buildsyspp options through, and add our features after any "--".
# (--keep-going: when one package fails, let those that are being built finish)
OPTS=(--keep-going)
FEATURES=()
seen_dashdash=0
for a in "$@"; do
	if [ "${seen_dashdash}" = 1 ]; then
		FEATURES+=("$a")
	elif [ "$a" = "--" ]; then
		seen_dashdash=1
	else
		OPTS+=("$a")
	fi
done
[ -n "${REPOS}" ] && FEATURES+=("local-repos=/repos")
FEATURES+=("job-limit=$(nproc)")

# The script runs in the container, so its variables are expanded there.
# shellcheck disable=SC2016
in_container /bin/bash -ec '
	commit=$1
	shift
	bspp=tools/buildsyspp
	if [ ! -x "$bspp/buildsys" ] || [ "$(cat "$bspp/.built" 2>/dev/null)" != "$commit" ]; then
		make -C "$bspp" clean > /dev/null 2>&1 || true
		make -C "$bspp" -j"$(nproc)" buildsys
		echo "$commit" > "$bspp/.built"
	fi
	exec "$bspp/buildsys" "$@"
' build "${BSPP_VERSION}" "targets/${TARGET}.lua" "${OPTS[@]}" -- "${FEATURES[@]}"
