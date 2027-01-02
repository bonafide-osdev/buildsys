#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2027 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and log in with its login screen.

login.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. What the machine said is in DIR/login, with a picture of its screen (screen.ppm).
"""
import argparse
import importlib.util
import os
import socket
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("session", os.path.join(HERE, "session.py"))
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
graphics = session.graphics
two = graphics.two

RED = (144, 32, 32)
BOTH = "Press both buttons to use a mouse   F1: text"


class Screen:
    """What's where on the login screen."""

    def __init__(self, m):
        self.m = m
        self.width, self.height, _ = m.picture()
        self.x, self.y = m.box()

    def says(self, what, x, y, text):
        """Wait until there's this text at this place."""
        end = time.time() + 15
        # (where the next character goes has a line there)
        while (said := self.m.text_at(x, y, len(text))) != text and said.replace("~", " ", 1) != text:
            if time.time() > end:
                raise two.Failed(f"{what} says '{said}', not '{text}'")

    def box(self, name, password, line="Enter logs in"):
        """The box for logging in has these in it."""
        for what, x, y, text in (
                ("the box's title", 1, 2, "Log in"), ("the name", 11, 2 * 16, name.ljust(32)),
                ("the password", 11, 3 * 16 + 8, ("*" * len(password)).ljust(32)), ("the last line", 1, 5 * 16 + 4, line)):
            self.says(what, self.x + x * graphics.WIDTH, self.y + y, text)

    def bar(self, text):
        """The end of the bar at the bottom says this."""
        self.says("the bar", self.width - (len(text) + 1) * graphics.WIDTH, self.height - 24 + 4, text)

    def user(self, name):
        """The start of the bar says who's there."""
        self.says("the bar's start", graphics.WIDTH, self.height - 24 + 4, name)

    def same(self, what, before):
        """Nothing has changed."""
        time.sleep(1)
        if self.m.picture() != before:
            raise two.Failed(f"{what} did something")

    def press_in(self, password):
        """Give the password of whoever's name is there already."""
        self.m.type(password)
        self.user("tester ")

    def has(self, colour):
        """Is there a window with this colour ?"""
        return bytes(colour) * 40 in self.m.picture()[2]

    def wait_window(self, there):
        """Wait until there's the red window, or there isn't."""
        end = time.time() + 15
        while self.has(RED) != there:
            if time.time() > end:
                raise two.Failed("their window " + ("isn't there" if there else "can still be seen"))


def check_joining(m):
    """Nothing's used until it's been said that it's for this screen."""
    print("login: does it start with the login screen ?")
    m.wait_hint(60)
    s = Screen(m)
    print("login: does nothing happen before a keyboard or a mouse has been activated ?")
    before = m.picture()
    m.press("x", "f1", "f4", "ret")
    two.boot_test.monitor(m.monitor, "mouse_move 50 50", "mouse_button 1", "mouse_button 0", "mouse_button 3", "mouse_button 0")
    s.same("something that isn't for this screen", before)
    m.press("ctrl-1")
    s.box("", "")
    s.bar(BOTH)
    before = m.picture()
    two.boot_test.monitor(m.monitor, "mouse_move 50 50", "mouse_button 1", "mouse_button 0")
    s.same("a mouse that isn't for this screen", before)
    m.join_mouse()
    s.bar("F1: text")
    graphics.move(m, -s.width, -s.height)  # (or it's in front of the box)
    return s


def check_logging_in(m, s):
    """The wrong password, keys that do something once someone's there, and then the right one."""
    print("login: are the keys for windows nothing to it ?")
    before = m.picture()
    m.press("f2", "f3", "f4", "alt-f2", "alt-f6", "alt-f7", "alt-f8", "alt-f11", "ctrl-1")
    s.same("a key", before)
    print("login: is the wrong password wrong ?")
    m.type("tester")
    m.type("imanother", enter=False)
    s.box("tester", "imanother")
    m.press("ret")
    s.box("tester", "", "Sorry, that's not right")
    m.press("esc")
    s.box("", "")
    print("login: and the right one right ?")
    m.type("tester")
    m.type("imatester")
    s.user("tester ")
    if m.text_at(s.x + 8, s.y + 2, 6) == "Log in":
        raise two.Failed("the login screen's still there")


def check_back(m, s):
    """Logging out comes back to it, and nothing of theirs is left there."""
    print("login: do their windows go when they log out ?")
    m.press("f1")
    m.wait_screen("Hello tester", 15)
    m.press("f2")
    m.type("crash")
    m.wait_screen("$", 20)
    session.run(m, "red", RED, 300, 200)
    time.sleep(2)
    m.press("f1", "f4")
    s.wait_window(True)
    m.press("f1", "f3")
    s.box("tester", "")
    s.wait_window(False)
    print("login: are they still there when they're back ?")
    m.type("imatester")
    s.wait_window(True)
    m.press("f1", "f3")
    s.box("tester", "")


def check_text(m, s):
    """F1 and F4 go between it and logging in with text."""
    print("login: can it be done in text ?")
    m.press("a", "f1")
    m.wait_screen("Login:", 15)
    m.press("f4")
    s.box("tester", "*")  # (what was being typed)
    m.press("f1")
    m.wait_screen("Login:", 15)
    m.type("scott")
    m.type("scottspass")
    m.wait_screen("Hello scott", 15)
    m.press("f4")
    s.user("scott ")
    s.wait_window(False)
    m.press("f1", "f3")
    s.box("scott", "")


def check_restart(m, s):
    """The graphics engine is started again while nobody's logged in."""
    print("login: is it back if the graphics engine is restarted ?")
    s.press_in("imatester")
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)
    with socket.create_server(("", 0)) as server:  # (what's typed next waits for the answer)
        server.settimeout(20)
        m.type(f"fetch 10.0.2.2:{server.getsockname()[1]}/wait")
        try:
            there, _ = server.accept()
        except TimeoutError as e:
            raise two.Failed("it didn't fetch anything") from e
        m.type("drivers restart graphics-engine")
        m.press("f1", "f3")
        s.box("tester", "")
        m.type("half", enter=False)
        s.box("tester", "half")
        before = len(m.said())
        with there:
            there.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 3\r\n\r\nyes")
    end = time.time() + 20
    while not two.boot_test.says(m.said()[before:], "the graphics engine has gone"):
        if time.time() > end:
            raise two.Failed("the graphics engine wasn't restarted")
        time.sleep(0.2)
    m.wait_login("tester")
    graphics.move(m, -s.width, -s.height)  # (the new one has it in the middle)
    s.box("tester", "")  # (and what was typed has gone)
    s.wait_window(False)
    s.press_in("imatester")
    s.wait_window(True)


def check(m):
    """All of it."""
    s = check_joining(m)
    check_logging_in(m, s)
    check_back(m, s)
    check_restart(m, s)
    m.press("f1", "f3")
    s.box("tester", "")
    check_text(m, s)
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="login."))
    m = graphics.Graphics(graphics.read_font(args.font), args, work, "login", "52:54:00:12:34:56", "user",
                          ("-smp", str(args.processors)), programs="graphics")
    try:
        check(m)
    except two.Failed as e:
        print(f"login: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("login: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
