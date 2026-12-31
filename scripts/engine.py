#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and have a window use all of the screen. Then restart the graphics engine under it.

engine.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. DIR/engine has what the machine said, and a picture of its screen.
"""
import argparse
import importlib.util
import os
import socket
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    """Another of the scripts."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seats, terminal = load("seats"), load("terminal")
session, windows, graphics, two = seats.session, seats.windows, seats.graphics, seats.two
RED = bytes((144, 32, 32))
RESTART = "drivers restart graphics-engine"


def say(what):
    """What's next."""
    print(f"engine: {what}")


def fills(s, w, what):
    """Wait until this has all of the screen, and there's nothing else there."""
    say(what)
    s.away()
    size = w.width, w.height
    w.width, w.height, w.full = s.width, s.height, True
    w.mouse = f"{s.x},{s.y} 0"  # (it's all over the screen, so the mouse is in it)
    text = {(x, y): w.pixel(x, y) for x in range(200) for y in range(session.TEXT_AT + 3 * graphics.HEIGHT)}
    row = w.colour * s.width
    end = time.time() + 10
    while True:
        width, height, pixels = s.m.picture()
        wrong = [at for at, colour in text.items() if pixels[(at[1] * width + at[0]) * 3:][:3] != colour]
        # (the pointer's in the last corner)
        wrong += [(0, y) for y in range(session.TEXT_AT + 3 * graphics.HEIGHT, height)
                  if pixels[y * width * 3:][:(width - 20) * 3] != row[:(width - 20) * 3]]
        if not wrong:
            break
        if time.time() > end:
            raise two.Failed(f"{what} it's wrong at {wrong[0]}")
        time.sleep(0.2)
    w.width, w.height, w.full = size + (False,)
    w.mouse = ""


def full(s, red):
    """All of the screen."""
    m = s.m
    s.look("is there a window ?")
    m.press("alt-f11")
    fills(s, red, "can it have all of the screen ?")
    m.press("a")
    red.typed = "a"
    fills(s, red, "and still be typed in ?")
    m.press("alt-f2")
    s.bar("F1: the console")
    m.press("esc")
    fills(s, red, "is the bar only there with another window ?")
    m.press("f1")
    m.wait_screen("Hello tester", 10)
    m.press("f4")
    fills(s, red, "is it the same after looking at the console ?")
    m.press("alt-f11")
    s.look("does it go back to where it was ?")
    m.press("f11")
    fills(s, red, "can a program ask for that ?")
    m.press("f11")
    s.look("and to go back ?")


def another(m, before):
    """Wait until there's another engine, after what the log had before. (The text console could be there for less time than
    looking at it takes)"""
    end = time.time() + 20
    while not all(two.boot_test.says(m.said()[before:], line) for line in ("the graphics engine has gone", "GE: started")):
        if time.time() > end:
            raise two.Failed("there isn't another engine")
        time.sleep(0.2)


def restart(m, s, d, red):
    """There's another engine."""
    say("do the windows come back if it's restarted ?")
    d.start("crash")
    d.wait_title("crash")
    d.wait_text("$")
    m.type("echo from before")
    d.wait_text("\nfrom before\n$")
    before = len(m.said())
    m.type(RESTART)
    another(m, before)
    s.corner(windows.ACTIVE)
    end = time.time() + 10
    while not s.has(RED * 40):
        if time.time() > end:
            raise two.Failed("only some of the windows are back")
    if d.title() != "crash":  # (they're in another order)
        m.press("alt-tab")
    d.wait_text("from before\n")
    m.type("echo and after")
    d.wait_text("\nand after\n$")
    m.press("alt-tab")
    d.wait_title("red")
    m.press("b")
    red.typed += "b"
    d.wait("what's typed isn't in it", lambda: text_in(d, 0) == red.typed)
    m.press("alt-tab")
    d.wait_title("crash")


def text_in(d, row):
    """A row of what gewindow's window says."""
    where, picture = d.front()
    x, y = where[0] + session.TEXT_AT, where[1] + session.TEXT_AT + row * graphics.HEIGHT
    return d.text(picture, x, y, 20, 1).replace("~", "").strip()


def locked(m, s, d):
    """Nor is that a way around the lock."""
    say("is it still locked, if that's when it's restarted ?")
    with socket.create_server(("", 0)) as server:
        server.settimeout(20)
        m.type(f"fetch 10.0.2.2:{server.getsockname()[1]}/wait")
        try:
            there, _ = server.accept()
        except TimeoutError as e:
            raise two.Failed("it didn't fetch anything") from e
        m.type(RESTART)  # (after that)
        m.press("alt-f8")
        end = time.time() + 10
        while s.has(RED * 40):
            if time.time() > end:
                raise two.Failed("it isn't locked")
        before = len(m.said())
        with there:
            there.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 3\r\n\r\nyes")
        another(m, before)
        x, y = s.corner(windows.ACTIVE)
        s.says("the box", x + graphics.WIDTH, y + 2, "Locked")
        if s.has(RED * 40):
            raise two.Failed("the windows can be seen")
        m.press("f1")
        time.sleep(1)
        s.says("the box", x + graphics.WIDTH, y + 2, "Locked")
        m.type("imatester")
        end = time.time() + 10
        while not s.has(RED * 40):
            if time.time() > end:
                raise two.Failed("the windows aren't back")


def check(m, font):
    """All of it."""
    red = session.Window(font, "red", tuple(RED), (48, 64), (300, 200))
    m.ready(60)
    m.crash()
    session.run(m, red.name, RED, red.width, red.height)
    m.press("f1", "f4")
    s = seats.Screen(m)
    s.x, s.y = s.width // 2, s.height // 2
    s.windows = [red]
    full(s, red)
    d = terminal.Desktop(m)
    restart(m, s, d, red)
    locked(m, s, d)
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="engine."))
    font = graphics.read_font(args.font)
    m = graphics.Graphics(font, args, work, "engine", "52:54:00:12:34:56", "user", ("-smp", str(args.processors)), programs="graphics")
    try:
        check(m, font)
    except two.Failed as e:
        print(f"engine: FAIL: {e} (see {work})")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("engine: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
