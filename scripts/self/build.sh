#!/bin/sh
# build.sh SOURCE WORK [make's arguments]: build all of BFOS for x86 (with MM), on BFOS. What boots goes in
# WORK/root. What has been built already isn't built again. (../self.py runs it, and makes SOURCE)
from=$1 work=$2
shift 2
staging=$work/staging root=$work/root
mkdir -p "$staging/build" "$root/boot" || exit 1
[ -d "$work/src" ] || cp -r "$from" "$work/src" || exit 1
cp -r "$work/src/newlib/." "$staging/" || exit 1
cp "$work/src/build/Makefile.common" "$staging/build/" || exit 1
# (the libraries in the order that they need each other, and then anything)
for p in initldr mm lib libauth libdevmgr libvfs libthing libudp libconsole libvirtio libd \
		loader auth devmgr vfs console net cluster pci ide keyboard mouse rtl8139 e1000 virtio-net video serial \
		ramdisk floppy virtio-blk ahci fat ext2 iso9660 memfs test dtest ping pong sleep testconsole testthing \
		compliance crash libtest; do
	[ -f "$work/$p.built" ] && continue
	for target in all install install-dev; do
		[ $p.$target = libtest.install-dev ] && continue
		dest=$root
		[ $target = install-dev ] && dest=$staging
		make -C "$work/src/$p" $target ARCH=x86 BUILD_HELPERS="$staging/build/" GPREFIX= STAGING="$staging" \
			DESTDIR="$dest" DEBUG=1 DEBUG_BOCHS=1 DEBUG_SCREEN=0 SHARED_LIBS=1 V=0 "$@" > "$work/$p.log" 2>&1 || {
			tail -n 15 "$work/$p.log"
			echo "self: $p FAILED"
			exit 1
		}
	done
	touch "$work/$p.built"
	echo "built $p"
done
cp "$work/src/users/users.txt" "$root/boot/"
echo "self: built everything"
