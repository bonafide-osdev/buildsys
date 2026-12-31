#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and lock its screen: when that's asked for, and when nobody has used it for a while.

locking.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. DIR/locking has what the machine said, and a picture of its screen.
"""
import argparse
import importlib.util
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("seats", os.path.join(HERE, "seats.py"))
seats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seats)
session, windows, graphics, two = seats.session, seats.windows, seats.graphics, seats.two
RED, GREEN = bytes((144, 32, 32)), bytes((32, 112, 32))


def say(what):
    """What's next."""
    print(f"locking: {what}")


def locked(m, seconds=10):
    """Wait until a text screen is, with nothing else on it."""
    m.wait_screen("Locked by tester", seconds)
    if "crash 0.1" in m.screen() or "Hello" in m.screen():
        raise two.Failed(f"it's locked, and something can still be seen:\n{m.screen()}")


def text(m):
    """On the console."""
    say("does lock lock it ?")
    m.type("lock")
    locked(m)
    say("can anything else be seen, or done ?")
    m.type("wrong")
    m.wait_screen("Sorry, that's not right", 10)
    m.press("f1", "f2", "f3", "f4", "ctrl-1")
    locked(m)
    say("and the right password ?")
    m.press(*["backspace"] * 5)
    m.type("imatester")
    m.wait_screen("crash 0.1 started", 10)
    m.type("echo still here")
    m.wait_screen("still here", 10)
    if "wrong" in m.screen() or "imatester" in m.screen():
        raise two.Failed("a program was told what was typed while it was locked")
    m.press("alt-f8")
    locked(m)
    m.type("testpass")  # (they have two)
    m.wait_screen("still here", 10)
    say("does it lock by itself ?")
    m.type("lock after 5 seconds")
    start = time.time()
    locked(m, 20)
    if time.time() - start < 3:
        raise two.Failed("that was too soon")
    m.type("imatester")
    m.wait_screen("still here", 10)
    m.type("lock after 7")
    m.type("sync")
    m.type("showargs synced")
    m.wait_screen("[synced]", 20)


def shown(s, what, wanted, seconds=10):
    """Can each of these windows be seen ?"""
    end = time.time() + seconds
    while True:
        have = {name: s.has(colour * 40) for name, colour in (("red", RED), ("green", GREEN))}
        if have == wanted:
            return
        if time.time() > end:
            raise two.Failed(f"{what} {have}")
        time.sleep(0.2)


def box(s, colour):
    """Is there one that wants the password, in this colour ?"""
    x, y = s.corner(colour)
    s.says("the box", x + graphics.WIDTH, y + 2, "Locked")


def with_windows(m, qmp, s):
    """And with windows."""
    say("can they be locked ?")
    shown(s, "is there a window ?", {"red": True, "green": False})
    m.press("alt-f8")
    shown(s, "can it still be seen ?", {"red": False, "green": False})
    box(s, windows.ACTIVE)
    say("can the console be used instead ?")
    m.press("f1")
    time.sleep(1)
    box(s, windows.ACTIVE)
    m.type("wrong")
    x, y = s.corner(windows.ACTIVE)
    s.says("the box", x + graphics.WIDTH, y + 5 * graphics.HEIGHT + graphics.HEIGHT // 4, "Sorry, that's not right")
    m.type("imatester")
    shown(s, "is it back ?", {"red": True, "green": False})
    m.press("a")
    s.windows[0].typed = "a"
    s.inside("does it only have what was typed after that ?")
    say("can someone else use the screen while it's locked ?")
    qmp.press("alt", "f5")
    s.bar("Click with the mouse that goes with that keyboard")
    s.use(2)
    s.buttons(1, 0)
    m.press("alt-f8")
    box(s, windows.ACTIVE)
    box(s, seats.SECOND)
    qmp.press("alt", "f6")
    qmp.type("scott")
    qmp.type("scottspass")
    end = time.time() + 10
    while s.has(seats.SECOND * 100):
        if time.time() > end:
            raise two.Failed("they didn't log in")
    qmp.press("alt", "f2")
    s.corner(seats.SECOND)
    qmp.type("gewindow green 32,112,32 200 150")
    shown(s, "do they only see their own ?", {"red": False, "green": True}, 20)
    m.type("imatester")
    shown(s, "and then both ?", {"red": True, "green": True})
    say("does only the one who's gone away lock ?")
    m.press("f1")
    m.wait_screen("Hello tester", 10)
    m.press("ctrl-1")
    m.type("lock after 5 seconds")
    m.press("f1", "f4")
    shown(s, "is what's theirs still there ?", {"red": True, "green": True})
    end = time.time() + 25
    while s.has(RED * 40):
        qmp.press("z")
        if time.time() > end:
            raise two.Failed("it didn't lock")
    shown(s, "and the other's ?", {"red": False, "green": True})
    m.type("imatester")
    shown(s, "and is it back ?", {"red": True, "green": True})
    s.use(1)


def check(m, font):
    """All of it."""
    red = session.Window(font, "red", tuple(RED), (48, 64), (300, 200))
    m.ready(60)
    qmp = seats.Qmp(os.path.join(m.work, "qmp.sock"))
    end = time.time() + 30
    while "Login: x" not in m.screen():  # (its driver can take longer to start)
        if time.time() > end:
            raise two.Failed("the second keyboard doesn't work")
        qmp.press("ctrl", "1")  # (it's for the same screen)
        qmp.press("x")
        time.sleep(1)
    m.press(*["backspace"] * 40)
    m.crash()
    text(m)
    m.type("lock never")
    session.run(m, "red", RED, red.width, red.height)
    m.press("f1", "f4")
    s = seats.Screen(m)
    s.mice = seats.find_mice(m)
    s.x, s.y = s.width // 2, s.height // 2
    s.places[2] = (s.x, s.y)
    red.keys = True
    s.windows = [red]
    s.use(1)
    s.go(s.width - 20, 20)
    s.inside("is there a window ?")
    with_windows(m, qmp, s)
    m.never(two.BAD)


def make_disk(work):
    """One with a home for tester."""
    disk = os.path.join(work, "home.img")
    with tempfile.TemporaryDirectory() as root, open(disk, "wb") as f:
        os.makedirs(os.path.join(root, "home/tester"))
        f.truncate(8 << 20)
        f.flush()
        two.boot_test.mke2fs(disk, root, "-L", "HARD")
    subprocess.run(["debugfs", "-w", "-R", "set_inode_field home/tester uid 1", disk], check=True, capture_output=True)
    return ["-drive", f"file={disk},format=raw,if=ide,index=0"]


def remembered(m):
    """The next time that it's started."""
    say("is the time remembered ?")
    m.ready(60)
    m.crash()
    m.type("lock what")
    m.wait_screen("Yours lock after 0:05 minutes", 10)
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="locking."))
    os.makedirs(os.path.join(work, "locking"), exist_ok=True)
    font = graphics.read_font(args.font)
    extra = ["-smp", str(args.processors), *make_disk(work)]
    second = ["-qmp", f"unix:{work}/locking/qmp.sock,server,nowait", "-device", "secondary-vga,id=second", "-device", "qemu-xhci,id=usb",
              "-device", "usb-kbd,display=second,bus=usb.0", "-device", "usb-mouse,bus=usb.0"]
    for name, more, look in (("locking", second, lambda m: check(m, font)), ("again", [], remembered)):
        m = graphics.Graphics(font, args, work, name, "52:54:00:12:34:56", "user", extra + more, programs="graphics")
        try:
            look(m)
        except two.Failed as e:
            print(f"locking: FAIL: {e} (see {work})")
            return 1
        finally:
            m.qemu.kill()
            m.qemu.wait()
    print("locking: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
