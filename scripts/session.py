#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and use the windows of BFOS's own programs, there and from this computer.

session.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. DIR/session has what the machine said, and a picture of its screen. The program
whose windows they are is package/libtest/gewindow.c: what's happened to each is in the window.
"""
import argparse
import importlib.util
import os
import socket
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("windows", os.path.join(HERE, "windows.py"))
windows = importlib.util.module_from_spec(spec)
spec.loader.exec_module(windows)
graphics, two = windows.graphics, windows.two

TITLE, EDGE = windows.TITLE, windows.EDGE
TEXT = b"\xff\xff\0"
TEXT_AT = 8

# (xw-multiplexer's protocol: lib's graphics/xwm.h)
HELLO, NEW, GONE, FRAME, NAME = 0x01, 0x10, 0x11, 0x12, 0x14
ATTACH, OUTPUT, CONFIGURE, KEY, POINTER, CLOSE = 0x30, 0x31, 0x19, 0x20, 0x21, 0x37
BAND = 1 << 31
ACTIVE = 1 << 4


class Window:
    """One of gewindow's, and what should be in it."""

    own = False

    def __init__(self, font, name, colour, place, size):
        self.name, self.colour = name, bytes(colour)
        self.x, self.y = place
        self.width, self.height = size
        self.typed = self.mouse = ""
        self.keys = self.full = False
        self.font = {char: lines for lines, char in font.items()}

    def pixel(self, x, y):
        """What's here."""
        row, line = divmod(y - TEXT_AT, graphics.HEIGHT)
        if x >= TEXT_AT and 0 <= row < 3:
            text = (self.typed, self.mouse, f"{self.width}x{self.height}{' keys' if self.keys else ''}{' full' if self.full else ''}")[row]
            at, column = divmod(x - TEXT_AT, graphics.WIDTH)
            if at < len(text) and self.font[text[at]][line] >> (7 - column) & 1:
                return TEXT
        return self.colour


class Screen(windows.Screen):
    """The machine's, where the front window is the one with the keyboard."""

    test = "session"

    def look(self, what):
        """Wait until it's right."""
        for w in self.windows:
            w.keys = w is self.windows[-1]
        self.check(what)


class Viewer:
    """Another screen for the session, on this computer: it's sent the same windows."""

    def __init__(self):
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.data = b""
        self.windows = {}  # by id: [name, width, height, pixels, how many rows of the next there are, its size and pixels]
        self.s = None

    def accept(self):
        """The session's there."""
        self.listener.settimeout(20)
        try:
            self.s, _ = self.listener.accept()
        except TimeoutError as e:
            raise two.Failed("the session didn't connect") from e
        self.s.settimeout(0.2)

    def say(self, kind, payload):
        """Send it this."""
        self.s.sendall(struct.pack("<II", kind, len(payload)) + payload)

    def attach(self):
        """Say what this is."""
        self.say(ATTACH, struct.pack("<I", 28))
        self.say(OUTPUT, struct.pack("<6i32s32s", 800, 600, 60000, 1, 0, 0, b"test", b"test"))

    def frame(self, data):
        """Some of a window's pixels."""
        number, width, height, _, encoding, rects, size, _ = struct.unpack_from("<8I", data)
        x, y, w, h = struct.unpack_from("<4H", data, 32)
        window = self.windows[number]
        if encoding & ~BAND or rects != 1 or size != w * h * 4 or x + w > width or y + h > height:
            raise two.Failed("the session sent a frame that's wrong")
        if encoding & BAND:
            if y == 0:
                window[4:] = [0, (width, height), bytearray(width * height * 4)]
            if window[4] != y or window[5] != (width, height) or w != width:
                raise two.Failed("the session sent some rows without the ones before them")
            window[4] += h
            to = window[6]
        else:
            to = window[3]
            if (width, height) != tuple(window[1:3]):
                raise two.Failed("the session sent a part of a window of another size")
        for row in range(h):
            at = ((y + row) * width + x) * 4
            to[at:at + w * 4] = data[40 + row * w * 4:40 + (row + 1) * w * 4]
        if encoding & BAND and window[4] == height:
            window[1:4] = [width, height, to]

    def take(self):
        """Whatever it's said by now."""
        try:
            while more := self.s.recv(65536):
                self.data += more
        except TimeoutError:
            pass
        while len(self.data) >= 8:
            kind, length = struct.unpack_from("<II", self.data)
            if len(self.data) < 8 + length:
                break
            data, self.data = self.data[8:8 + length], self.data[8 + length:]
            number = struct.unpack_from("<I", data)[0]
            if kind == HELLO:
                self.attach()
            elif kind == NEW:
                self.windows[number] = ["", 0, 0, bytearray(), 0, (0, 0), bytearray()]
            elif kind == GONE:
                del self.windows[number]
            elif kind == NAME:
                self.windows[number][0] = data[4:].split(b"\0")[0].decode()
            elif kind == FRAME:
                self.frame(data)

    def wrong(self, want):
        """How are these windows different from what it has ?"""
        self.take()
        have = {window[0]: window for window in self.windows.values()}
        if set(have) != {w.name for w in want}:
            return f"it has {sorted(have)}"
        for w in want:
            _, width, height, pixels = have[w.name][:4]
            if (width, height) != (w.width, w.height):
                return f"'{w.name}' is {width} by {height}"
            for y in range(height):
                for x in range(width):
                    at = (y * width + x) * 4
                    if pixels[at:at + 3] != w.pixel(x, y)[::-1]:
                        return f"'{w.name}' has {pixels[at:at + 3][::-1].hex()} at {x}, {y}"
        return None

    def check(self, what, want):
        """Wait until it has these."""
        print(f"session: {what}")
        end = time.time() + 10
        while (wrong := self.wrong(want)) is not None:
            if time.time() > end:
                raise two.Failed(f"{what} {wrong}")

    def number(self, w):
        """The session's for this window."""
        return next(n for n, window in self.windows.items() if window[0] == w.name)

    def key(self, w, key, pressed):
        """A key. (Linux's number for it)"""
        self.say(KEY, struct.pack("<8I", self.number(w), 0, key, pressed, 0, 0, 0, 0))

    def pointer(self, w, event, x, y, button=0, pressed=0):
        """The mouse."""
        self.say(POINTER, struct.pack("<3I2i2I", self.number(w), 0, event, x * 256, y * 256, button, pressed))

    def configure(self, w, width, height, state):
        """What size it should be, and whether it's the one with the keyboard."""
        self.say(CONFIGURE, struct.pack("<4I", self.number(w), width, height, state))


def run(m, name, colour, width, height):
    """Start one, from crash."""
    m.type(f"run /bfos/progs/gewindow.bin {name} {','.join(map(str, colour))} {width} {height}")


def check_here(s, red, blue):
    """On its own screen."""
    m = s.m
    s.look("does a program have a window ?")
    m.press("a", "shift-b", "1", "shift-1", "spc", "x", "backspace")
    red.typed = "aB1! "
    s.look("can it be typed in ?")
    m.press("f1")
    m.wait_screen("Hit ctrl + [num]", 15)
    m.press("ctrl-1")
    m.wait_screen("$", 15)
    run(m, blue.name, blue.colour, blue.width, blue.height)
    m.press("f1", "f4")
    s.windows.append(blue)
    s.look("and can another program ?")
    print("session: does it know where the mouse is ?")
    s.go(red.x + 5, red.y + 100)
    s.buttons(1, 0)
    s.front(red)
    red.mouse = ""  # (it's gone again when the mouse is away)
    s.look("and that it's gone again ?")
    s.drag((red.x + red.width + 1, red.y + red.height + 1), (40, 30))
    red.width += 40
    red.height += 30
    s.look("can its size change ?")
    s.drag((red.x + red.width + 1, red.y + 100), (-300, 0))
    red.width = 100
    s.look("but not to less than it wants ?")
    m.press("alt-tab")
    s.front(blue)
    m.press("z")
    blue.typed = "z"
    s.look("does alt and tab work ?")


def check_viewer(s, v, red, blue):
    """And on this one too."""
    m = s.m
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)
    m.type(f"run /bfos/progs/xwjoin.bin 10.0.2.2 {v.port} session")
    v.accept()
    v.check("can they be seen from another computer ?", s.windows)
    v.configure(red, red.width, red.height, ACTIVE)
    red.keys, blue.keys = True, False
    v.key(red, 44, 1)  # (z, y)
    v.key(red, 44, 0)
    v.key(red, 21, 1)
    v.key(red, 21, 0)
    red.typed += "zy"
    v.pointer(red, 0, 30, 40)
    v.pointer(red, 3, 31, 42, 0x110, 1)
    red.mouse = "31,42 1"
    v.check("and used there ?", s.windows)
    v.pointer(red, 3, 33, 44, 0x110, 0)
    v.pointer(red, 1, 0, 0)
    red.mouse = ""
    v.configure(red, 150, 140, ACTIVE)
    red.width, red.height = 150, 140
    v.check("and have another size ?", s.windows)
    m.press("f1", "f4")
    # (it's one session, so it's what's here too. Nobody's used it here since, so GE has another idea of who has the keyboard)
    s.go(red.x + 5, red.y + 70)
    s.buttons(1, 0)
    s.front(red)
    m.press("k")
    red.typed += "k"
    s.look("is all of that on its own screen as well ?")
    v.check("and still on the other ?", s.windows)


def check_closing(s, v, red, blue):
    """They're asked to, and decide."""
    v.say(CLOSE, struct.pack("<I", v.number(red)))
    red.name = "really?"
    v.check("can it be asked to close, from the other ?", s.windows)
    s.look("and does its title change here ?")
    s.go(red.x + red.width - TITLE // 2, red.y - TITLE // 2)
    s.buttons(1, 0)
    s.windows.remove(red)
    s.look("does it close ?")
    v.check("and on the other ?", s.windows)
    v.s.close()
    s.m.press("n")
    blue.typed += "n"
    s.look("does this one go on when the other's gone ?")
    s.go(blue.x + blue.width - TITLE // 2, blue.y - TITLE // 2)
    s.buttons(1, 0)
    blue.name = "really?"
    s.look("can the last one be asked ?")
    s.go(blue.x + blue.width - TITLE // 2, blue.y - TITLE // 2)
    s.buttons(1, 0)
    s.windows.remove(blue)
    s.look("and close ?")


def check_picture(m, place):
    """A window that's a picture, drawn again and again. All of what's left has to be from the last time."""
    print("session: is a picture right, after it's changed a lot ?")
    x, y = place
    wide, high = 640, 400
    m.type(f"run /bfos/progs/gespeed.bin {wide} {high} 1")
    m.press("f1", "f4")
    end = time.time() + 30
    title = ""
    while "a second" not in title:
        if time.time() > end:
            raise two.Failed(f"it didn't finish: its title is '{title}'")
        time.sleep(1)
        width, _, pixels = m.picture()
        cells = [b"".join(pixels[((y - TITLE + 4 + j) * width + x + 4 + i * graphics.WIDTH) * 3:][:graphics.WIDTH * 3] for j in range(graphics.HEIGHT))
                 for i in range(20)]
        title = "".join(m.which(cell) or "~" for cell in cells)
    print(f"session: ({title.strip()})")
    start = pixels[(y * width + x) * 3]
    for j in range(high):
        want = b"".join(bytes(((i + start) & 0xFF, (j + start) & 0xFF, (i ^ j) & 0xFF)) for i in range(wide))
        if pixels[((y + j) * width + x) * 3:][:wide * 3] != want:
            raise two.Failed(f"row {j} of the picture is wrong")


def check(m, font):
    """All of it."""
    red = Window(font, "red", (144, 32, 32), (48, 64), (200, 150))
    blue = Window(font, "blue", (32, 32, 144), (80, 96), (260, 180))
    m.ready(60)
    m.crash()
    run(m, red.name, red.colour, red.width, red.height)
    s = Screen(m)
    s.x, s.y = s.width // 2, s.height // 2
    s.windows.append(red)
    time.sleep(1)
    m.press("f1", "f4")
    v = Viewer()
    check_here(s, red, blue)
    check_viewer(s, v, red, blue)
    check_closing(s, v, red, blue)
    # (that session's ended, as nothing needed it)
    green = Window(font, "green", (16, 80, 16), (48, 64), (220, 130))
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)
    run(m, green.name, green.colour, green.width, green.height)
    m.press("f1", "f4")
    s.windows.append(green)
    s.look("can there be another session after that one ?")
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)
    check_picture(m, (80, 96))
    m.press("f1", "f3")
    m.wait_screen("Goodbye tester", 15)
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="session."))
    font = graphics.read_font(args.font)
    m = graphics.Graphics(font, args, work, "session", "52:54:00:12:34:56", "user", ("-smp", str(args.processors)), programs="graphics")
    try:
        check(m, font)
    except two.Failed as e:
        print(f"session: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("session: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
