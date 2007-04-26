#!/bin/bash
#
# Checks to run before every commit: lint the build scripts, build each
# system (bfos-x86; mm-x86 and mm-AMD64, a kernel of its own, which initldr loads) and boot
# it in qemu; the same for initldr on AMD64, with its test kernel; build mm-linux,
# MM as a Linux program, and run it.
# Everything runs in the build container (see build.sh).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== lint"
./build.sh --run sh -ec '
	shellcheck -x build.sh check-code.sh docker/entrypoint package/image/disk/create-grub-menu.sh
	luacheck -q config helpers package targets
	python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])" scripts/boot-test.py
'

# boot TARGET CONFIG LOGS MEMORY [OPTIONS]: boot the target's CD image
boot() {
	local image
	image=$(find output -path "*$1*/image/disk/*" -name boot.cd -newer config/buildsyspp.version 2> /dev/null | head -n 1)
	if [ -z "${image}" ]; then
		image=$(find output -path "*$1*/image/disk/*" -name boot.cd | head -n 1)
	fi
	[ -n "${image}" ] || { echo "check-code: no $1 boot.cd found under output/" >&2; return 1; }
	./build.sh --run python3 scripts/boot-test.py "${image}" --config "$2" --keep "$3" --memory "$4" "${@:5}"
}

echo "== build"
# --clean: rebuild every package from scratch, so nothing stale is tested.
# (One at a time: they share output/host.)
for target in bfos-x86 mm-x86 mm-AMD64 initldr-AMD64 mm-linux; do
	./build.sh "${target}" --quietly --clean
done

echo "== boot"
# (at the same time. With little memory, qemu's usual amount, and a lot: what the
# boot loader leaves behind in it depends on how much there is. mm-x86 has two
# processors, and one in mm-x86-one)
declare -A pids
for mb in 32 128 1024; do
	boot mm-x86 config/boot-test-mm-x86-smp.conf "output/boot-test-mm-x86-${mb}" "${mb}" > "output/check-mm-x86-${mb}.log" 2>&1 &
	pids[mm-x86-${mb}]=$!
	boot initldr-AMD64 config/boot-test-initldr-AMD64.conf "output/boot-test-initldr-AMD64-${mb}" "${mb}" > "output/check-initldr-AMD64-${mb}.log" 2>&1 &
	pids[initldr-AMD64-${mb}]=$!
	[ "${mb}" = 128 ] && continue
	boot bfos-x86 config/boot-test.conf "output/boot-test-${mb}" "${mb}" > "output/check-bfos-x86-${mb}.log" 2>&1 &
	pids[bfos-x86-${mb}]=$!
done
boot mm-x86 config/boot-test-mm-x86.conf output/boot-test-mm-x86-one 128 > output/check-mm-x86-one.log 2>&1 &
pids[mm-x86-one]=$!
# (everything it installs: there may be tests)
./build.sh --run python3 scripts/boot-test.py --linux output/mm-linux/mm/new/install/boot/* \
	--config config/boot-test-mm.conf --keep output/boot-test-mm > output/check-mm.log 2>&1 &
pids[mm]=$!
status=0
boot bfos-x86 config/boot-test.conf output/boot-test 128 || status=1
for os in bfos-x86-32 bfos-x86-1024 mm mm-x86-one mm-x86-32 mm-x86-128 mm-x86-1024 \
	initldr-AMD64-32 initldr-AMD64-128 initldr-AMD64-1024; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== boot ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# (after those, as it's a lot to run at once)
for mb in 32 128 1024; do
	boot mm-AMD64 config/boot-test-mm-x86-smp.conf "output/boot-test-mm-AMD64-${mb}" "${mb}" --machine x86_64 > "output/check-mm-AMD64-${mb}.log" 2>&1 &
	pids[mm-AMD64-${mb}]=$!
done
boot mm-AMD64 config/boot-test-mm-x86.conf output/boot-test-mm-AMD64-one 128 --machine x86_64 > output/check-mm-AMD64-one.log 2>&1 &
pids[mm-AMD64-one]=$!
for os in mm-AMD64-one mm-AMD64-32 mm-AMD64-128 mm-AMD64-1024; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== boot ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
[ "${status}" = 0 ] && echo "check-code: PASS"
exit "${status}"
