#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD with an ext3 disk that wasn't finished with, and see if it's put right. Then turn it off while it's writing, and start it again.

journal.py IMAGE TEST [--keep DIR] [--machine i386] [--memory MB]

TEST is the ext2 driver's test/test.py, which makes such disks (and tries many more of them, on Linux). What the machine said
is in DIR/journal.
"""
import argparse
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, path):
    """Use another script."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


two = load("two", os.path.join(HERE, "two-machines.py"))
OLD, NEW = b"this is what it was before\n", b"and this was in the journal\n"


def debugfs(disk, command):
    """Change something on it."""
    return subprocess.run(["debugfs", "-w", "-R", command, disk], check=True, capture_output=True, text=True).stdout


def make_disk(test, work):
    """One with a change that's only in its journal, and a file that was deleted while something had it open."""
    path = os.path.join(work, "ext3.img")
    disk = test.Disk(path, 1024, 1)
    text = os.path.join(work, "text")
    with open(text, "wb") as f:
        f.write(OLD)
    debugfs(path, f"write {text} note")
    number = int(debugfs(path, "stat some/file1").split("Inode: ")[1].split()[0])
    debugfs(path, "unlink some/file1")
    debugfs(path, f"set_inode_field <{number}> links_count 0")
    debugfs(path, f"set_inode_field <{number}> dtime @0")
    disk.poke(test.ORPHAN, "<I", number)
    subprocess.run(["tune2fs", "-L", "EXT3", path], check=True, capture_output=True)
    where = disk.used_by_file("note")[0]
    with open(text, "wb") as f:
        f.write(NEW)
    header = struct.pack(">3I", test.MAGIC, 1, 5)
    disk.write(disk.journal[1], (header + struct.pack(">2I", where, 8) + bytes(16)).ljust(1024, b"\0"))
    disk.write(disk.journal[2], NEW.ljust(1024, b"\0"))
    disk.write(disk.journal[3], struct.pack(">3I", test.MAGIC, 2, 5).ljust(1024, b"\0"))
    disk.poke(disk.journal[0] * 1024 + 24, ">I", 5)
    disk.poke(disk.journal[0] * 1024 + 28, ">I", 1)
    disk.poke(test.RECOVER, "<I", disk.peek(test.RECOVER, "<I") | 4)
    # (the size is in its inode, which isn't in the journal here)
    debugfs(path, f"set_inode_field note size {len(NEW)}")
    for field in ("uid", "gid"):  # (it's the system's, so anyone can use it)
        debugfs(path, f"set_inode_field note {field} 0")
    return path


def start(args, work, disk, name):
    """Start a machine that has it."""
    m = two.Machine(args, work, name, "52:54:00:12:34:56", "user", ["-drive", f"file={disk},format=raw,if=ide,index=0"], "files")
    m.ready(60)
    m.crash()
    return m


def stop(m):
    """As if someone turned it off."""
    m.qemu.kill()
    m.qemu.wait()


def first(args, work, disk):
    """Is what was in the journal there, and then stop while it's writing."""
    m = start(args, work, disk, "journal")
    try:
        print("journal: is what was in the journal in the file ?")
        m.type("read /ext3/note")
        m.wait_screen(NEW.decode().strip(), 15)
        print("journal: and can it be written to ?")
        m.type("append /ext3/note more")
        m.type("read /ext3/note")
        m.wait_screen("more", 15)
        m.type("sync")
        m.type("showargs synced")
        m.wait_screen("[synced]", 20)
        m.never(two.BAD)
        print("journal: turn it off while it's writing")
        # (it says that it isn't finished with from the first change until nothing's been written for a second)
        m.type("copy /ext3/some/file2 /ext3/copied")
        deadline = time.time() + 20
        while time.time() < deadline:
            with open(disk, "rb") as f:
                f.seek(1024 + 0x60)
                if struct.unpack("<I", f.read(4))[0] & 4:
                    return
            time.sleep(0.02)
    finally:
        stop(m)


def second(args, work, disk):
    """It puts itself right."""
    print("journal: and start it again")
    m = start(args, work, disk, "again")
    try:
        m.type("append /ext3/note again")
        m.type("read /ext3/note")
        m.wait_screen("again", 15)
        m.type("sync")
        m.type("showargs synced")
        m.wait_screen("[synced]", 20)
        m.never(two.BAD)
    finally:
        stop(m)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("test", help="the driver's test/test.py")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="journal."))
    os.makedirs(work, exist_ok=True)
    disk = make_disk(load("ext3", args.test), work)
    try:
        first(args, work, disk)
        # (it's the way that Linux leaves one too)
        features = subprocess.run(["dumpe2fs", "-h", disk], check=True, capture_output=True, text=True).stdout
        if "needs_recovery" not in features:
            raise two.Failed("it wasn't in the middle of anything when it stopped")
        shutil.copy(disk, disk + ".stopped")
        subprocess.run(["e2fsck", "-p", disk + ".stopped"], check=False, capture_output=True)
        if subprocess.run(["e2fsck", "-fn", disk + ".stopped"], check=False, capture_output=True).returncode != 0:
            raise two.Failed("Linux can't put it right")
        second(args, work, disk)
    except two.Failed as e:
        print(f"journal: FAIL: {e} (see {work})")
        return 1
    checked = subprocess.run(["e2fsck", "-fn", disk], check=False, capture_output=True, text=True)
    found = subprocess.run(["debugfs", "-R", "cat note", disk], check=True, capture_output=True).stdout
    if checked.returncode != 0 or not found.startswith(NEW) or b"more" not in found or b"again" not in found:
        print(f"journal: FAIL: the disk is wrong: {found}\n{checked.stdout}")
        return 1
    print("journal: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
