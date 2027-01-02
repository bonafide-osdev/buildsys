#!/bin/bash
# SPDX-FileCopyrightText: 2026-2027 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
#
# Checks to run before every commit: lint the build scripts, build each
# system (bfos-x86 and bfos-AMD64, whose kernel is MM; npm-x86, with the other one) and boot
# it in qemu; the same for initldr on AMD64, with its test kernel; build mm-linux,
# MM as a Linux program, and run it. No program can have code and data in one page.
# Everything runs in the build container (see build.sh).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== lint"
./build.sh --run sh -ec '
	shellcheck -x build.sh check-code.sh docker/entrypoint package/image/disk/create-grub-menu.sh package/tools/buildsyspp/example/try.sh package/tools/git/example/try.sh package/tools/curl/wget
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

echo "== ahci with a pretend controller"
./build.sh --run output/bfos-x86/ahci/work/ahci/test/go.sh output/bfos-x86/lib/work/lib/include /tmp/ahci-test 1 30 \
	> output/check-ahci.log 2>&1 || { tail -n 40 output/check-ahci.log; echo "check-code: ahci: FAIL" >&2; exit 1; }

echo "== vfs with damaged partition tables"
./build.sh --run output/bfos-x86/vfs/work/vfs/test/go.sh output/bfos-x86/lib/work/lib/include /tmp/vfs-test 1 20 \
	> output/check-vfs.log 2>&1 || { tail -n 40 output/check-vfs.log; echo "check-code: vfs: FAIL" >&2; exit 1; }

echo "== what USB mice say about themselves"
./build.sh --run output/bfos-x86/usb-mouse/work/usb-mouse/test/go.sh /tmp/mouse-test \
	> output/check-usb-mouse.log 2>&1 || { tail -n 40 output/check-usb-mouse.log; echo "check-code: usb-mouse: FAIL" >&2; exit 1; }

echo "== graphics-engine"
./build.sh --run output/bfos-x86/graphics-engine/work/graphics-engine/test/go.sh output/bfos-x86/lib/work/lib/include \
	output/bfos-x86/libdraw/work/libdraw /tmp/ge-test 1 100000 \
	> output/check-graphics-engine.log 2>&1 || { tail -n 40 output/check-graphics-engine.log; echo "check-code: graphics-engine: FAIL" >&2; exit 1; }
# (this makes the container that has xw-server too)
./build.sh --xwm python3 output/bfos-x86/graphics-engine/work/graphics-engine/test/xwm.py \
	output/bfos-x86/lib/work/lib/include/graphics/xwm.h /xwm/common/wire.hpp /tmp/xwm-test \
	> output/check-xwm.log 2>&1 || { tail -n 40 output/check-xwm.log; echo "check-code: xwm.h: FAIL" >&2; exit 1; }

echo "== console's sizes"
./build.sh --run output/bfos-x86/console/work/console/test/go.sh output/bfos-x86/lib/work/lib/include /tmp/console-test 1 500 \
	> output/check-console.log 2>&1 || { tail -n 40 output/check-console.log; echo "check-code: console: FAIL" >&2; exit 1; }

echo "== session"
./build.sh --run output/bfos-x86/session/work/session/test/go.sh output/bfos-x86/lib/work/lib/include \
	output/bfos-x86/libdraw/work/libdraw /tmp/session-test 1 100000 \
	> output/check-session.log 2>&1 || { tail -n 40 output/check-session.log; echo "check-code: session: FAIL" >&2; exit 1; }

echo "== ext3's journal"
printf '%s\n' 1 2 | xargs -P 2 -I SEED ./build.sh --run output/bfos-x86/ext2/work/ext2/test/go.sh \
	output/bfos-x86/lib/work/lib/include /tmp/ext3-test SEED 30 > output/check-ext3.log 2>&1 \
	|| { tail -n 40 output/check-ext3.log; echo "check-code: ext3: FAIL" >&2; exit 1; }

echo "== remote"
./build.sh --run output/bfos-x86/remote/work/remote/test/go.sh output/bfos-x86/mbedtls/work/mbedtls-4.1.2 /tmp/remote-test 1 \
	> output/check-remote.log 2>&1 || { tail -n 40 output/check-remote.log; echo "check-code: remote: FAIL" >&2; exit 1; }

echo "== libdraw"
./build.sh --run output/bfos-x86/libdraw/work/libdraw/test/go.sh output/bfos-x86/lib/work/lib/include /tmp/draw-test \
	> output/check-libdraw.log 2>&1 || { tail -n 40 output/check-libdraw.log; echo "check-code: libdraw: FAIL" >&2; exit 1; }

echo "== libwidget"
./build.sh --run output/bfos-x86/libwidget/work/libwidget/test/go.sh output/bfos-x86/lib/work/lib/include \
	output/bfos-x86/libdraw/work/libdraw /tmp/widget-test 1 40000 \
	> output/check-libwidget.log 2>&1 || { tail -n 40 output/check-libwidget.log; echo "check-code: libwidget: FAIL" >&2; exit 1; }

echo "== pages"
./build.sh --run python3 scripts/pages.py bfos-x86 bfos-AMD64 npm-x86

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
# (after those too: FAT32 and long names, ext2, and symbolic links)
for os in bfos-x86 npm-x86; do
	for fs in fat ext2 links; do
		boot "${os}" "config/boot-test-${fs}.conf" "output/boot-test-${os}-${fs}" 128 > "output/check-${os}-${fs}.log" 2>&1 &
		pids[${os}-${fs}]=$!
	done
done
for os in bfos-x86-fat npm-x86-fat bfos-x86-ext2 npm-x86-ext2 \
	bfos-x86-links npm-x86-links; do
	if wait "${pids[${os}]}"; then result=PASS; else result=FAIL; status=1; fi
	echo "== boot ${os}: ${result}"
	[ "${result}" = PASS ] || cat "output/check-${os}.log"
done
# The rest are scripts, which start machines with only the programs that they need (see
# helpers/programs.lua), four at a time
# shellcheck disable=SC2317 # (xargs runs it)
script() { # NAME TARGET SCRIPT ARGS...
	local machine=()
	local run=--run
	[ "$2" = bfos-AMD64 ] && machine=(--machine x86_64)
	[ "$3" = windows ] && run=--xwm
	if ./build.sh "${run}" python3 "scripts/$3.py" "output/$2/install/boot.cd" "${machine[@]}" \
		--keep "output/$3-$1" "${@:4}" > "output/check-$1-$3.log" 2>&1; then
		echo "== $1-$3: PASS"
	else
		echo "== $1-$3: FAIL"
		cat "output/check-$1-$3.log"
		return 1
	fi
}
export -f script
# (the longest ones first. xargs fails if any of them does)
xargs -P 4 -I{} bash -c 'script {}' << EOF || status=1
three npm-x86 two-machines --kernel npm --three --loss 5
npm-x86 npm-x86 two-machines --kernel npm
bfos-x86-smp bfos-x86 programs --processors 4
bfos-AMD64-smp bfos-AMD64 programs --processors 4
bfos-x86 bfos-x86 programs
npm-x86 npm-x86 programs
bfos-AMD64 bfos-AMD64 programs
bfos-x86 bfos-x86 two-machines --kernel mm
bfos-x86-harddisk bfos-x86 programs --harddisk bfos-x86
npm-x86-harddisk npm-x86 programs --harddisk npm-x86
bfos-x86-smp bfos-x86 usb --processors 4
bfos-AMD64 bfos-AMD64 usb --processors 2
npm-x86 npm-x86 usb
bfos-x86-uhci bfos-x86 usb --controller uhci
npm-x86-uhci npm-x86 usb --controller uhci
bfos-x86-ehci bfos-x86 usb --controller ehci --processors 4
bfos-AMD64-ehci bfos-AMD64 usb --controller ehci --processors 2
npm-x86-ehci npm-x86 usb --controller ehci
bfos-x86-smp bfos-x86 drivers --processors 4 --card rtl8139
bfos-AMD64 bfos-AMD64 drivers --processors 2
npm-x86 npm-x86 drivers --card virtio-net-pci
bfos-AMD64-e1000e bfos-AMD64 drivers --processors 2 --card e1000e
bfos-x86-smp bfos-x86 sata --processors 4
bfos-x86-q35 bfos-x86 sata --q35
bfos-AMD64 bfos-AMD64 sata --processors 4
npm-x86 npm-x86 sata
bfos-x86-smp bfos-x86 nvme --processors 4
bfos-AMD64 bfos-AMD64 nvme --processors 2
npm-x86 npm-x86 nvme
bfos-x86-high bfos-x86 nvme --high
bfos-AMD64-high bfos-AMD64 nvme --high --processors 4
npm-x86-high npm-x86 nvme --high
bfos-x86-smp bfos-x86 partitions --processors 4
bfos-AMD64 bfos-AMD64 partitions --processors 2
npm-x86 npm-x86 partitions
bfos-x86 bfos-x86 journal output/bfos-x86/ext2/work/ext2/test/test.py
bfos-AMD64 bfos-AMD64 journal output/bfos-x86/ext2/work/ext2/test/test.py
npm-x86 npm-x86 journal output/bfos-x86/ext2/work/ext2/test/test.py
bfos-x86 bfos-x86 owners
bfos-AMD64 bfos-AMD64 owners
npm-x86 npm-x86 owners
bfos-x86 bfos-x86 packets
npm-x86 npm-x86 packets
bfos-x86 bfos-x86 discs
npm-x86 npm-x86 discs
bfos-x86 bfos-x86 libs --hungry --memory 32
npm-x86 npm-x86 libs
bfos-AMD64 bfos-AMD64 libs --hungry --memory 32
bfos-x86 bfos-x86 sockets
npm-x86 npm-x86 sockets
bfos-AMD64 bfos-AMD64 sockets
bfos-x86-rtl8139 bfos-x86 sockets --card rtl8139
npm-x86-rtl8139 npm-x86 sockets --card rtl8139
bfos-AMD64-virtio bfos-AMD64 sockets --card virtio-net-pci
bfos-x86-e1000e bfos-x86 sockets --card e1000e
npm-x86-e1000e npm-x86 sockets --card e1000e
npm-x86-virtio npm-x86 sockets --card virtio-net-pci
bfos-x86-smp bfos-x86 login output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 login output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
npm-x86 npm-x86 login output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86 bfos-x86 graphics output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-AMD64 bfos-AMD64 graphics output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
npm-x86 npm-x86 graphics output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86 bfos-x86 windows output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-AMD64 bfos-AMD64 windows output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
npm-x86 npm-x86 windows output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86-smp bfos-x86 session output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 session output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 2
npm-x86 npm-x86 session output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86 bfos-x86 terminal output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-AMD64 bfos-AMD64 terminal output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
npm-x86 npm-x86 terminal output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86-smp bfos-x86 seats output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 seats output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
npm-x86 npm-x86 seats output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86-smp bfos-x86 locking output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 locking output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
npm-x86 npm-x86 locking output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86-smp bfos-x86 engine output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 engine output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
npm-x86 npm-x86 engine output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86-smp bfos-x86 remote output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 remote output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --cpu core2duo
npm-x86 npm-x86 remote output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --cpu core2duo
bfos-x86-smp bfos-x86 widgets output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf --processors 4
bfos-AMD64 bfos-AMD64 widgets output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
npm-x86 npm-x86 widgets output/bfos-x86/libdraw/work/libdraw/font/spleen-8x16.bdf
bfos-x86 bfos-x86 input
bfos-AMD64 bfos-AMD64 input
npm-x86 npm-x86 input
bfos-x86 bfos-x86 sets
npm-x86 npm-x86 sets
EOF
[ "${status}" = 0 ] && echo "check-code: PASS"
exit "${status}"
