#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot with disks and a CD drive on a SATA controller, and use them. Then look at the disks from Linux.

sata.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N] [--q35]

With --q35 the machine only has SATA, and it starts from that. It says what it's checking as it does
it. What the machine said is in DIR/sata.
"""
import argparse
import array
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

BIG = 4  # MiB
BAD_BLOCK = 2000  # (which 512 byte sector of /bad/file can't be read)
BIGFILE = "./bigfile.bin"


def make_file(path, mib):
    """The same file as package/libtest/bigfile.c makes."""
    data = array.array("I", (i * 2654435761 & 0xFFFFFFFF ^ 0x5A7A0000 for i in range(mib << 18)))
    with open(path, "wb") as f:
        f.write(data.tobytes())


def make_disks(work, big):
    """Make them all. Returns where each one is."""
    disks = {name: os.path.join(work, name) for name in ("ext.img", "fat.img", "bad.img", "sata.iso")}
    for name in ("ext.img", "fat.img", "bad.img"):
        with open(disks[name], "wb") as f:
            f.truncate(48 << 20)
    with tempfile.TemporaryDirectory() as root:
        shutil.copy(big, os.path.join(root, "file"))
        for disk, label in (("ext.img", "EXT"), ("bad.img", "BAD")):
            subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-L", label, "-d", root, disks[disk]], check=True)
        subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-V", "SATACD", "-R", "-o", disks["sata.iso"], root],
                       check=True)
    two.boot_test.format_fat32(disks["fat.img"], "FAT")
    subprocess.run(["mcopy", "-i", disks["fat.img"], big, "::file"], check=True)
    return disks


def debugfs(disk, command):
    """What debugfs says about a disk."""
    return subprocess.run(["debugfs", "-R", command, disk], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL).stdout


def bad_sector(disk):
    """Where that part of /file is on the disk."""
    block = int(debugfs(disk, f"bmap file {BAD_BLOCK // 2}").split()[0])  # (its blocks have 1024 bytes)
    return block * 2


def options(disks, args):
    """qemu's, for a controller with all of those."""
    extra = ["-smp", str(args.processors)]
    if args.q35:
        extra += ["-M", "q35"]
    extra += ["-device", "ich9-ahci,id=sata"]
    for port, disk in enumerate(("ext.img", "fat.img")):
        extra += ["-drive", f"file={disks[disk]},format=raw,if=none,id=d{port}",
                  "-device", f"ide-hd,drive=d{port},bus=sata.{port}"]
    extra += ["-drive", f"file={disks['sata.iso']},format=raw,if=none,id=cd,media=cdrom",
              "-device", "ide-cd,drive=cd,bus=sata.2,id=satacd"]
    extra += ["-blockdev", "driver=raw,node-name=bad,file.driver=blkdebug,file.node-name=debug,"
              f"file.image.driver=file,file.image.filename={disks['bad.img']},"
              f"file.inject-error.0.event=read_aio,file.inject-error.0.sector={bad_sector(disks['bad.img'])}",
              "-device", "ide-hd,drive=bad,bus=sata.4"]
    return extra


def run(m, command, says, seconds=120):
    """Run something, and wait until it says that. (Each has something else to say, as what the ones before
    it said could still be on the screen)"""
    m.type(command)
    m.wait_screen(says, seconds)


def retry(m, command, says, seconds):
    """Run something again and again, until it says that. (The log could have it sooner, but with KVM what
    several programs say at once is mixed up there)"""
    end = time.time() + seconds
    while True:
        m.type(command)
        try:
            return m.wait_screen(says, 2)
        except two.Failed:
            if time.time() > end:
                raise


def check(m):
    """Do all of it."""
    m.ready(90)
    end = time.time() + 30
    while len(re.findall("EXT2: found|FAT: it's FAT32|ISO9660: found", m.said())) < 4 and time.time() < end:
        time.sleep(1)
    m.crash()
    m.type("cd /bfos/progs")  # (there's less to type then)
    for disk in ("ext", "fat", "satacd"):
        print(f"sata: is a big file on /{disk} right ?")
        run(m, f"{BIGFILE} check {BIG} /{disk}/file", f"right: /{disk}/file")
    for disk in ("ext", "fat"):
        print(f"sata: can one be written on /{disk} ?")
        run(m, f"{BIGFILE} write {BIG} /{disk}/new", f"wrote /{disk}/new")
        run(m, f"{BIGFILE} check {BIG} /{disk}/new", f"right: /{disk}/new")

    print("sata: all of them at once ?")
    for disk in ("ext", "fat", "satacd"):
        m.type(f"run {BIGFILE} check {BIG} /{disk}/file")
    run(m, f"{BIGFILE} write {BIG} /ext/more", "wrote /ext/more")

    print("sata: is part of a disk that can't be read an error, and does the rest work ?")
    run(m, f"{BIGFILE} check {BIG} /bad/file", "bigfile: couldn't read it")
    m.type("write /bad/after.txt works")
    run(m, "read /bad/after.txt", "\nworks")

    print("sata: is it noticed when a disc's taken out, and when there's another ?")
    two.boot_test.monitor(m.monitor, "eject -f cd")
    retry(m, "ls /satacd", "There isn't a /satacd", 20)
    two.boot_test.monitor(m.monitor, f"change cd {m.disc} raw")
    retry(m, f"{BIGFILE} check {BIG} /satacd/./file", "right: /satacd/./file", 30)
    m.type("sync")
    time.sleep(3)
    m.never(two.BAD)


def check_disks(disks, big):
    """Does Linux think that they're right too ? Returns what isn't."""
    with open(big, "rb") as f:
        right = f.read()
    wrong = []
    for disk in ("ext.img", "bad.img"):
        if subprocess.run(["e2fsck", "-fn", disks[disk]], check=False).returncode != 0:
            wrong.append(f"e2fsck doesn't like {disk}")
    if subprocess.run(["fsck.fat", "-n", disks["fat.img"]], check=False).returncode != 0:
        wrong.append("fsck.fat doesn't like fat.img")
    for name in ("new", "more", "file"):
        if debugfs(disks["ext.img"], f"cat {name}") != right:
            wrong.append(f"{name} on ext.img")
    if debugfs(disks["bad.img"], "cat after.txt") != b"works\n":
        wrong.append("after.txt on bad.img")
    if subprocess.run(["mtype", "-i", disks["fat.img"], "::new"], check=False,
                      stdout=subprocess.PIPE).stdout != right:
        wrong.append("new on fat.img")
    return wrong


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    ap.add_argument("--q35", action="store_true", help="a machine that only has SATA")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="sata."))
    os.makedirs(work, exist_ok=True)
    big = os.path.join(work, "big")
    make_file(big, BIG)
    disks = make_disks(work, big)
    m = two.Machine(args, work, "sata", "52:54:00:12:34:56", "user", options(disks, args), "files")
    m.disc = disks["sata.iso"]
    wrong = []
    try:
        check(m)
    except two.Failed as e:
        wrong.append(str(e))
        print(m.screen())
        print("\n".join(line for line in m.said().split("\n") if re.search("AHCI|VFS:|EXT2|FAT|ISO", line)))
    finally:
        m.qemu.kill()
        m.qemu.wait()
    wrong = wrong or check_disks(disks, big)
    for what in wrong:
        print(f"sata: FAIL: {what}")
    print("sata: " + ("FAIL" if wrong else "PASS"))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
