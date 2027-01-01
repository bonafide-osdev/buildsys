#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD with each of the sets of programs that it can start, and log in.

sets.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

They're in helpers/programs.lua. What each machine said is in DIR/NAME.
"""
import argparse
import importlib.util
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

# Some that each has, and some that it hasn't
SETS = {
    "all": (["test", "net", "crash", "vfs"], []),
    "usual": (["net", "crash", "vfs", "floppy"], ["test", "dtest", "ping", "pong", "sleep", "testconsole", "testthing",
                                                  "compliance"]),
    "one": (["net", "crash", "vfs", "floppy"], ["test"]),
    "small": (["crash", "console"], ["vfs", "net", "pci"]),
    "files": (["crash", "vfs", "iso9660"], ["net", "test"]),
    "net": (["crash", "vfs", "net", "e1000"], ["cluster", "test"]),
    "cluster": (["crash", "net", "cluster", "clustertest"], ["test"]),
}


def check(m, name):
    """Does it have what it should, and does crash start ?"""
    m.ready(60)
    m.crash()
    modules = re.findall(r"Module: ([^ ]+)\.bin ", m.said())
    there, gone = SETS[name]
    wrong = [p for p in there if p not in modules] + [p for p in gone if p in modules]
    if wrong:
        raise two.Failed(f"{name} is wrong about {wrong}: it has {modules}")
    ready = re.search(r"(\d+) of \d+ processors are ready", m.kernel.said()) # (NPM only ever uses one)
    if ready and ready[1] != ("1" if name == "one" else "2"):
        raise two.Failed(f"{name} uses {ready[1]} processors")
    m.never(two.BAD)
    print(f"sets: {name} has {len(modules)} programs")


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="sets."))
    for name in SETS:
        m = two.Machine(args, work, name, "52:54:00:12:34:56", "user", ("-smp", "2"), programs=name)
        try:
            check(m, name)
        except two.Failed as e:
            print(f"sets: FAIL: {e}")
            return 1
        finally:
            m.qemu.kill()
            m.qemu.wait()
    print("sets: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
