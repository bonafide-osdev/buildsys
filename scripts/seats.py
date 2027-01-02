#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode with two keyboards and two mice, and use two windows at once.

seats.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. DIR/seats has what the machine said, and a picture of its screen. The windows are
package/libtest/gewindow.c's, which say what's happened to them.
"""
import argparse
import importlib.util
import json
import os
import re
import socket
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("session", os.path.join(HERE, "session.py"))
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
windows, graphics, two = session.windows, session.graphics, session.two

SECOND = b"\xb8\x60\x18"  # (the graphics engine's colour for the second seat)


class Qmp:
    """qemu's other monitor, which can say which keyboard a key is on. (A USB keyboard can belong to a second screen, and only gets
    that one's keys then. BFOS doesn't use that screen)"""

    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.lines = self.s.makefile("r")
        self.lines.readline()
        self.do("qmp_capabilities")

    def do(self, command, **arguments):
        """Give it a command, and wait until it's done."""
        self.s.sendall(json.dumps({"execute": command, "arguments": arguments}).encode() + b"\n")
        while "return" not in (answer := json.loads(self.lines.readline())):
            if "error" in answer:
                raise two.Failed(f"qemu can't do {command}: {answer['error']['desc']}")

    def key(self, name, down):
        """A key on the second keyboard, by qemu's name for it."""
        event = {"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}}
        self.do("input-send-event", device="second", events=[event])
        time.sleep(0.05)

    def press(self, *names):
        """Press them all, and then let them go."""
        for name in names:
            self.key(name, True)
        for name in reversed(names):
            self.key(name, False)

    def type(self, text):
        """And Enter."""
        names = {" ": "spc", ",": "comma"}
        for char in text:
            self.press(names.get(char, char))
        self.press("ret")


class Screen(session.Screen):
    """The machine's, with a mouse for each seat, and each window's frame in the colour of whoever uses it."""

    test = "seats"

    def __init__(self, m):
        super().__init__(m)
        self.places = {}  # (where the other seats' mice are)
        self.seat = 1
        self.mice = {}

    def use(self, seat):
        """The mouse is this seat's now."""
        self.places[self.seat] = (self.x, self.y)
        self.seat = seat
        self.x, self.y = self.places[seat]
        two.boot_test.monitor(self.m.monitor, f"mouse_set {self.mice[seat]}")

    def colours(self, what, wanted):
        """Is each window's frame the colour that it should be ?"""
        print(f"seats: {what}")
        end = time.time() + 10
        while True:
            width, _, pixels = self.m.picture()
            have = {}
            for w in self.windows:
                at = ((w.y + w.height // 2) * width + w.x - 2) * 3
                have[w.name] = pixels[at:at + 3]
            if have == wanted:
                return
            if time.time() > end:
                raise two.Failed(f"{what} {have}")

    def has(self, some):
        """Is this anywhere on the screen, on one row ?"""
        return some in self.m.picture()[2]

    def corner(self, colour):
        """Wait until there's a window that's this colour, and say where its top left is."""
        end = time.time() + 20
        while True:
            width, height, pixels = self.m.picture()
            for y in range(height):
                x = pixels.find(colour * 100, y * width * 3, (y + 1) * width * 3)
                if x >= 0:
                    return x // 3 % width, y
            if time.time() > end:
                raise two.Failed(f"there's no window that's {colour.hex()}")
            time.sleep(0.5)

    def bar(self, text):
        """Wait until the end of the bar at the bottom says this."""
        width, height, _ = self.m.picture()
        self.says("the bar", width - (len(text) + 1) * graphics.WIDTH, height - windows.TITLE + 4, text)

    def title(self, w, text):
        """And until the start of a window's title does."""
        self.says(f"the title of '{w.name}'", w.x + graphics.WIDTH // 2, w.y - windows.TITLE + 4, text)

    def says(self, what, x, y, text):
        """Wait until there's this text there."""
        end = time.time() + 10
        while True:
            width, _, pixels = self.m.picture()
            said = "".join(self.m.which(b"".join(
                pixels[((y + j) * width + x + i * graphics.WIDTH) * 3:((y + j) * width + x + (i + 1) * graphics.WIDTH) * 3]
                for j in range(graphics.HEIGHT))) or "~" for i in range(len(text)))
            if said == text:
                return
            if time.time() > end:
                raise two.Failed(f"{what} says '{said}', not '{text}'")

    def inside(self, what):
        """Is what's in each window right ? (They don't overlap, and their mice aren't over their text)"""
        print(f"seats: {what}")
        end = time.time() + 10
        while True:
            width, _, pixels = self.m.picture()
            wrong = None
            for w in self.windows:
                for y in range(session.TEXT_AT + 3 * graphics.HEIGHT):
                    for x in range(w.width):
                        at = ((w.y + y) * width + w.x + x) * 3
                        if wrong is None and pixels[at:at + 3] != w.pixel(x, y):
                            wrong = f"'{w.name}' is wrong at {x}, {y}"
            if wrong is None:
                return
            if time.time() > end:
                raise two.Failed(f"{what} {wrong}")


def find_mice(m):
    """qemu's number for each: PS/2's, and then USB's."""
    s = socket.socket(socket.AF_UNIX)
    s.connect(m.monitor)
    s.settimeout(1)
    s.sendall(b"info mice\n")
    said = b""
    try:
        while more := s.recv(4096):
            said += more
    except TimeoutError:
        pass
    s.close()
    found = {}
    for number, name in re.findall(r"Mouse #(\d+): ([^\r\n]*)", said.decode()):
        found[2 if "HID" in name or "USB" in name else 1] = int(number)
    if len(found) != 2:
        raise two.Failed(f"qemu doesn't have two mice:\n{said.decode()}")
    return found


def log_in(qmp, s, font):
    """Someone else, at the second keyboard. Returns their window."""
    left = s.windows[0]
    qmp.press("alt", "f6")
    left.keys, left.mouse = False, ""
    s.colours("does logging in take the keys from what's there ?", {"left": windows.OTHER, "right": windows.ACTIVE})
    qmp.type("scott")
    qmp.type("wrong")
    s.corner(SECOND)
    s.colours("and with the wrong password ?", {"left": windows.OTHER, "right": windows.ACTIVE})
    qmp.type("scottspass")
    end = time.time() + 10
    while s.has(SECOND * 100):
        if time.time() > end:
            raise two.Failed("they didn't log in")
    qmp.press("alt", "f2")
    s.corner(SECOND)
    qmp.type("gewindow theirs 32,112,32 200 150")
    theirs = session.Window(font, "theirs", (32, 112, 32), (0, 0), (200, 150))
    theirs.x, theirs.y = s.corner(theirs.colour)
    s.use(2)
    s.drag((theirs.x + 20, theirs.y - 12), (0, 350))
    theirs.y += 350
    theirs.keys = True
    s.windows.append(theirs)
    s.go(theirs.x + 20, theirs.y + 100)
    theirs.mouse = "20,100 0"
    return theirs


def another_user(m, qmp, s, font):
    """Someone else can log in at the second keyboard, and each only uses their own windows."""
    left, right = s.windows
    theirs = log_in(qmp, s, font)
    s.inside("does someone else have a window here too ?")
    s.colours("in their colour ?", {"left": windows.OTHER, "right": windows.ACTIVE, "theirs": SECOND})
    qmp.press("k")
    m.press("l")
    theirs.typed, right.typed = "k", right.typed + "l"
    s.inside("does each type in their own ?")
    s.go(left.x + 30, left.y + 100)
    s.buttons(1, 0)
    qmp.press("m")
    theirs.typed += "m"
    theirs.mouse = ""
    s.use(1)
    s.go(theirs.x + 40, theirs.y + 100)
    s.buttons(1, 0)
    m.press("n")
    right.typed += "n"
    right.mouse = ""
    s.inside("and can't use the other's ?")
    s.drag((theirs.x + 60, theirs.y - 12), (100, 0))
    s.go(right.x + 30, right.y + 120)
    right.mouse = "30,120 0"
    qmp.press("f1")  # (which would take all of the screen)
    time.sleep(1)
    s.inside("or move them, or take the screen ?")
    share(m, qmp, s, theirs)
    qmp.press("alt", "f6")
    s.windows.remove(theirs)  # (and that keyboard's for the front window now, which is the right one)
    left.mouse = "30,100 0"
    s.inside("are the others the same once they've logged out ?")
    if s.has(theirs.colour * 40):
        raise two.Failed("someone's logged out, and their window's still there")


def share(m, qmp, s, theirs):
    """Someone can let the other use one of their windows, until they say not to."""
    left, right = s.windows[:2]
    qmp.press("alt", "f7")  # (only their own window)
    x, y = s.corner(SECOND)
    s.says("the box", x + graphics.WIDTH, y + 2, "Who can use: theirs")
    s.says("the box", x + graphics.WIDTH, y + 2 * graphics.HEIGHT, " tester               only looks ")
    qmp.press("ret")
    s.title(right, "tester: right")
    m.press("alt-f7")
    m.press("spc", "ret")
    s.title(right, "tester, scott: right")
    s.use(2)
    s.go(right.x + 40, right.y + 110)
    s.buttons(1, 0)
    qmp.press("o")
    m.press("p")
    right.typed += "op"
    right.mouse = "40,110 0"
    theirs.keys = False
    s.inside("can someone else use a window that's shared with them ?")
    m.press("alt-f7")
    m.press("spc", "ret")
    s.title(right, "tester: right")
    theirs.keys = True
    right.mouse = "30,120 0"  # (the other mouse is still there)
    qmp.press("q")
    m.press("r")
    theirs.typed += "q"
    right.typed += "r"
    s.inside("and not once it isn't ?")
    s.go(right.x + 50, right.y + 110)
    s.buttons(1, 0)
    qmp.press("s")
    theirs.typed += "s"
    s.inside("or by clicking on it ?")
    s.go(left.x + 30, left.y + 100)
    s.use(1)
    s.go(right.x + 31, right.y + 120)
    s.go(right.x + 30, right.y + 120)
    right.mouse = "30,120 0"


def check(m, font):
    """All of it."""
    left = session.Window(font, "left", (144, 32, 32), (48, 64), (300, 200))
    right = session.Window(font, "right", (32, 32, 144), (80, 96), (300, 200))
    m.ready(60)
    qmp = Qmp(os.path.join(m.work, "qmp.sock"))
    end = time.time() + 30
    while "Login: x" not in m.screen():  # (its driver can take longer to start)
        if time.time() > end:
            raise two.Failed("the second keyboard doesn't work")
        qmp.press("ctrl", "1")  # (it's for the same screen)
        qmp.press("x")
        time.sleep(1)
    m.press(*["backspace"] * 40)
    m.crash()
    for w in (left, right):
        session.run(m, w.name, w.colour, w.width, w.height)
        time.sleep(1)
    m.press("f1", "f4")
    s = Screen(m)
    s.mice = find_mice(m)
    s.x, s.y = s.width // 2, s.height // 2
    s.places[2] = (s.x, s.y)
    s.windows = [left, right]
    s.use(1)
    m.join_mouse(1)  # (only the one that qemu starts with has been)
    s.drag((right.x + 60, right.y - 12), (500, 200))
    right.x += 500
    right.y += 200
    right.keys = True
    s.go(right.x + 60, right.y - 100)
    s.inside("are there two windows ?")
    print("seats: do both keyboards type in the same one ?")
    m.press("a")
    qmp.press("b")
    right.typed = "ab"
    s.inside("and it has what they did ?")
    print("seats: can the second keyboard have a mouse ?")
    qmp.press("alt", "f5")
    s.bar("Click with the mouse that goes with that keyboard")
    s.use(2)
    s.buttons(1, 0)
    s.bar("F1: the console")
    s.go(left.x + 20, left.y + 150)
    s.buttons(1, 0)
    left.keys, left.mouse = True, "20,150 0"
    s.inside("does the other window have keys too now ?")
    s.colours("does each have its own colour ?", {"left": SECOND, "right": windows.ACTIVE})
    qmp.key("shift", True)
    qmp.press("c")  # (not for long, or it's typed again)
    m.press("d", "e")
    qmp.press("f")
    qmp.key("shift", False)
    m.press("shift-g")
    qmp.press("h")
    right.typed += "deG"
    left.typed = "CFh"
    s.inside("can both type at once, and only one's shift is held ?")
    s.use(1)
    s.go(right.x + 30, right.y + 120)
    s.buttons(1)
    s.use(2)
    s.go(left.x + 25, left.y + 155)
    s.buttons(3)  # (qemu only says what's changed since the other mouse, so this is the right button)
    right.mouse, left.mouse = "30,120 1", "25,155 2"
    s.inside("and both hold a button ?")
    s.buttons(1)
    s.use(1)
    s.buttons(0)
    right.mouse, left.mouse = "30,120 0", "25,155 0"
    s.inside("and let go ?")
    m.press("f1", "f4")
    s.colours("are they still apart after seeing the console ?", {"left": SECOND, "right": windows.ACTIVE})
    another_user(m, qmp, s, font)
    qmp.press("alt", "f5")
    s.colours("and can they be one again ?", {"left": windows.OTHER, "right": windows.ACTIVE})
    qmp.press("i")
    m.press("j")
    right.typed += "ij"
    left.keys, left.mouse = False, ""
    s.inside("with every key for one window ?")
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="seats."))
    os.makedirs(os.path.join(work, "seats"), exist_ok=True)
    font = graphics.read_font(args.font)
    extra = ("-smp", str(args.processors), "-qmp", f"unix:{work}/seats/qmp.sock,server,nowait", "-device", "secondary-vga,id=second",
             "-device", "qemu-xhci,id=usb", "-device", "usb-kbd,display=second,bus=usb.0", "-device", "usb-mouse,bus=usb.0")
    m = graphics.Graphics(font, args, work, "seats", "52:54:00:12:34:56", "user", extra, programs="graphics")
    try:
        check(m, font)
    except two.Failed as e:
        print(f"seats: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("seats: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
