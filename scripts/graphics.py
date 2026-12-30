#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and use it: what's on the screen is read by looking for the font's characters.

graphics.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. What the machine said is in DIR/graphics, with a picture of its
screen (screen.ppm).
"""
import argparse
import importlib.util
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

WIDTH, HEIGHT = 8, 16  # (the font's)
CURSOR = 2  # (how many of a character's lines it covers, at the bottom)


def read_font(path):
    """Which pixels each character has, as a number for each of its lines."""
    font, char, lines = {}, None, None
    with open(path, encoding="ascii") as f:
        for line in f:
            word = line.split()
            if word[0] == "ENCODING":
                char = int(word[1])
            elif word[0] == "BITMAP":
                lines = []
            elif word[0] == "ENDCHAR":
                if 32 <= char < 127:
                    font[tuple(lines)] = chr(char)
                lines = None
            elif lines is not None:
                lines.append(int(word[0], 16))
    return font


def read_picture(path):
    """(width, height, pixels) from a PPM file, once all of it's there."""
    with open(path, "rb") as f:
        data = f.read()
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
    if not header:
        return 0, 0, b""
    width, height = int(header[1]), int(header[2])
    pixels = data[header.end():]
    return (width, height, pixels) if len(pixels) == width * height * 3 else (0, 0, b"")


class Graphics(two.Machine):
    """A machine whose screen is in a graphics mode."""

    def __init__(self, font, *args, **more):
        self.font = font
        self.known = {}  # (what's been looked at before: a character's pixels, and which it is)
        self.size = (0, 0)
        super().__init__(*args, **more)

    def which(self, cell):
        """Which character do these pixels have ? None: they aren't one."""
        behind = {cell[at:at + 3] for at in range(0, len(cell), 3)}
        for colour in behind:
            lines = tuple(sum((cell[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3] != colour) << (7 - x) for x in range(WIDTH))
                          for y in range(HEIGHT))
            for end in (lines, lines[:-CURSOR] + (0,) * CURSOR):
                if len(behind) <= 2 and end in self.font:
                    return self.font[end]
        return None

    def screen(self):
        """What's on its screen. (~ is for what isn't a character)"""
        path = os.path.join(self.work, "screen.ppm")
        if os.path.exists(path):
            os.unlink(path)
        two.boot_test.monitor(self.monitor, f'screendump "{path}"')
        end = time.time() + 5
        width = 0
        while width == 0 and time.time() < end:
            time.sleep(0.1)
            if os.path.exists(path):
                width, height, pixels = read_picture(path)
        if width == 0:
            return ""
        self.size = (width, height)
        rows = []
        for y in range(0, height - HEIGHT + 1, HEIGHT):
            row = ""
            for x in range(0, width - WIDTH + 1, WIDTH):
                cell = b"".join(pixels[((y + j) * width + x) * 3:((y + j) * width + x + WIDTH) * 3] for j in range(HEIGHT))
                if cell not in self.known:
                    self.known[cell] = self.which(cell) or "~"
                row += self.known[cell]
            rows.append(row.rstrip())
        return "\n".join(rows).rstrip() + "\n"


def check(m):
    """Log in, and use crash."""
    m.ready(60)
    print(f"graphics: the screen is {m.size[0]} by {m.size[1]}")
    m.crash()
    m.type('showargs one "two and three" four')
    m.wait_screen("It has 4: [showargs] [one] [two and three] [four]", 15)
    print("graphics: does what's there move up ?")
    m.type("showargs lots")
    m.wait_screen("That was 10000", 30)
    m.type("ping -c 2 10.0.2.2")
    m.wait_screen("2 sent, 2 answered (0% lost)", 20)
    print("graphics: can the console have it back ?")
    m.press("f1")
    m.wait_screen("Hit ctrl + [num]", 15)
    if "[showargs]" in m.screen():
        raise two.Failed("crash's console is still there")
    m.press("f3")
    m.wait_screen("Goodbye tester", 15)
    if "~" in m.screen():
        raise two.Failed("there's something on the screen that isn't a character:\n" + m.screen())
    m.never(two.BAD)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("font", help="the font that it draws with")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="graphics."))
    m = Graphics(read_font(args.font), args, work, "graphics", "52:54:00:12:34:56", "user", ("-smp", str(args.processors)),
                 programs="graphics")
    try:
        check(m)
    except two.Failed as e:
        print(f"graphics: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("graphics: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
