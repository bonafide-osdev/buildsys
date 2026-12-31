#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and use text programs in windows, started with alt and F2.

terminal.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. DIR/terminal has what the machine said, and a picture of its screen.
"""
import argparse
import importlib.util
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("windows", os.path.join(HERE, "windows.py"))
windows = importlib.util.module_from_spec(spec)
spec.loader.exec_module(windows)
graphics, two = windows.graphics, windows.two

TITLE, EDGE = windows.TITLE, windows.EDGE
WIDTH, HEIGHT = graphics.WIDTH, graphics.HEIGHT
COLUMNS, ROWS = 80, 24
INSIDE = 4  # (the terminal's space around its text)


class Desktop:
    """What's on the screen: the window in front, as text."""

    def __init__(self, m):
        self.m = m
        self.mouse = windows.Screen(m)
        self.columns, self.rows = COLUMNS, ROWS  # (what the terminal should have)

    def front(self):
        """(x, y, width, height) of what's in the window with the keyboard, and the picture. None: there isn't one."""
        width, height, pixels = picture = self.m.picture()
        rows = [y for y in range(height - TITLE) if windows.ACTIVE * 40 in pixels[y * width * 3:(y + 1) * width * 3]]
        if not rows:
            return None, picture
        top = pixels[rows[0] * width * 3:(rows[0] + 1) * width * 3]
        left = next(x for x in range(width) if top[x * 3:x * 3 + 3] == windows.ACTIVE)
        right = next(x for x in range(width - 1, 0, -1) if top[x * 3:x * 3 + 3] == windows.ACTIVE)
        y = rows[0] + EDGE + TITLE
        return (left + EDGE, y, right - left + 1 - 2 * EDGE, rows[-1] + 1 - EDGE - y), picture

    def text(self, picture, x, y, columns, rows):
        """The characters from here."""
        width, _, pixels = picture
        said = ""
        for row in range(rows):
            for column in range(columns):
                at, top = x + column * WIDTH, y + row * HEIGHT
                said += self.m.which(b"".join(pixels[((top + j) * width + at) * 3:((top + j) * width + at + WIDTH) * 3]
                                              for j in range(HEIGHT))) or "~"
            said = said.rstrip(" ") + "\n"
        return said

    def title(self):
        """The front window's."""
        where, picture = self.front()
        if where is None:
            return None
        return self.text(picture, where[0] + WIDTH // 2, where[1] - TITLE + 4, (where[2] - TITLE) // WIDTH - 1, 1).strip()

    def terminal(self):
        """What the front window has, if it's as large as a terminal."""
        where, picture = self.front()
        if where is None or ((where[2] - 2 * INSIDE) // WIDTH, (where[3] - 2 * INSIDE) // HEIGHT) != (self.columns, self.rows):
            return ""
        return self.text(picture, where[0] + INSIDE, where[1] + INSIDE, self.columns, self.rows)

    def drag(self, x, y):
        """Make the front window larger by this much, with the mouse."""
        (left, top, width, height), _ = self.front()
        self.mouse.drag((left + width + 1, top + height + 1), (x, y))
        self.mouse.away()

    def wait(self, what, look, seconds=15):
        """Until this is true."""
        end = time.time() + seconds
        while not look():
            if time.time() > end:
                raise two.Failed(f"{what} (the front window is '{self.title()}'):\n{self.terminal()}")
            time.sleep(0.2)

    def wait_title(self, title):
        """Until the front window has this one. (None: there aren't any)"""
        self.wait(f"there's no window called '{title}'", lambda: self.title() == title)

    def wait_text(self, text):
        """Until the terminal in front has this."""
        self.wait(f"the terminal doesn't have '{text}'", lambda: text in self.terminal())

    def start(self, line):
        """Alt and F2, and then this."""
        self.m.press("alt-f2")
        self.wait_title("Start a program")
        self.m.type(line)

    def close(self):
        """Click the front window's cross."""
        (x, y, width, _), _ = self.front()
        self.mouse.go(x + width - TITLE // 2, y - TITLE // 2)
        self.mouse.buttons(1, 0)


def left_half(d):
    """The first half of the terminal's rows. (The mouse is over the others)"""
    return [row[:COLUMNS // 2].rstrip() for row in d.terminal().split("\n")[:ROWS]]


def check_crash(d):
    """A terminal with crash in it."""
    m = d.m
    print("terminal: does alt and F2 start crash in a window ?")
    d.start("crash")
    d.wait_title("crash")
    d.wait_text("$")
    m.type("echo Hello, this is in a window")
    d.wait_text("\nHello, this is in a window\n")
    print("terminal: is a key that's held typed again ?")
    m.type("echo ", enter=False)
    two.boot_test.monitor(m.monitor, "sendkey z 1200")
    time.sleep(1.2)
    m.press("ret")
    d.wait_text("\n" + "z" * 5)
    count = d.terminal().split("\n")[4].count("z")
    if not 5 <= count <= 40:
        raise two.Failed(f"it was typed {count} times")
    print("terminal: does it move up ?")
    m.type("help")
    d.wait_text("\ncrash           Crashes\n$")
    m.type("help")
    m.type("echo the end")
    d.wait_text("\nthe end\n$")
    if "Crashes" not in d.terminal():
        raise two.Failed("what was before that has gone:\n" + d.terminal())
    print("terminal: can what's gone off the top be seen ?")
    before = d.terminal()
    m.press("shift-pgup")
    d.wait("it doesn't go back", lambda: "Available Commands:" in d.terminal())
    was = left_half(d)
    (x, y, width, _), _ = d.front()
    d.mouse.go(x + width - 60, y + 200)
    two.boot_test.monitor(m.monitor, "mouse_move 0 0 1")
    d.wait("the wheel doesn't go back three more", lambda: left_half(d)[3:] == was[:-3])
    d.mouse.away()
    m.press("shift-pgdn", "shift-pgdn")  # (the wheel went further than one of them)
    d.wait("it doesn't come back", lambda: d.terminal() == before)
    for _ in range(6):  # (it's not that many)
        m.press("shift-pgup")
    d.wait("it doesn't go back to the start", lambda: "Hello, this is in a window" in d.terminal())
    m.type("echo typed")
    d.wait_text("\ntyped\n$")
    print("terminal: does ctrl-c stop what's running ?")
    m.type("showargs busy")
    d.wait_text("It's busy")
    m.press("ctrl-c")
    d.wait_text("^C\n$")


def choose(d, text):
    """With the mouse, from the start to the end of the last row that's only this."""
    row = [i for i, line in enumerate(d.terminal().split("\n")) if line == text][-1]
    (x, y, _, _), _ = d.front()
    y += INSIDE + row * HEIGHT + HEIGHT // 2
    d.mouse.go(x + INSIDE, y)
    d.mouse.buttons(1)
    d.mouse.go(x + INSIDE + len(text) * WIDTH, y)
    d.mouse.buttons(0)
    d.mouse.away()


def check_copy(d):
    """Copying, and typing what was."""
    m = d.m
    print("terminal: can text be copied, and typed again ?")
    text = "0123456789" * 7  # (more than the keys that a console keeps)
    m.type("echo " + text)
    d.wait_text(f"\n{text}\n$")
    choose(d, text)
    m.press("ctrl-shift-c")
    m.type("list ", enter=False)
    m.press("ctrl-shift-v", "spc")
    m.type("end")
    d.wait_text(f"$list {text} end\n{text}\nend\n$")


def check_size(d):
    """Making it another size."""
    m = d.m
    print("terminal: can its size change ?")
    text = "".join(chr(ord("a") + i % 26) for i in range(100))
    end = f"\n{text}\n$"
    m.type("echo " + text)
    d.wait_text(f"\n{text[:80]}\n{text[80:]}\n$")
    d.columns, d.rows = COLUMNS + 30, ROWS + 4
    d.drag(30 * WIDTH + 3, 4 * HEIGHT + 5)  # (that isn't a whole number of characters)
    d.wait_text(end)
    d.columns, d.rows = 45, 12
    d.drag((45 - COLUMNS - 30) * WIDTH, (12 - ROWS - 4) * HEIGHT)
    d.wait_text(f"\n{text[:45]}\n{text[45:90]}\n{text[90:]}\n$")
    m.type("echo smaller")
    d.wait_text("\nsmaller\n$")
    print("terminal: can what's gone off the top still be seen ?")
    for _ in range(4):
        m.press("shift-pgup")
    d.wait("it isn't there", lambda: d.terminal().strip() != "" and "smaller" not in d.terminal())
    print("terminal: can it have all of the screen ?")
    m.press("alt-f11")
    columns, rows = (d.mouse.width - 2 * INSIDE) // WIDTH, (d.mouse.height - 2 * INSIDE) // HEIGHT
    m.type("echo all")
    d.wait("it hasn't", lambda: f"{text}\n$echo smaller\nsmaller\n$echo all\nall\n$" in d.text(m.picture(), INSIDE, INSIDE, columns, rows))
    m.press("alt-f11")
    d.wait_text("\nsmaller\n$echo all\nall\n$")
    d.columns, d.rows = COLUMNS, ROWS
    d.drag((COLUMNS - 45) * WIDTH, (ROWS - 12) * HEIGHT)
    d.wait_text(f"\n{text[:80]}\n{text[80:]}\n$echo smaller\n")


def check_others(d):
    """Other programs."""
    m = d.m
    print("terminal: does a program that only prints get a window ?")
    d.start("showargs \"one two\" three")
    d.wait_title("showargs")
    d.wait_text("one two")
    d.wait_text("(Press Enter to close this)")
    m.press("ret")
    d.wait_title("crash")
    print("terminal: and one that there isn't ?")
    d.start("nothere")
    d.wait_text("Couldn't start nothere")
    m.press("ret")
    d.wait_title("crash")
    print("terminal: but not one that has its own window ?")
    d.start("gewindow mine 144,32,32 200 150")
    d.wait_title("mine")
    time.sleep(2)
    d.wait_title("mine")
    for _ in range(2):
        d.close()
        time.sleep(1)
    d.wait_title("crash")
    print("terminal: does crash's 'new' make another window ?")
    m.type("new showargs four")
    d.wait_title("showargs")
    d.wait_text("four")
    d.close()
    d.wait_title("crash")


def check(m):
    """All of it."""
    m.ready(60)
    m.type("tester")
    m.type("imatester")
    m.wait_screen("F4 to see your windows", 20)
    m.press("f4")
    d = Desktop(m)
    d.wait("the windows aren't shown", lambda: m.picture()[2][:3] == graphics.BACKGROUND)
    d.mouse.x, d.mouse.y = d.mouse.width // 2, d.mouse.height // 2
    d.wait_title(None)
    d.mouse.go(d.mouse.width - 1, d.mouse.height - 1)
    check_crash(d)
    check_copy(d)
    check_size(d)
    check_others(d)
    print("terminal: is it the same crash on the text console ?")
    m.press("f1")
    m.wait_screen("Hello tester you have 1 running process\n1: crash", 10)
    m.press("ctrl-1")
    m.wait_screen("the end\n$", 10)
    m.type("echo from the console")
    m.wait_screen("\nfrom the console", 10)
    m.press("f1", "f4")
    d.wait_text("\nfrom the console\n$")
    print("terminal: does closing its window end it ?")
    d.close()
    d.wait_title(None)
    m.press("f1")
    m.wait_screen("Hello tester you have 0 running processes", 10)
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="terminal."))
    font = graphics.read_font(args.font)
    m = graphics.Graphics(font, args, work, "terminal", "52:54:00:12:34:56", "user", ("-smp", str(args.processors)), programs="graphics")
    try:
        check(m)
    except two.Failed as e:
        print(f"terminal: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("terminal: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
