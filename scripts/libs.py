#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD, and start programs that use shared libraries which are on disks.

libs.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--hungry]

The programs are package/libtest's, and libtest.h says what they do. What the machine said is in
DIR/libs.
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

LOST = 8  # (pages. auth's garbage isn't collected until there's more of it than this test makes)


def make_disk(image, work):
    """Make the hard disk. It has the library which programs look for on :lib:, and damaged programs."""
    with tempfile.TemporaryDirectory() as root:
        os.mkdir(os.path.join(root, "lib"))
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", image,
                        "-extract", "/lib/libinlib.so", os.path.join(root, "lib/libinlib.so"),
                        "-extract", "/progs/uselibs.bin", os.path.join(root, "alone.bin")],
                       check=True, stderr=subprocess.DEVNULL)
        with open(os.path.join(root, "alone.bin"), "rb") as f:
            program = f.read()
        with open(os.path.join(root, "half.bin"), "wb") as f:
            f.write(program[:len(program) // 2])
        # Its first program header's type, as if it had variables for each thread
        header = int.from_bytes(program[28:32] if program[4] == 1 else program[32:40], "little")
        with open(os.path.join(root, "threads.bin"), "wb") as f:
            f.write(program[:header] + b"\x07\0\0\0" + program[header + 4:])
        disk = os.path.join(work, "hard.img")
        with open(disk, "wb") as f:
            f.truncate(8 << 20)
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-L", "HARD", "-d", root, disk], check=True)
    return disk


def check_hungry(m):
    """Start programs while there's no memory left. Each one works or is refused, and nothing else stops."""
    print("libs: what if there's no memory ?")
    m.type("run /bfos/progs/hungry.bin")
    start = m.at
    m.wait("HUNGRY: finished", 120)
    said = m.said()[start:]
    pages = int(re.search(r"HUNGRY: has all (\d+) pages", said)[1])
    refused, started = map(int, re.search(r"HUNGRY: (\d+) refused, .* and (\d+) did", said).groups())
    print(f"libs: with {pages} pages taken, {refused} were refused, and then {started} started")
    if pages < 500 or refused == 0 or started != 50:
        raise two.Failed("that's wrong")
    m.never(two.BAD)
    m.never("HUNGRY: WRONG")


def check(m):
    """Do all of it."""
    m.ready(60)
    m.crash()

    print("libs: does a program get libraries from beside it, and from :lib: ?")
    m.type("run /bfos/progs/uselibs.bin")
    m.wait("LIBTEST: both libraries work", 15)
    m.wait("LIBTEST: libinlib is finished with", 5)

    print("libs: and a D program, from the CD ?")
    before = m.at
    m.type("run /bfos/boot/dtest.bin")
    m.wait("LOADER: started '/bfos/boot/dtest.bin'", 15)
    m.at = before  # (it can say something before loader does)
    m.wait("IM D, nice to meet you", 15)

    print("libs: are the ones that can't work refused ?")
    m.type("run /hard/alone.bin")
    m.wait("it needs libbeside.so, which isn't here", 15)
    for name in ("half", "threads"):
        m.type(f"run /hard/{name}.bin")
        m.wait(f"LOADER: couldn't start '/hard/{name}.bin'", 15)

    print("libs: does it work every time ?")
    start = len(m.kernel.said())
    m.type("run /bfos/progs/manyruns.bin")
    m.wait("LIBTEST: started 1000 programs, and 0 were wrong", 240)
    # (the first few are for what's only needed once. The last could still have something running)
    free = [int(n) for n in re.findall(r"process '(?:a program|USELIBS)' \((\d+) pages", m.kernel.said()[start:])]
    lost = max(free[20:60]) - max(free[-40:])
    print(f"libs: {len(free)} have ended, and {lost} pages haven't come back")
    if len(free) < 390 or lost > LOST:
        raise two.Failed("that's wrong")
    m.never(two.BAD)
    m.never("LIBTEST: .*WRONG")


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--hungry", action="store_true",
                    help="use up the memory too (the kernel has to refuse what it hasn't got)")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="libs."))
    os.makedirs(work, exist_ok=True)
    disk = make_disk(args.image, work)
    m = two.Machine(args, work, "libs", "52:54:00:12:34:56", "user",
                    ["-drive", f"file={disk},format=raw,if=ide,index=0"], "files", kvm=False)
    try:
        check(m)
        if args.hungry:
            check_hungry(m)
    except two.Failed as e:
        print(f"libs: FAIL: {e}")
        print("\n".join(line for line in m.said().split("\n")
                        if "LIBTEST" in line or "HUNGRY" in line or "it needs" in line or "PF @" in line)[-3000:])
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("libs: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
