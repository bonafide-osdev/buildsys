#!/bin/bash
#
# Checks to run before every commit: lint the build scripts, build each
# system (bfos-x86 and bfos-AMD64, whose kernel is MM; npm-x86, with the other one) and boot
# it in qemu; the same for initldr on AMD64, with its test kernel; build mm-linux,
# MM as a Linux program, and run it.
# Everything runs in the build container (see build.sh).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== lint"
./build.sh --run sh -ec '
	shellcheck -x build.sh check-code.sh docker/entrypoint package/image/disk/create-grub-menu.sh
	luacheck -q config helpers package targets
	python3 -c "import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]" scripts/*.py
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
for target in bfos-x86 bfos-AMD64 npm-x86 initldr-AMD64 mm-linux; do
	./build.sh "${target}" --quietly --clean
done

echo "== boot"
# (at the same time. With little memory, qemu's usual amount, and a lot: what the
# boot loader leaves behind in it depends on how much there is. bfos-x86 has two
# processors, and one in bfos-x86-one. So does npm-x86, though NPM only uses the first)
declare -A pids
for mb in 32 128 1024; do
	boot bfos-x86 config/boot-test.conf "output/boot-test-bfos-x86-${mb}" "${mb}" > "output/check-bfos-x86-${mb}.log" 2>&1 &
	pids[bfos-x86-${mb}]=$!
	boot initldr-AMD64 config/boot-test-initldr-AMD64.conf "output/boot-test-initldr-AMD64-${mb}" "${mb}" > "output/check-initldr-AMD64-${mb}.log" 2>&1 &
	pids[initldr-AMD64-${mb}]=$!
	[ "${mb}" = 128 ] && continue
	boot npm-x86 config/boot-test-npm.conf "output/boot-test-npm-x86-${mb}" "${mb}" > "output/check-npm-x86-${mb}.log" 2>&1 &
	pids[npm-x86-${mb}]=$!
done
boot bfos-x86 config/boot-test-one.conf output/boot-test-bfos-x86-one 128 > output/check-bfos-x86-one.log 2>&1 &
pids[bfos-x86-one]=$!
boot npm-x86 config/boot-test-npm-one.conf output/boot-test-npm-x86-one 128 > output/check-npm-x86-one.log 2>&1 &
pids[npm-x86-one]=$!
# (everything it installs: there may be tests)
./build.sh --run python3 scripts/boot-test.py --linux output/mm-linux/mm/new/install/boot/* \
	--config config/boot-test-mm.conf --keep output/boot-test-mm > output/check-mm.log 2>&1 &
pids[mm]=$!
status=0
boot npm-x86 config/boot-test-npm.conf output/boot-test-npm-x86-128 128 || status=1
for os in npm-x86-32 npm-x86-1024 npm-x86-one mm bfos-x86-one bfos-x86-32 bfos-x86-128 bfos-x86-1024 \
	initldr-AMD64-32 initldr-AMD64-128 initldr-AMD64-1024; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== boot ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# (after those, as it's a lot to run at once)
for mb in 32 128 1024; do
	boot bfos-AMD64 config/boot-test.conf "output/boot-test-bfos-AMD64-${mb}" "${mb}" --machine x86_64 > "output/check-bfos-AMD64-${mb}.log" 2>&1 &
	pids[bfos-AMD64-${mb}]=$!
done
boot bfos-AMD64 config/boot-test-one.conf output/boot-test-bfos-AMD64-one 128 --machine x86_64 > output/check-bfos-AMD64-one.log 2>&1 &
pids[bfos-AMD64-one]=$!
# (each user has their own mount points)
boot bfos-AMD64 config/boot-test-users.conf output/boot-test-bfos-AMD64-users 128 --machine x86_64 > output/check-bfos-AMD64-users.log 2>&1 &
pids[bfos-AMD64-users]=$!
for os in bfos-x86 npm-x86; do
	boot "${os}" config/boot-test-users.conf "output/boot-test-${os}-users" 128 > "output/check-${os}-users.log" 2>&1 &
	pids[${os}-users]=$!
done
for os in bfos-AMD64-one bfos-AMD64-32 bfos-AMD64-128 bfos-AMD64-1024 \
	bfos-AMD64-users bfos-x86-users npm-x86-users; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== boot ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# (after those too: FAT32 and long names, and ext2)
for os in bfos-x86 npm-x86; do
	for fs in fat ext2; do
		boot "${os}" "config/boot-test-${fs}.conf" "output/boot-test-${os}-${fs}" 128 > "output/check-${os}-${fs}.log" 2>&1 &
		pids[${os}-${fs}]=$!
	done
	# (CDs, which are taken out and put in)
	./build.sh --run python3 scripts/discs.py "output/${os}/install/boot.cd" \
		--keep "output/discs-${os}" > "output/check-${os}-discs.log" 2>&1 &
	pids[${os}-discs]=$!
done
for os in bfos-x86-fat npm-x86-fat bfos-x86-ext2 npm-x86-ext2 bfos-x86-discs npm-x86-discs; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== boot ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# Two machines at once, with a network to themselves
for os in bfos-x86 npm-x86; do
	kernel=mm
	[ "${os}" = npm-x86 ] && kernel=npm
	./build.sh --run python3 scripts/two-machines.py "output/${os}/install/boot.cd" --kernel "${kernel}" \
		--keep "output/two-machines-${os}" > "output/check-${os}-two.log" 2>&1 &
	pids[${os}-two]=$!
done
# (and shared libraries that are on disks, and a lot of programs)
for os in bfos-x86 npm-x86 bfos-AMD64; do
	machine=i386
	[ "${os}" = bfos-AMD64 ] && machine=x86_64
	# (NPM doesn't refuse memory that it hasn't got yet)
	hungry=()
	[ "${os}" = npm-x86 ] || hungry=(--hungry --memory 32)
	./build.sh --run python3 scripts/libs.py "output/${os}/install/boot.cd" --machine "${machine}" "${hungry[@]}" \
		--keep "output/libs-${os}" > "output/check-${os}-libs.log" 2>&1 &
	pids[${os}-libs]=$!
done
for os in bfos-x86-two npm-x86-two bfos-x86-libs npm-x86-libs bfos-AMD64-libs; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# (and the standard socket calls, with real servers)
for os in bfos-x86 npm-x86 bfos-AMD64; do
	machine=i386
	[ "${os}" = bfos-AMD64 ] && machine=x86_64
	./build.sh --run python3 scripts/sockets.py "output/${os}/install/boot.cd" --machine "${machine}" \
		--keep "output/sockets-${os}" > "output/check-${os}-sockets.log" 2>&1 &
	pids[${os}-sockets]=$!
done
for os in bfos-x86 npm-x86; do # (and with packets that nothing honest would send)
	./build.sh --run python3 scripts/packets.py "output/${os}/install/boot.cd" \
		--keep "output/packets-${os}" > "output/check-${os}-packets.log" 2>&1 &
	pids[${os}-packets]=$!
done
for os in bfos-x86-sockets npm-x86-sockets bfos-AMD64-sockets bfos-x86-packets npm-x86-packets; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# (and programs that crash starts: their arguments, what they say, Ctrl-C, and ping)
for os in bfos-x86 npm-x86 bfos-AMD64; do
	machine=i386
	[ "${os}" = bfos-AMD64 ] && machine=x86_64
	./build.sh --run python3 scripts/programs.py "output/${os}/install/boot.cd" --machine "${machine}" \
		--keep "output/programs-${os}" > "output/check-${os}-programs.log" 2>&1 &
	pids[${os}-programs]=$!
done
for os in bfos-x86-programs npm-x86-programs bfos-AMD64-programs; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# (the same on several processors, which is only MM)
for os in bfos-x86 bfos-AMD64; do
	machine=i386
	[ "${os}" = bfos-AMD64 ] && machine=x86_64
	./build.sh --run python3 scripts/programs.py "output/${os}/install/boot.cd" --machine "${machine}" \
		--processors 4 --keep "output/programs-${os}-smp" > "output/check-${os}-smp.log" 2>&1 &
	pids[${os}-smp]=$!
done
for os in bfos-x86-smp bfos-AMD64-smp; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# and three with NPM, whose network isn't very good
if ./build.sh --run python3 scripts/two-machines.py output/npm-x86/install/boot.cd --kernel npm --three \
	--loss 5 --keep output/three-machines-npm-x86 > output/check-npm-x86-three.log 2>&1; then
	echo "== npm-x86-three: PASS"
else
	echo "== npm-x86-three: FAIL"
	cat output/check-npm-x86-three.log
	status=1
fi
[ "${status}" = 0 ] && echo "check-code: PASS"
exit "${status}"
