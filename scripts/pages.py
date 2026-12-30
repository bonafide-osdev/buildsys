#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""See if any program or library has code and data in the same page: all of its code could be written to then.

./build.sh --run python3 scripts/pages.py TARGET...
"""
import os
import struct
import sys
import tarfile

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = 4096
LOAD, EXECUTE, WRITE = 1, 1, 2


def segments(elf):
    """(first page, page after the last, flags) of each one that's loaded."""
    wide = elf[4] == 2
    start, = struct.unpack_from("<Q", elf, 32) if wide else struct.unpack_from("<I", elf, 28)
    size, count = struct.unpack_from("<HH", elf, 54 if wide else 42)
    for i in range(count):
        at = start + i * size
        if wide:
            sort, flags, _, address, _, _, length = struct.unpack_from("<IIQQQQQ", elf, at)
        else:
            sort, _, address, _, _, length, flags = struct.unpack_from("<IIIIIII", elf, at)
        if sort == LOAD and length > 0:
            yield address // PAGE, (address + length + PAGE - 1) // PAGE, flags


def shares(elf):
    """Is there a page with both ?"""
    found = list(segments(elf))
    return any(a is b and a[2] & EXECUTE and a[2] & WRITE or a is not b and a[2] & EXECUTE and b[2] & WRITE
               and a[0] < b[1] and b[0] < a[1] for a in found for b in found)


def main():
    status = 0
    for target in sys.argv[1:]:
        count, bad = 0, []
        with tarfile.open(os.path.join(TOP, "output", target, "install", "rootfs.tar")) as tar:
            for member in tar:
                data = tar.extractfile(member).read() if member.isreg() else b""
                if data[:4] == b"\x7fELF":
                    count += 1
                    if shares(data):
                        bad.append(member.name)
        print(f"pages: {target}: {count} programs and libraries, {len(bad)} with code and data in one page")
        print("".join(f"  {name}\n" for name in sorted(bad)), end="")
        if bad or count == 0:
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
