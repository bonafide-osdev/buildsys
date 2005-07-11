#!/bin/bash
#
# Checks to run before every commit: lint the build scripts, build the
# ostest-x86 target and boot it in qemu (bfos-x86 is checked on the claude
# branch: nothing here changes it). Everything runs in the build
# container (see build.sh).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== lint"
./build.sh --run sh -ec '
	shellcheck -x build.sh check-code.sh docker/entrypoint package/image/disk/create-grub-menu.sh
	luacheck -q config helpers package targets
	python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])" scripts/boot-test.py
'

echo "== build"
# --clean: rebuild every package from scratch, so nothing stale is tested
./build.sh ostest-x86 --quietly --clean

echo "== boot"
image=$(find output -path "*ostest*/image/disk/*" -name boot.cd -newer config/buildsyspp.version 2> /dev/null | head -n 1)
if [ -z "${image}" ]; then
	image=$(find output -path "*ostest*/image/disk/*" -name boot.cd | head -n 1)
fi
[ -n "${image}" ] || { echo "check-code: no boot.cd found under output/" >&2; exit 1; }
./build.sh --run python3 scripts/boot-test.py --config config/boot-test-ostest.conf "${image}" --keep output/boot-test-ostest
