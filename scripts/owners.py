#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD, and see if files keep to who can use them, on an ext2 disk.

owners.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

One user makes some, another tries to use them, and then Linux's own tools look at the disk. The program is
package/libtest's owntest. What the machine said is in DIR/owners.
"""
import argparse
import importlib.util
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

# What there is at the end: whose, and its mode
AFTER = {"private": (1, 0o600), "public": (1, 0o644), "shared": (1, 0o666), "closed": (1, 0o700),
         "closed/file": (1, 0o644), "sticky": (1, 0o1777), "object": (1, 0o444), "late": (1, 0), "system": (0, 0o644),
         "given": (1, 0o640), "taken": (1, 0o600), "team/after": (1, 0o660), "linux": (1, 0o660)}
ACL = "system.posix_acl_access"
READ, WRITE = 4, 2


def acl(*entries):
    """Who can use a file, as it is on the disk. Each is (what, may), or for a user (what, may, who)"""
    return struct.pack("<I", 1) + b"".join(struct.pack("<HHI"[:len(entry) + 1], *entry) for entry in entries)


LINUX = acl((1, 6), (2, READ, 2), (4, 0), (0x10, READ), (0x20, 0))
# (which file, and what it has at the end)
ACLS = {"given": LINUX,
        "edited": acl((1, 6), (2, 6, 2), (4, 0), (0x10, 6), (0x20, 0)),
        "linux": acl((1, 6), (2, READ, 2), (2, 6, 77), (4, 0), (0x10, 6), (0x20, 0))}


def attribute(disk, work, name, which):
    """One of a file's."""
    to = os.path.join(work, "attribute")
    with open(to, "wb"):
        pass
    subprocess.run(["debugfs", "-R", f"ea_get -r -f {to} /{name} {which}", disk], check=True, capture_output=True)
    with open(to, "rb") as f:
        return f.read()


def make_disk(work):
    """One with a file of the system's."""
    disk = os.path.join(work, "hard.img")
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "system"), "w", encoding="utf-8") as f:
            f.write("old\n")
        os.chmod(os.path.join(root, "system"), 0o644)
        with open(disk, "wb") as f:
            f.truncate(8 << 20)
        with open(os.path.join(root, "linux"), "w", encoding="utf-8") as f:
            f.write("from linux\n")
        two.boot_test.mke2fs(disk, root, "-I", "256", "-L", "HARD")
        # (another attribute has to still be there when BFOS has changed who can use it)
        with open(os.path.join(work, "acl"), "wb") as f:
            f.write(LINUX)
        for command in ("set_inode_field /linux uid 1", "set_inode_field /linux mode 0100640",
                        "ea_set /linux user.note kept", f"ea_set -r -f {work}/acl /linux {ACL}"):
            subprocess.run(["debugfs", "-w", "-R", command, disk], check=True, capture_output=True)
        if attribute(disk, work, "linux", ACL) != LINUX:
            raise two.Failed("debugfs didn't say who can use it")
    return disk


def check_command(m):
    """crash's way to share something."""
    m.type("share /hard/all visitor read")
    m.wait_screen("visitor: read, and what's made in it", 15)
    m.type("share /hard/all visitor no")
    m.type("share /hard/all")
    m.type("share /hard/all nosuchuser read")
    m.wait_screen("There isn't a user called nosuchuser", 15)
    if m.screen().count("/hard/all is tester's. Everyone else: write") != 3 or m.screen().count("visitor: ") != 1:
        raise two.Failed("share didn't take it back")


def run_as(args, work, disk, user, password, what):
    """Start it, and have this user run owntest."""
    print(f"owners: {what}, by {user}")
    m = two.Machine(args, work, what, "52:54:00:12:34:56", "user",
                    ["-drive", f"file={disk},format=raw,if=ide,index=0"], "files")
    try:
        m.ready(60)
        m.crash(user, password)
        m.type(f"owntest {what} /hard")
        m.wait_screen(f"owntest {what}: user", 60)
        said = m.screen()
        print("\n".join(line.rstrip() for line in said.split("\n") if "WRONG" in line or "owntest" in line))
        if not re.search(r" tests, 0 wrong", said):
            raise two.Failed("that's wrong")
        if what == "make":
            check_command(m)
        m.type("sync")
        m.type("showargs synced")
        m.wait_screen("[synced]", 20)
        m.never(two.BAD)
    finally:
        m.qemu.kill()
        m.qemu.wait()


def check_disk(disk, work):
    """What does Linux think of it ?"""
    print("owners: is that what's on the disk ?")
    if subprocess.run(["e2fsck", "-fn", disk], check=False).returncode != 0:
        raise two.Failed("the disk is damaged")
    for name, wanted in AFTER.items():
        said = subprocess.run(["debugfs", "-R", f"stat /{name}", disk], check=True, capture_output=True, text=True).stdout
        found = (int(re.search(r"User:\s*(\d+)", said)[1]), int(re.search(r"Mode:\s*(\d+)", said)[1], 8))
        if found != wanted:
            raise two.Failed(f"{name} is {found[0]}'s with {found[1]:o}, not {wanted[0]}'s with {wanted[1]:o}")
    for name, wanted in ACLS.items():
        found = attribute(disk, work, name, ACL)
        if found != wanted:
            raise two.Failed(f"who can use {name} is {found.hex()}, not {wanted.hex()}")
    if attribute(disk, work, "linux", "user.note") != b"kept":
        raise two.Failed("Linux's other attribute has gone")


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="owners."))
    os.makedirs(work, exist_ok=True)
    disk = make_disk(work)
    try:
        run_as(args, work, disk, "tester", "imatester", "make")
        run_as(args, work, disk, "scott", "scottspass", "other")
        check_disk(disk, work)
    except two.Failed as e:
        print(f"owners: FAIL: {e} (see {work})")
        sys.exit(1)
    print("owners: PASS")


if __name__ == "__main__":
    main()
