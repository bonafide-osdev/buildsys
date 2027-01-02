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
BACKGROUND = b"\x2b\x4c\x6f"  # (the graphics engine's)
BOX_WIDTH, BOX_HEIGHT = 48 * WIDTH, 7 * HEIGHT  # (what the login screen has in the middle)
NAME_AT = 11 * WIDTH, 2 * HEIGHT  # (and where in that the name is)
BAR_SPACE = 4  # (below the text in the bar at the bottom)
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

    def ready(self, seconds):
        """Wait until it has started, with the login screen, and a keyboard and a mouse for that."""
        self.wait_hint(seconds)
        end = time.time() + 20
        while not self.asks():
            if time.time() > end:
                raise two.Failed(f"{self.name}'s keyboard doesn't work")
            self.press("ctrl-1")
        self.join_mouse()

    def wait_hint(self, seconds):
        """Wait until there's a login screen that needs a keyboard."""
        hint = "Press ctrl-1 to use this keyboard"
        self.wait(".", seconds)  # (so qemu's running)
        end = time.time() + seconds
        while True:
            width, height, _ = self.picture()
            if width and self.text_at((width - len(hint) * WIDTH) // 2, height // 2, len(hint)) == hint:
                return
            if time.time() > end:
                raise two.Failed(f"{self.name} didn't have a login screen in {seconds} seconds")
            time.sleep(0.3)

    def box(self):
        """Where the login screen's box is."""
        self.size = self.picture()[:2]
        return (self.size[0] - BOX_WIDTH) // 2, (self.size[1] - BOX_HEIGHT) // 2

    def asks(self, name=""):
        """Is that there, with (at least) this much of a name in it ?"""
        x, y = self.box()
        return x > 0 and self.text_at(x + WIDTH, y + 2, 6) == "Log in" and \
            self.text_at(x + NAME_AT[0], y + NAME_AT[1], len(name)) == name

    def wait_login(self, name=""):
        """Wait until it is."""
        end = time.time() + 20
        while not self.asks(name):
            if time.time() > end:
                raise two.Failed(f"there isn't a login screen for '{name}'")
            time.sleep(0.3)

    def log_in(self, user, password):
        """Log in there, which shows their windows. (It's ready)"""
        self.press("esc")
        self.type(user)
        self.type(password)
        end = time.time() + 20
        while self.text_at(WIDTH, self.size[1] - HEIGHT - BAR_SPACE, len(user) + 1) != user + " ":
            if time.time() > end:
                raise two.Failed(f"'{user}' can't log in")
            time.sleep(0.3)

    def crash(self, user="tester", password="imatester"):
        """Log in there, and start crash, on the console."""
        self.log_in(user, password)
        self.press("f1")
        self.wait_screen("F2 to start a new program", 20)
        self.press("f2")
        self.type("crash")
        self.wait_screen("crash 0.1 started", 20)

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

    def picture(self):
        """What's on its screen: (width, height, pixels)."""
        path = os.path.join(self.work, "screen.ppm")
        if os.path.exists(path):
            os.unlink(path)
        two.boot_test.monitor(self.monitor, f'screendump "{path}"')
        end = time.time() + 5
        while time.time() < end:
            time.sleep(0.1)
            if os.path.exists(path):
                picture = read_picture(path)
                if picture[0] != 0:
                    return picture
        return 0, 0, b""

    def text_at(self, x, y, length):
        """The text at this place, which can be anywhere. (~ is for what isn't a character)"""
        width, _, pixels = self.picture()
        return "".join(self.which(b"".join(
            pixels[((y + j) * width + x + i * WIDTH) * 3:((y + j) * width + x + (i + 1) * WIDTH) * 3]
            for j in range(HEIGHT))) or "~" for i in range(length))

    def screen(self):
        """What's on its screen. (~ is for what isn't a character)"""
        width, height, pixels = self.picture()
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


def pointer_at(picture, x, y):
    """Is the mouse's pointer here, and nowhere else ? Returns what's wrong."""
    width, height, pixels = picture
    white, black = [b"\xff\xff\xff", b"\0\0\0"]
    found = [(at // 3 % width, at // 3 // width) for colour in (black, white) for at in range(0, len(pixels), 3)
             if pixels[at:at + 3] == colour] if width else []
    if not found:
        return "there isn't a pointer"
    left, top = min(i for i, _ in found), min(j for _, j in found)
    right, bottom = max(i for i, _ in found), max(j for _, j in found)
    # (some of it can be past the edge of the screen)
    if (left, top) != (x, y) or right > x + 10 or bottom > y + 16:
        return f"the pointer is from {left}, {top} to {right}, {bottom}, not at {x}, {y}"
    if len(found) != 97 and right < width - 1 and bottom < height - 1:
        return f"only {len(found)} of the pointer's pixels are there"
    return None


def wait_pointer(m, x, y):
    """Wait until the pointer's here, with the background behind it."""
    end = time.time() + 10
    while (wrong := pointer_at(picture := m.picture(), x, y)) is not None:
        if time.time() > end:
            raise two.Failed(wrong)
    width, height, pixels = picture
    rows = [pixels[at:at + width * 3] for at in range(0, (height - 24) * width * 3, width * 3)]
    other = [i for i, row in enumerate(rows) if row != BACKGROUND * width and not y <= i <= y + 16]
    if other:
        raise two.Failed(f"there's something else in rows {other[0]} to {other[-1]}")


def move(m, x, y):
    """Move the mouse, a little at a time. (PS/2 mice can't say that they've moved more than 255)"""
    steps = max(abs(x), abs(y)) // 200 + 1
    parts = [(x * (i + 1) // steps - x * i // steps, y * (i + 1) // steps - y * i // steps) for i in range(steps)]
    two.boot_test.monitor(m.monitor, *(f"mouse_move {i} {j}" for i, j in parts))


def check_windows(m):
    """The graphics engine has the screen. (It's the menu to begin with)"""
    print("graphics: can the graphics engine have the screen ?")
    width, height = m.size
    x, y = width // 2, height // 2
    m.wait_screen("F4 to see your windows", 15)
    m.press("f4")
    wait_pointer(m, x, y)
    print("graphics: does the pointer follow the mouse ?")
    for by_x, by_y in ((100, 50), (-300, -200), (-width, -height), (width + 300, 40), (-20, height)):
        move(m, by_x, by_y)
        x, y = min(max(x + by_x, 0), width - 1), min(max(y + by_y, 0), height - 1)
        wait_pointer(m, x, y)
    move(m, -200, -300)
    x, y = x - 200, y - 300
    for tries in range(5):  # (the same)
        two.boot_test.monitor(m.monitor, "mouse_button 1", "mouse_button 0")
        try:
            m.wait(rf"GE: button 1 at {x}, {y} on screen 1", 3)
            break
        except two.Failed:
            if tries == 4:
                raise
    print("graphics: do F1 and F4 go between them ?")
    for _ in range(3):
        m.press("a", "f1")  # (nothing's typed anywhere)
        m.wait_screen("Hit ctrl + [num]", 15)
        if "~" in (screen := m.screen()):
            raise two.Failed("some of the windows are still there:\n" + screen)
        m.press("f4")
        wait_pointer(m, x, y)
    m.press("f1")
    m.wait_screen("Hit ctrl + [num]", 15)


def check_restart(m):
    """Its driver is started again, while the graphics engine has the screen."""
    print("graphics: is it all drawn again if the screen's driver is restarted ?")
    m.press("ctrl-1")
    m.wait_screen("$", 15)
    m.type("run /bfos/progs/restarts.bin video 2 5000")
    m.press("f1", "f4")
    time.sleep(15)  # (that's both. What's in the log can be mixed up, with several processors)
    x, y = m.size[0] // 2, m.size[1] // 2
    move(m, -2 * m.size[0], -2 * m.size[1])
    move(m, x, y)
    wait_pointer(m, x, y)
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)
    m.type("drivers")
    m.wait_shown(r"(video)\.bin .*restarted 2 times", 15)
    m.press("f1")
    m.wait_screen("Hit ctrl + [num]", 15)


def check(m):
    """Log in with text, and use crash. (Everything else that has a picture uses the login screen)"""
    m.ready(60)
    m.press("f1")
    m.wait_screen("Login:", 15)
    print(f"graphics: the screen is {m.size[0]} by {m.size[1]}")
    two.Machine.crash(m)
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
    check_windows(m)
    check_restart(m)
    m.press("f3")
    m.wait_login("tester")
    m.press("f1")
    m.wait_screen("Login:", 15)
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
