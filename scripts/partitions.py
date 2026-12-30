#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a copy of the CD on a USB stick, with disks that have GUID partition tables.

partitions.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N]

There's no CD. One disk's tables were made by parted, one's first table is damaged, and one has
4096 byte sectors. It says what it's checking as it does it. What the machine said is in DIR/stick.
"""

import argparse
import importlib.util
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

spec = importlib.util.spec_from_file_location("two", os.path.join(os.path.dirname(os.path.abspath(__file__)), "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

MIB = 1 << 20
SIZE = 64 * MIB


def write_part(disk, start, file):
    """Put a file system in part of a disk."""
    with open(disk, "r+b") as f, open(file, "rb") as part:
        f.seek(start)
        shutil.copyfileobj(part, f)


def make_part(work, label, size, block=512):
    """Make a file system that says who it is. The label says which sort too."""
    path = os.path.join(work, label + ".part")
    with open(path, "wb") as f:
        f.truncate(size)
    if label.startswith("FAT"):
        two.boot_test.format_fat32(path, label)
        two.boot_test.add_files(path, [f"NAME.TXT it's {label}"])
        return path
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "NAME.TXT"), "w", encoding="utf-8") as f:
            f.write(f"it's {label}\n")
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-b", str(max(block, 1024)), "-L", label, "-d", root, path], check=True)
    return path


def parted(work, name, labels):
    """A disk that parted made, with these."""
    disk = os.path.join(work, name + ".img")
    with open(disk, "wb") as f:
        f.truncate(SIZE)
    command = ["parted", "-s", disk, "mklabel", "gpt"]
    for i, label in enumerate(labels):
        command += ["mkpart", label, "ext2", f"{1 + i * 20}MiB", f"{21 + i * 20}MiB"]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for i, label in enumerate(labels):
        write_part(disk, (1 + i * 20) * MIB, make_part(work, label, 20 * MIB))
    return disk


def big_sectors(work, label):
    """A disk with 4096 byte sectors. (parted can't make a file into one)"""
    disk = os.path.join(work, "big.img")
    block, blocks = 4096, SIZE // 4096
    first, last = MIB // block, 21 * MIB // block - 1
    entry = struct.pack("<16s16s3Q72s", b"\x01" * 16, b"\x02" * 16, first, last, 0, b"")
    entries = entry.ljust(128 * 128, b"\0")

    def header(crc):
        return struct.pack("<8s4I4Q16sQ3I", b"EFI PART", 0x10000, 92, crc, 0, 1, blocks - 1, 6, blocks - 6, b"\x03" * 16,
                           2, 128, 128, zlib.crc32(entries))

    with open(disk, "wb") as f:
        f.truncate(SIZE)
    with open(disk, "r+b") as f:
        two.boot_test.write_table(f, 0, [(0xEE, 1, blocks - 1)])
        f.seek(block)
        f.write(header(zlib.crc32(header(0))))
        f.seek(2 * block)
        f.write(entries)
    write_part(disk, MIB, make_part(work, label, 20 * MIB, block))
    return disk


def options(args, work):
    """qemu's: the stick, and the disks."""
    stick = os.path.join(work, "stick.img")
    shutil.copyfile(args.image, stick)
    good = parted(work, "good", ["FATONE", "TWO", "THREE"])
    hurt = parted(work, "hurt", ["FATHURT"])
    with open(hurt, "r+b") as f:
        f.seek(512 + 40)
        f.write(b"\xff")
    extra = ["-device", "qemu-xhci,id=x"]
    for name, path in (("stick", stick), ("good", good), ("hurt", hurt), ("big", big_sectors(work, "BIG"))):
        extra += ["-drive", f"file={path},format=raw,if=none,id={name}"]
    return extra + ["-device", "usb-storage,bus=x.0,drive=stick,bootindex=0", "-device", "ide-hd,drive=good,bus=ide.0",
                    "-device", "usb-storage,bus=x.0,drive=hurt", "-device", "nvme,serial=big,id=n0",
                    "-device", "nvme-ns,drive=big,bus=n0,nsid=1,logical_block_size=4096,physical_block_size=4096",
                    "-smp", str(args.processors)]


def check(m):
    """Is all of it there ?"""
    print("partitions: does it start from a USB stick ?")
    m.ready(90)
    m.crash()
    for label in ("fatone", "two", "three", "fathurt", "big"):
        print(f"partitions: is {label} there ?")
        m.type(f"read /{label}/NAME.TXT")
        m.wait_screen(f"it's {label.upper()}", 20)
    print("partitions: can a program that's on the stick be started ?")
    m.type("/bfos/progs/showargs.bin one")
    m.wait_shown(r"(one)\W*\n", 20)
    m.never(two.BAD)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=256, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="partitions."))
    os.makedirs(work, exist_ok=True)
    m = two.Machine(args, work, "stick", "52:54:00:12:34:56", "user", options(args, work), "all", cd=False)
    wrong = None
    try:
        check(m)
    except two.Failed as e:
        wrong = e
        print(m.screen())
        print("\n".join(line for line in m.said().split("\n") if re.search("VFS:|USB-|NVME|IDE", line))[-5000:])
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print(f"partitions: FAIL: {wrong}" if wrong else "partitions: PASS")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
