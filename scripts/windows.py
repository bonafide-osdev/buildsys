#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and use the windows of a real session: xw-multiplexer's server, on this computer.

windows.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

It's for build.sh --xwm, which has that server and the program whose windows they are (scripts/xwm/window.c). FONT is
libdraw's font/spleen-8x16.bdf. DIR/windows has what the machine and the programs said, and a picture of the screen.
"""
import argparse
import importlib.util
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("graphics", os.path.join(HERE, "graphics.py"))
graphics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graphics)
two = graphics.two

# (the graphics engine's)
TITLE, EDGE = 24, 4
ACTIVE, OTHER = b"\x1e\x82\x6e", b"\x70\x70\x70"
TITLE_TEXT = b"\xf0\xf0\xf0"
CROSS = 8  # (how large a close box's cross is. It's as far from the box's edges)
MENU = (30, 50, 80, 60)  # (window.c's: where it is in its window, and its size)


class Program:
    """A program on this computer that writes a log."""

    def __init__(self, work, name, args, env):
        self.name = name
        path = os.path.join(work, name + ".log")
        with open(path, "wb") as f:
            # pylint: disable-next=consider-using-with
            self.qemu = subprocess.Popen(args, env={**os.environ, **env}, stdout=f, stderr=subprocess.STDOUT)
        self.log = two.Log(self, path)

    def stop(self):
        """End it."""
        self.qemu.kill()
        self.qemu.wait()


class Relay(threading.Thread):
    """Lets qemu's machine connect to a session, which only has a Unix socket. It's only for this computer."""

    def __init__(self, path):
        super().__init__(daemon=True)
        self.path = path
        self.spoil = False  # does the next one get something that's wrong ?
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.ended = threading.Event()  # (a connection has)

    def run(self):
        while True:
            them, _ = self.listener.accept()
            if self.spoil:
                them.sendall(b"This isn't a session at all. " * 9)
                threading.Thread(target=self.copy, args=(them, them), daemon=True).start()
                continue
            session = socket.socket(socket.AF_UNIX)
            session.connect(self.path)
            for a, b in ((them, session), (session, them)):
                threading.Thread(target=self.copy, args=(a, b), daemon=True).start()

    def dropped(self, seconds):
        """Wait until the machine doesn't want it any more."""
        if not self.ended.wait(seconds):
            raise two.Failed("the graphics engine still has a session that it shouldn't")

    def copy(self, a, b):
        """All that one says goes to the other."""
        try:
            while data := a.recv(65536):
                b.sendall(data)
        except OSError:
            pass
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.ended.set()


class Window(Program):
    """One of window.c's, and where it should be."""

    def __init__(self, work, name, colour, place, size, env, own=False):
        self.colour, self.own = colour, own
        self.x, self.y = place
        self.width, self.height = size
        self.changed = False
        self.menu = False
        super().__init__(work, name, ["xwm-window", name, ",".join(map(str, colour)), *map(str, size), *(["own"] if own else [])], env)

    def says(self, pattern, seconds=10):
        """Wait for it to say this."""
        return self.log.wait(re.escape(self.name) + ": " + pattern, seconds)

    def pixel(self, x, y):
        """The same as its colour_at, and its menu's."""
        r, g, b = self.colour
        if self.changed and 40 <= x < 72 and 40 <= y < 56:
            r, g, b = 0xFF, 0xC0, 0
        else:
            r, g = r ^ (x & 15), g ^ (y & 15)
        left, top, width, height = MENU
        if self.menu and left <= x < left + width and top <= y < top + height:
            if x < left + width // 2:
                return bytes((0x10, 0x20, 0x30))
            left = 255 - 0x80
            r, g, b = ((c + (old * left + 127) // 255) for c, old in ((0x40, r), (0x20, g), (0, b)))
        return bytes((r, g, b))


class Screen:
    """The machine's, with its mouse and the windows that should be on it (the front one is the last)."""

    test = "windows"  # (what's using it)

    def __init__(self, m):
        self.m = m
        self.windows = []
        self.x = self.y = 0
        self.width, self.height = m.size

    def go(self, x, y):
        """Move the mouse to here."""
        graphics.move(self.m, x - self.x, y - self.y)
        self.x, self.y = x, y

    def buttons(self, *states):
        """Have these pressed (1: left, 2: right, 4: middle), one after another."""
        two.boot_test.monitor(self.m.monitor, *(f"mouse_button {s}" for s in states))

    def away(self):
        """The mouse is where there's nothing else."""
        self.go(self.width - 1, self.height - 1)

    def drag(self, start, by, asks=None):
        """Press here, move by this, and let go. asks: the window whose program has to ask for that. (It's told that the button
        isn't held any more once it has. That could be a while, on a busy machine)"""
        self.go(*start)
        self.buttons(1)
        if asks is not None:
            asks.says("button 272 pressed")
            asks.says("button 272 released")
        self.go(start[0] + by[0], start[1] + by[1])
        self.buttons(0)

    def front(self, w):
        """It is now."""
        self.windows.remove(w)
        self.windows.append(w)

    def wrong(self):
        """What isn't as it should be ? None: it's all right. (The mouse is away)"""
        width, height, pixels = self.m.picture()
        if width == 0:
            return "there's no picture"
        want = bytearray(graphics.BACKGROUND * (width * height))

        def fill(x, y, w, h, colour):
            for j in range(max(y, 0), min(y + h, height)):
                left, right = max(x, 0), min(x + w, width)
                want[(j * width + left) * 3:(j * width + right) * 3] = colour * (right - left)

        titles = []
        for w in self.windows:
            if not w.own:
                colour = ACTIVE if w is self.windows[-1] else OTHER
                fill(w.x - EDGE, w.y - TITLE - EDGE, w.width + 2 * EDGE, w.height + TITLE + 2 * EDGE, colour)
                titles.append((w.x, w.y - TITLE, w.width - TITLE))
                left, top = w.x + w.width - TITLE + CROSS, w.y - TITLE + CROSS
                for i in range(CROSS):
                    fill(left + i, top + i, 2, 1, TITLE_TEXT)
                    fill(left + CROSS - 1 - i, top + i, 2, 1, TITLE_TEXT)
            for j in range(w.height):
                row = b"".join(w.pixel(i, j) for i in range(w.width))
                if 0 <= w.y + j < height:
                    want[((w.y + j) * width + w.x) * 3:((w.y + j) * width + w.x + w.width) * 3] = row
        for y in range(height - TITLE):  # (not the bar)
            is_row, want_row = pixels[y * width * 3:(y + 1) * width * 3], want[y * width * 3:(y + 1) * width * 3]
            if is_row != want_row:
                for x in range(width):
                    if is_row[x * 3:x * 3 + 3] != want_row[x * 3:x * 3 + 3] and \
                            not any(tx <= x < tx + tw and ty <= y < ty + TITLE for tx, ty, tw in titles):
                        return f"{x}, {y} is {is_row[x * 3:x * 3 + 3].hex()} and not {want_row[x * 3:x * 3 + 3].hex()}"
        if self.windows and not self.windows[-1].own:
            w = self.windows[-1]
            x, y = w.x + graphics.WIDTH // 2, w.y - TITLE + 4
            text = "".join(self.m.which(b"".join(
                pixels[((y + j) * width + x + i * graphics.WIDTH) * 3:((y + j) * width + x + (i + 1) * graphics.WIDTH) * 3]
                for j in range(graphics.HEIGHT))) or "~" for i in range(len(w.name)))
            if text != w.name:
                return f"its title is '{text}' and not '{w.name}'"
        return None

    def check(self, what):
        """Wait until it's all as it should be."""
        print(f"{self.test}: {what}")
        self.away()
        end = time.time() + 10
        while (wrong := self.wrong()) is not None:
            if time.time() > end:
                raise two.Failed(f"{what} {wrong}")
            time.sleep(0.2)


def check_input(s, red, blue):
    """Keys and the mouse go to the right one."""
    m = s.m
    m.press("c")
    blue.says("key 46 pressed")
    blue.says("key 46 released")
    blue.changed = True
    s.check("does a key go to the new window ?")
    s.go(red.x + 5, red.y + 7)
    red.says(r"pointer (?:enters )?at 5, 7\.")
    s.buttons(1, 0)
    red.says("has the keyboard")
    red.says(r"button 272 pressed at 5, 7\.")
    red.says(r"button 272 released at 5, 7\.")
    blue.says("hasn't the keyboard")
    s.front(red)
    s.check("does clicking on a window bring it to the front ?")
    red.says("pointer leaves")
    m.press("shift-a", "caps_lock", "caps_lock", "f4")
    for line in ("key 42 pressed", r"modifiers 1 0\.", "key 30 pressed", "key 30 released", "key 42 released", r"modifiers 0 0\.",
                 "key 58 pressed", r"modifiers 0 2\.", "key 58 released", "key 58 pressed", r"modifiers 0 0\.", "key 62 pressed"):
        red.says(line)
    print("windows: does a button that's held keep the mouse in its window ?")
    s.go(red.x + 20, red.y + 20)
    s.buttons(4)
    red.says(r"button 274 pressed at 20, 20\.")
    s.go(red.x + 600, red.y + 20)
    red.says(r"pointer at 600, 20\.")
    s.buttons(0)
    red.says(r"button 274 released at 600, 20\.")
    red.says("pointer leaves")
    print("windows: does the wheel work ?")
    s.go(red.x + 20, red.y + 20)
    two.boot_test.monitor(m.monitor, "mouse_move 0 0 1", "mouse_move 0 0 -1")
    found = sorted(int(red.says(r"wheel 0 by (-?\d+)\.")[1]) for _ in range(2))
    if found != [-15, 15]:
        raise two.Failed(f"it was turned {found}")


def check_moving(s, red, blue):
    """Windows can be moved, and have other sizes."""
    s.drag((red.x + 60, red.y - 10), (150, 120))
    red.x += 150
    red.y += 120
    s.check("can a window be moved ?")
    s.drag((red.x + red.width + 1, red.y + red.height + 1), (60, 40))
    red.width += 60
    red.height += 40
    red.says(r"size \d+ \d+ resizing active\.")
    red.says(rf"size {red.width} {red.height} active\.")
    s.check("can its size change ?")
    s.drag((red.x - 2, red.y - TITLE - 2), (30, -20))
    red.x += 30
    red.width -= 30
    red.y -= 20
    red.height += 20
    red.says(rf"size {red.width} {red.height} active\.")
    s.check("and from its top left ?")
    s.drag((blue.x + 5, blue.y + 5), (20, 200), blue)
    blue.x += 20
    blue.y += 200
    s.front(blue)
    s.check("can one that draws its own edges be moved ?")
    s.drag((blue.x + blue.width - 3, blue.y + blue.height - 3), (-50, 30), blue)
    blue.width -= 50
    blue.height += 30
    s.check("and can its size change ?")
    s.drag((blue.x + blue.width + 1, blue.y + 60), (40, 0))
    blue.width += 40
    s.check("and from beside it ?")
    s.m.press("alt-tab")
    s.front(red)
    s.check("does alt and tab bring the other to the front ?")


def check_menu(s, red):
    """A menu, half of which can be seen through."""
    s.m.press("m")
    red.says("its menu is at 30, 50")
    red.menu = True
    s.check("is a menu where it should be ?")
    s.go(red.x + MENU[0] + 9, red.y + MENU[1] + 11)
    red.says(r"pointer (?:enters )?at 9, 11 in its menu\.")
    s.buttons(1, 0)
    red.says(r"button 272 released at 9, 11 in its menu\.")
    s.m.press("m")
    red.says("its menu is closed")
    red.menu = False
    s.check("does it go ?")


def check_console(s, red):
    """The console has the screen, and then they do again."""
    s.go(red.x + 9, red.y + 9)
    red.says("pointer (?:enters )?at 9, 9")
    s.m.press("f1")
    red.says("pointer leaves")
    s.m.wait_screen("Hit ctrl + [num]", 15)
    if "~" in (screen := s.m.screen()):
        raise two.Failed("some of the windows are still there:\n" + screen)
    s.m.press("f4")
    red.says("pointer (?:enters )?at 9, 9")
    s.check("are they there after the console was ?")


def check_closing(s, red):
    """The close box asks its program, which decides."""
    x, y = red.x + red.width - TITLE // 2, red.y - TITLE // 2
    s.drag((x, y), (-80, 0))
    s.check("does moving away from the close box before letting go do nothing ?")
    s.m.press("k")
    red.says("key 37 released")
    s.go(x, y)
    s.buttons(1, 0)
    if ", but" not in red.says(r"asked to close(.*)\.")[1]:
        raise two.Failed("it was asked before the box was used")
    s.check("does a window stay if its program wants it to ?")
    s.go(x, y)
    s.buttons(1, 0)
    red.says(r"asked to close\.")
    red.says("ends")
    s.windows.remove(red)


def join(m, relay):
    """Start what shows its windows, in crash."""
    m.type(f"run /bfos/progs/xwjoin.bin 10.0.2.2 {relay.port}")


def check(m, work, programs):
    """All of it."""
    env = {"XDG_RUNTIME_DIR": work, "WAYLAND_DISPLAY": "test"}

    def session(name, more):
        programs.append(Program(work, name, ["xw-server", "--socket", name, "--no-run"], {**env, **more}))
        programs[-1].log.wait("waiting for clients", 10)
        r = Relay(os.path.join(work, f"xwm-{name}.viewer.sock"))
        r.start()
        return r

    def window(*args, **more):
        programs.append(Window(work, *args, env, **more))
        s.windows.append(programs[-1])
        return programs[-1]

    relay = session("test", {"XWM_FRAME_COMPRESS": "0"})
    squashed = session("squashed", {})
    m.ready(60)
    m.crash()
    s = Screen(m)
    red = window("red", (160, 32, 32), (48, 64), (200, 150))
    red.says("size")
    join(m, relay)
    red.says("has the keyboard", 20)
    m.press("f1", "f4")
    s.x, s.y = s.width // 2, s.height // 2
    s.check("is a window that was already there shown ?")
    blue = window("blue", (32, 32, 160), (80, 96), (300, 200), own=True)
    blue.says("has the keyboard")
    red.says("hasn't the keyboard")
    s.check("and a new one ?")
    check_input(s, red, blue)
    check_moving(s, red, blue)
    check_menu(s, red)
    check_console(s, red)
    check_closing(s, red)
    s.check("is what was behind a window that's gone drawn ?")
    m.press("c")
    blue.changed = False
    s.check("and does the next have the keyboard ?")
    print("windows: what if a session says something wrong ?")
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)
    # (what's in the log can be mixed up, with several processors. The session that's compressed has a window first)
    programs.append(Window(work, "other", (0, 0, 0), (0, 0), (50, 50), {**env, "WAYLAND_DISPLAY": "squashed"}))
    programs[-1].says("size")
    relay.spoil = True
    for r in (relay, squashed):
        if r.ended.is_set():
            raise two.Failed("a session was dropped early")
        join(m, r)
        r.dropped(20)
    m.press("f1", "f4")
    s.check("are the others still there ?")
    programs[0].stop()
    s.windows.clear()
    s.check("do its windows go when the session does ?")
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="windows."))
    programs = []
    m = graphics.Graphics(graphics.read_font(args.font), args, work, "windows", "52:54:00:12:34:56", "user",
                          ("-smp", str(args.processors)), programs="graphics")
    # (a socket's path can't be long, so theirs are in /tmp. They go with the container)
    sockets = tempfile.mkdtemp(prefix="w.")
    try:
        check(m, sockets, programs)
    except two.Failed as e:
        print(f"windows: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
        for p in programs:
            p.stop()
            with open(p.log.file, "rb") as f, open(os.path.join(m.work, p.name + ".log"), "wb") as to:
                to.write(f.read())
    print("windows: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
