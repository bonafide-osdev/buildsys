#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD, read what's on it, and then use other discs, and a second drive.

discs.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

It says what it's checking as it does it. What the machine said is in DIR/discs.
"""
import argparse
import importlib.util
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

BOOT_DRIVE = "ide1-cd0"
SECOND_DRIVE = "ide0-cd1"  # (on the same cable as a hard disk)
NAME = "Hello There.txt"


def make_disc(work, label, *options):
    """Make a disc that has one file, which says what the disc is called. Returns where it is."""
    disc = os.path.join(work, label + ".iso")
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, NAME), "w", encoding="utf-8") as f:
            f.write(f"this is disc {label.lower()}\n")
        if "-R" in options:
            # (longer than one record has room for)
            os.symlink("./" * 100 + NAME, os.path.join(root, "link"))
            os.symlink("/virtio/hard.txt", os.path.join(root, "elsewhere"))
        subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-V", label, *options,
                        "-o", disc, root], check=True)
    return disc


def has(m, label, name=NAME):
    """Can that file be read ?"""
    m.type(f'read "/{label.lower()}/{name}"')
    m.wait_screen(f"this is disc {label.lower()}", 10)


def change(m, drive, disc):
    """Put another disc in, all at once."""
    two.boot_test.monitor(m.monitor, f"change {drive} {disc} raw")


def check(m, discs):
    """Do all of it."""
    print("discs: can it read the one that it started from, and one in another drive ?")
    m.ready(60)
    for _ in range(2):
        if m.said().count("ISO9660: found a disc") < 2:
            time.sleep(8)
    m.crash()
    m.type("ls /bfos/boot/grub")
    m.wait_screen("grub.cfg", 10)
    has(m, "ROCK")
    m.type('read "/virtio/hard.txt"')
    m.wait_screen("on the hard disk", 10)

    print("discs: do its symbolic links work ?")
    m.type("read /rock/link")
    m.wait_shown(r"(read /rock/link\s+this is disc rock)", 10)
    m.type("read /rock/elsewhere")
    m.wait_shown(r"(read /rock/elsewhere\s+on the hard disk)", 10)
    m.type("ls /rock")
    m.wait_screen("elsewhere -> /virtio/hard.txt", 10)

    print("discs: does it notice when one's taken out ?")
    two.boot_test.monitor(m.monitor, f"eject -f {BOOT_DRIVE}")
    m.wait("IDE: the disc in drive 0x100 is gone", 15)
    m.type("ls /bfos")
    m.wait_screen("There isn't a /bfos", 10)

    print("discs: and when there's another ?")
    m.at = len(m.said())
    change(m, BOOT_DRIVE, discs["JOLIET"])
    m.wait("ISO9660: found a disc, and its names are Joliet's", 15)
    has(m, "JOLIET")

    print("discs: is a quick change noticed ?")
    m.at = len(m.said())
    change(m, SECOND_DRIVE, discs["PLAIN"])
    m.wait("IDE: the disc in drive 0x1 is gone", 15)
    m.wait("ISO9660: found a disc, and its names are plain", 15)
    has(m, "PLAIN", "hello_th.txt")
    m.type("ls /rock")
    m.wait_screen("There isn't a /rock", 10)
    m.never(two.BAD)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="discs."))
    os.makedirs(work, exist_ok=True)
    discs = {
        "ROCK": make_disc(work, "ROCK", "-R"),
        "JOLIET": make_disc(work, "JOLIET", "--norock", "-J"),
        "PLAIN": make_disc(work, "PLAIN", "--norock", "-iso-level", "1"),
    }
    hard = os.path.join(work, "hard.img")
    with open(hard, "wb") as f:
        f.truncate(8 << 20)
    two.boot_test.make_ext2(hard, ["hard.txt on the hard disk"])
    m = two.Machine(args, work, "discs", "52:54:00:12:34:56", "user", [
        "-drive", f"file={hard},format=raw,if=ide,index=0",
        "-drive", f"file={discs['ROCK']},format=raw,if=ide,index=1,media=cdrom"], "files")
    try:
        check(m, discs)
    except two.Failed as e:
        print(f"discs: FAIL: {e}")
        print("\n".join(line for line in m.said().split("\n") if "IDE:" in line or "ISO" in line))
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("discs: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
