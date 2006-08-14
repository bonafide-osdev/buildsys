#!/bin/bash
#
# Checks to run before every commit: lint the build scripts, build each
# system (bfos-x86; mno-x86, npm-x86 and mm-x86, kernels of their own) and boot
# it in qemu; build mm-linux, a kernel that's a Linux program, and run it.
# Everything runs in the build container (see build.sh).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== lint"
./build.sh --run sh -ec '
	shellcheck -x build.sh check-code.sh docker/entrypoint package/image/disk/create-grub-menu.sh
	luacheck -q config helpers package targets
	python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])" scripts/boot-test.py
'

# boot TARGET CONFIG LOGS: boot the target's CD image
boot() {
	local image
	image=$(find output -path "*$1*/image/disk/*" -name boot.cd -newer config/buildsyspp.version 2> /dev/null | head -n 1)
	if [ -z "${image}" ]; then
		image=$(find output -path "*$1*/image/disk/*" -name boot.cd | head -n 1)
	fi
	[ -n "${image}" ] || { echo "check-code: no $1 boot.cd found under output/" >&2; return 1; }
	./build.sh --run python3 scripts/boot-test.py "${image}" --config "$2" --keep "$3"
}

echo "== build"
# --clean: rebuild every package from scratch, so nothing stale is tested.
# (One at a time: they share output/host.)
for target in bfos-x86 mno-x86 npm-x86 mm-x86 mm-linux; do
	./build.sh "${target}" --quietly --clean
done

echo "== boot"
# (at the same time)
declare -A pids
for os in mno npm mm-x86; do
	boot "${os%-x86}-x86" "config/boot-test-${os}.conf" "output/boot-test-${os}" > "output/check-${os}.log" 2>&1 &
	pids[${os}]=$!
done
# (everything it installs: there may be tests)
./build.sh --run python3 scripts/boot-test.py --linux output/mm-linux/mm/new/install/boot/* \
	--config config/boot-test-mm.conf --keep output/boot-test-mm > output/check-mm.log 2>&1 &
pids[mm]=$!
status=0
boot bfos-x86 config/boot-test.conf output/boot-test || status=1
for os in mm mm-x86 mno npm; do
	wait "${pids[${os}]}" || status=1
	echo "== boot ${os}"
	cat "output/check-${os}.log"
done
exit "${status}"
