#!/bin/sh
# build.sh SOURCE WORK [make's arguments]: build all of BFOS for x86 (with MM), on BFOS. newlib's source is beside
# SOURCE, as it's big and isn't copied. What boots goes in WORK/root. What has been built already isn't built again. (../self.py runs it, and makes SOURCE)
from=$1 work=$2
shift 2
staging=$work/staging root=$work/root
mkdir -p "$staging/build" "$root/boot" || exit 1
[ -d "$work/src" ] || cp -r "$from" "$work/src" || exit 1
cp "$work/src/build/Makefile.common" "$staging/build/" || exit 1

failed() { # LOG NAME
	tail -n 15 "$1"
	echo "self: $2 FAILED"
	exit 1
}

# newlib (the options are package/newlib/newlib.lua's)
if [ ! -f "$work/newlib.built" ]; then
	mkdir -p "$work/newlib"
	cd "$work/newlib" || exit 1
	sh "$(dirname "$from")/newlib/newlib/configure" --build=i686-pc-bfos --host=i686-bfos --prefix=/usr --disable-multilib \
		--enable-newlib-retargetable-locking --disable-dependency-tracking CC=gcc AS=as AR=ar RANLIB=ranlib \
		CFLAGS="-O2 -g -ffreestanding -fno-stack-protector -fPIC -D_I386MACH_NEED_SOTYPE_FUNCTION \
-fomit-frame-pointer -fno-asynchronous-unwind-tables" > "$work/newlib.log" 2>&1 || failed "$work/newlib.log" newlib
	# (it runs another make for everything, which isn't told of -j by itself)
	make "MAKE=make $*" >> "$work/newlib.log" 2>&1 || failed "$work/newlib.log" newlib
	make "MAKE=make $*" install "tooldir=$staging" >> "$work/newlib.log" 2>&1 || failed "$work/newlib.log" newlib
	cd / || exit 1
	touch "$work/newlib.built"
	echo "built newlib"
fi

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
			DESTDIR="$dest" DEBUG=1 DEBUG_BOCHS=1 DEBUG_SCREEN=0 SHARED_LIBS=1 V=0 "$@" > "$work/$p.log" 2>&1 || failed "$work/$p.log" "$p"
	done
	touch "$work/$p.built"
	echo "built $p"
done
cp "$work/src/users/users.txt" "$root/boot/"
echo "self: built everything"
