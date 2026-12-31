#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Make a hard disk that starts BFOS: GRUB, and an ext2 partition with what's on the CD.

./build.sh --run python3 scripts/harddisk.py IMAGE [--target bfos-x86] [--size MB]

BFOS can write to it, so it can replace what it starts next time (see self.py). Everything that GRUB needs is
in front of the partition, but for the menu, which is boot/grub/grub.cfg.
"""
import argparse
import glob
import importlib.util
import os
import struct
import subprocess
import tempfile

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRUB = "/usr/lib/grub/i386-pc"
MODULES = ("biosdisk part_msdos ext2 normal multiboot configfile echo test serial terminal smbios halt reboot").split()
SECTOR = 512
START = 2048  # where the partition is, in sectors
CODE = 440  # how much of the first sector is GRUB's (the partitions are after it)

spec = importlib.util.spec_from_file_location("boot_test", os.path.join(TOP, "scripts", "boot-test.py"))
boot_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot_test)


def run(*args, **more):
    subprocess.run(args, check=True, **more)


def make(image, root, size=64):
    """root has what's to go on it, with a menu. size is in MB."""
    with tempfile.TemporaryDirectory() as work:
        core, files = os.path.join(work, "core"), os.path.join(work, "files")
        run("grub-mkimage", "-O", "i386-pc", "-o", core, "-p", "(hd0,msdos1)/boot/grub", *MODULES)
        boot_test.mke2fs(files, root, "-b", "1024", "-I", "128", "-L", "bfos", size=[f"{(size * 2048 - START) // 2}k"])
        with open(core, "rb") as f:
            core = f.read()
        if len(core) > (START - 1) * SECTOR:
            raise SystemExit("harddisk: GRUB doesn't fit in front of the partition")
        with open(os.path.join(GRUB, "boot.img"), "rb") as f:
            first = bytearray(f.read(CODE).ljust(SECTOR, b"\0"))
        # (0x80: it's the one to start from. 0xFE and so on: too far to say in cylinders. 0x83: ext2)
        first[446:462] = struct.pack("<B3sB3sII", 0x80, b"\xfe\xff\xff", 0x83, b"\xfe\xff\xff", START,
                                     size * 2048 - START)
        first[510:] = b"\x55\xaa"
        # (dd leaves out what's empty)
        run("dd", f"if={files}", f"of={image}", f"bs={SECTOR * START}", "seek=1", "conv=sparse", "status=none")
        with open(image, "r+b") as f:
            f.write(first + core)
            f.truncate(size * 2048 * SECTOR)


def unpack(target, root):
    """What target puts on its CD."""
    tar = glob.glob(os.path.join(TOP, "output", target, "image", "rootfs", "new", "install", "rootfs.tar"))[0]
    run("tar", "xf", tar, "-C", root)
    run("sh", os.path.join(TOP, "package", "image", "disk", "create-grub-menu.sh"), cwd=root)


def make_from(target, image, size=64):
    """One with what target has."""
    with tempfile.TemporaryDirectory() as root:
        unpack(target, root)
        make(image, root, size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--target", default="bfos-x86")
    ap.add_argument("--size", type=int, default=64, help="in MB")
    args = ap.parse_args()
    if os.path.exists(args.image):
        raise SystemExit(f"harddisk: there's already a {args.image}")
    make_from(args.target, args.image, args.size)


if __name__ == "__main__":
    main()
