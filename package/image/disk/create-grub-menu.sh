#!/bin/sh
# Write boot/grub/grub.cfg: load initldr if there is one, else the kernel, then
# each module listed in boot/modules.list (with what's after its name), in that
# order.
set -e

GRUB_CONF=boot/grub/grub.cfg

KERNEL=kernel.bin
[ ! -f boot/initldr.bin ] || KERNEL=initldr.bin

mkdir -p boot/grub

{
	echo "set timeout=0"
	echo "serial --unit=0 --speed=115200"
	echo "terminal_output console serial"
	echo "menuentry BFOS {"
	echo "	multiboot /boot/$KERNEL"
	while read -r m args; do
		[ -n "$m" ] || continue
		echo "	module /boot/$m $m${args:+ $args}"
	done < boot/modules.list
	echo "}"
} > "$GRUB_CONF"
