#!/bin/sh
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
# Write boot/grub/grub.cfg: load initldr if there is one, else the kernel, then
# each module that's listed (with what's after its name), in that order.
# The lists are boot/sets/NAME, which start with a title, for each name in
# boot/sets/list. (With "graphics" after its name, GRUB sets a graphics mode for
# it: the best one that the screen has.) If there aren't any it's just boot/modules.list.
set -e

GRUB_CONF=boot/grub/grub.cfg

KERNEL=kernel.bin
[ ! -f boot/initldr.bin ] || KERNEL=initldr.bin

mkdir -p boot/grub

# NAME TITLE [graphics]: an entry, for the list on stdin
entry() {
	echo "menuentry \"$2\" --id $1 {"
	[ "$3" != graphics ] || echo "	insmod vbe"
	echo "	multiboot /boot/$KERNEL"
	# (after that, as it sets this to what the kernel would like)
	[ "$3" != graphics ] || echo "	set gfxpayload=auto"
	while read -r m args; do
		[ -n "$m" ] || continue
		echo "	module /boot/$m $m${args:+ $args}"
	done
	echo "}"
}

{
	echo "set timeout=0"
	echo "serial --unit=0 --speed=115200"
	echo "terminal_output console serial"
	if [ -f boot/sets/list ]; then
		# (the machine's version can say which, and then there's no need to ask)
		echo "set default=0"
		echo "set timeout=3"
		echo "insmod smbios"
		echo "smbios --type 1 --get-string 6 --set version"
		while read -r name _; do
			echo "if [ \"\$version\" = \"bfos-$name\" ]; then set default=$name; set timeout=0; fi"
		done < boot/sets/list
		while read -r name options; do
			{ read -r title; entry "$name" "$title" "$options"; } < "boot/sets/$name"
		done < boot/sets/list
	else
		entry bfos BFOS < boot/modules.list
	fi
} > "$GRUB_CONF"
