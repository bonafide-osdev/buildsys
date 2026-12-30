#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot with NVMe disks, and use them. Then look at them from Linux.

nvme.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N] [--high]

One controller has two disks, and one of those has 4 KiB blocks. The other's disk has a part that can't
be read. With --high, the BIOS puts their registers above 4 GB, along with those of a virtio disk that's behind
a bridge, and PCI has to move them. It says what it's checking as it does it. What the machine said is in DIR/nvme.
"""
import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("sata", os.path.join(HERE, "sata.py"))
sata = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sata)
two = sata.two

BIG, BIGFILE = sata.BIG, sata.BIGFILE
MANY = 16


def make_disks(work, big):
    """They're the same as for SATA, but ext.img's blocks have to be as big as its disk's."""
    disks = sata.make_disks(work, big)
    subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-b", "4096", "-L", "EXT", disks["ext.img"]], check=True)
    subprocess.run(["debugfs", "-w", "-R", f"write {big} file", disks["ext.img"]], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    disks["behind.img"] = os.path.join(work, "behind.img")
    shutil.copy(disks["bad.img"], disks["behind.img"])
    subprocess.run(["tune2fs", "-L", "BEHIND", disks["behind.img"]], check=True, stdout=subprocess.DEVNULL)
    return disks


def options(disks, args):
    """qemu's, for those."""
    high = []
    if args.high:
        # (there's no room for the first of these below 4 GB, so everything that can be is put above it)
        high = ["-device", "pci-testdev,membar=4G", "-device", "pci-bridge,id=bridge,chassis_nr=1",
                "-drive", f"file={disks['behind.img']},format=raw,if=none,id=behind",
                "-device", "virtio-blk-pci,drive=behind,bus=bridge,addr=1,disable-legacy=on"]
    return [*high, "-smp", str(args.processors), "-device", "nvme,id=first,serial=first",
            "-drive", f"file={disks['ext.img']},format=raw,if=none,id=ext",
            "-device", "nvme-ns,drive=ext,bus=first,nsid=1,logical_block_size=4096,physical_block_size=4096",
            "-drive", f"file={disks['fat.img']},format=raw,if=none,id=fat",
            "-device", "nvme-ns,drive=fat,bus=first,nsid=3",
            "-blockdev", "driver=raw,node-name=bad,file.driver=blkdebug,file.node-name=debug,"
            f"file.image.driver=file,file.image.filename={disks['bad.img']},"
            f"file.inject-error.0.event=read_aio,file.inject-error.0.sector={sata.bad_sector(disks['bad.img'])}",
            "-device", "nvme,drive=bad,serial=second"]


def many(args, work):
    """Are all of a controller's disks found ? Their blocks are big, so the VFS hasn't room for all of the answers at once."""
    print(f"nvme: are {MANY} disks on one controller all found ?")
    extra = ["-device", "nvme,id=first,serial=first"]
    for i in range(MANY):
        disk = os.path.join(work, f"many{i}.img")
        with open(disk, "wb") as f:
            f.truncate(8 << 20)
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-b", "4096", "-L", f"MANY{i}", disk], check=True)
        extra += ["-drive", f"file={disk},format=raw,if=none,id=d{i}", "-device",
                  f"nvme-ns,drive=d{i},bus=first,nsid={i + 1},logical_block_size=4096,physical_block_size=4096"]
    m = two.Machine(args, work, "many", "52:54:00:12:34:57", "user", extra + ["-smp", str(args.processors)], "files")
    try:
        m.ready(90)
        m.crash()
        end = time.time() + 30
        found = set()
        while len(found) < MANY:
            if time.time() > end:
                raise two.Failed(f"only {sorted(found)} were found")
            m.type("mounts")
            time.sleep(1)
            found |= set(re.findall(r"many\d+", m.screen()))
        m.never(two.BAD)
    finally:
        m.qemu.kill()
        m.qemu.wait()


def check(m, high):
    """Do all of it."""
    m.ready(90)
    end = time.time() + 30
    while len(re.findall("EXT2: found|FAT: it's FAT32", m.said())) < 3 + high and time.time() < end:
        time.sleep(1)
    m.crash()
    m.type("cd /bfos/progs")  # (there's less to type then)
    for disk in ("ext", "fat"):
        print(f"nvme: is a big file on /{disk} right ?")
        sata.run(m, f"{BIGFILE} check {BIG} /{disk}/file", f"right: /{disk}/file")
        print(f"nvme: can one be written on /{disk} ?")
        sata.run(m, f"{BIGFILE} write {BIG} /{disk}/new", f"wrote /{disk}/new")
        sata.run(m, f"{BIGFILE} check {BIG} /{disk}/new", f"right: /{disk}/new")

    if high:
        print("nvme: were they above 4 GB, and does the disk behind the bridge work ?")
        if "PCI: moved " not in m.said():  # (one's enough: lines can have others in the middle of them)
            raise two.Failed("nothing was moved")
        sata.run(m, f"{BIGFILE} check {BIG} /behind/file", "right: /behind/file")

    print("nvme: both of them at once ?")
    for disk in ("ext", "fat"):
        m.type(f"run {BIGFILE} check {BIG} /{disk}/file")
    sata.run(m, f"{BIGFILE} write {BIG} /ext/more", "wrote /ext/more")

    print("nvme: is part of a disk that can't be read an error, and does the rest work ?")
    sata.run(m, f"{BIGFILE} check {BIG} /bad/file", "bigfile: couldn't read it")
    m.type("write /bad/after.txt works")
    sata.run(m, "read /bad/after.txt", "\nworks")
    m.type("sync")
    time.sleep(3)
    m.never(two.BAD)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    ap.add_argument("--high", action="store_true", help="have the BIOS put registers above 4 GB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="nvme."))
    os.makedirs(work, exist_ok=True)
    big = os.path.join(work, "big")
    sata.make_file(big, BIG)
    disks = make_disks(work, big)
    m = two.Machine(args, work, "nvme", "52:54:00:12:34:56", "user", options(disks, args), "files")
    wrong = []
    try:
        check(m, args.high)
    except two.Failed as e:
        wrong.append(str(e))
        print(m.screen())
        print("\n".join(line for line in m.said().split("\n") if re.search("PCI|NVME|VFS:|EXT2|FAT", line)))
    finally:
        m.qemu.kill()
        m.qemu.wait()
    wrong = wrong or sata.check_disks(disks, big)
    if not wrong and not args.high:
        try:
            many(args, work)
        except two.Failed as e:
            wrong.append(str(e))
    for what in wrong:
        print(f"nvme: FAIL: {what}")
    print("nvme: " + ("FAIL" if wrong else "PASS"))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
