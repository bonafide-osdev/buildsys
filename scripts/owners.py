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
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

# What there is at the end: whose, and its mode
AFTER = {"private": (1, 0o600), "public": (1, 0o644), "shared": (1, 0o666), "closed": (1, 0o700),
         "closed/file": (1, 0o644), "sticky": (1, 0o1777), "object": (1, 0o444), "late": (1, 0), "system": (0, 0o644)}


def make_disk(work):
    """One with a file of the system's."""
    disk = os.path.join(work, "hard.img")
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "system"), "w", encoding="utf-8") as f:
            f.write("old\n")
        os.chmod(os.path.join(root, "system"), 0o644)
        with open(disk, "wb") as f:
            f.truncate(8 << 20)
        two.boot_test.mke2fs(disk, root, "-L", "HARD")
    return disk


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
        m.type("sync")
        m.type("showargs synced")
        m.wait_screen("[synced]", 20)
        m.never(two.BAD)
    finally:
        m.qemu.kill()
        m.qemu.wait()


def check_disk(disk):
    """What does Linux think of it ?"""
    print("owners: is that what's on the disk ?")
    if subprocess.run(["e2fsck", "-fn", disk], check=False).returncode != 0:
        raise two.Failed("the disk is damaged")
    for name, wanted in AFTER.items():
        said = subprocess.run(["debugfs", "-R", f"stat /{name}", disk], check=True, capture_output=True, text=True).stdout
        found = (int(re.search(r"User:\s*(\d+)", said)[1]), int(re.search(r"Mode:\s*(\d+)", said)[1], 8))
        if found != wanted:
            raise two.Failed(f"{name} is {found[0]}'s with {found[1]:o}, not {wanted[0]}'s with {wanted[1]:o}")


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
        check_disk(disk)
    except two.Failed as e:
        print(f"owners: FAIL: {e} (see {work})")
        sys.exit(1)
    print("owners: PASS")


if __name__ == "__main__":
    main()
