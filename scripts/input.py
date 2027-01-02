#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD, and use its mice and keyboards: what the console heard from them is in the log.

input.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N]

There's a PS/2 keyboard and mouse, and then USB ones are plugged in. What the machine said is in DIR/input.
"""
import argparse
import importlib.util
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

NOTCH = 120  # (what the console calls one notch of a wheel)
HOLD = 1300  # (in ms)


class Mouse:
    """One of the machine's mice, and where it should be."""

    def __init__(self, m, number):
        self.m, self.number = m, number
        self.x = self.y = 0

    def move(self, x, y):
        """Move it."""
        self.x += x
        self.y += y
        two.boot_test.monitor(self.m.monitor, f"mouse_move {x} {y}")

    def click(self, button):
        """Press a button (1: left, 2: right, 3: middle), and let it go. Returns how many keys were held."""
        two.boot_test.monitor(self.m.monitor, f"mouse_button {1 << (button - 1)}", "mouse_button 0")
        return int(self.m.wait(rf"CONSOLE: mouse {self.number}, button {button} at {self.x}, {self.y} with (\d+) keys held\n", 10)[1])

    def wait_held(self, count, seconds):
        """Click until this many keys are held."""
        end = time.time() + seconds
        while (held := self.click(1)) != count:
            if time.time() > end:
                raise two.Failed(f"{held} keys are held, not {count}")

    def turn(self, notches):
        """Turn its wheel: away from the user is more than 0."""
        way = 1 if notches > 0 else -1
        total = 0
        two.boot_test.monitor(self.m.monitor, *[f"mouse_move 0 0 {way}"] * abs(notches))
        while total != notches * NOTCH:  # (they can come together)
            total += int(self.m.wait(rf"CONSOLE: mouse {self.number}, wheel (-?\d+), 0\n", 10)[1])
            if abs(total) > abs(notches * NOTCH):
                raise two.Failed(f"mouse {self.number}'s wheel was turned {total}, not {notches * NOTCH}")

    def check(self):
        """All that it can do."""
        self.move(20, 30)
        self.click(1)
        self.move(-50, -7)
        self.click(2)
        self.move(300, 200)  # (that's more than one message)
        self.click(3)
        self.turn(2)
        self.turn(-3)


def hold(m, keys):
    """Hold some keys. (qemu presses each this long after the last, and then lets each go like that too)"""
    two.boot_test.monitor(m.monitor, f"sendkey {'-'.join(keys)} {HOLD}")


def check_keys(m, mouse, *all_keys):
    """Are keys that are held known, and let go ? The mouse asks."""
    for keys in all_keys:
        hold(m, keys)
        mouse.wait_held(len(keys), len(keys) * HOLD / 1000 + 5)
        mouse.wait_held(0, len(keys) * HOLD / 1000 + 5)


def check(m):
    """Do all of it."""
    m.ready(90)
    m.crash()
    ps2 = Mouse(m, 1)
    print("input: does a mouse do nothing until it's joined ?")
    two.boot_test.monitor(m.monitor, "mouse_move 20 30", "mouse_button 1", "mouse_button 0", "mouse_button 2", "mouse_button 0",
                          "mouse_button 5", "mouse_button 0")
    time.sleep(2)
    m.never("CONSOLE: mouse 1, button")
    m.join_mouse(1)
    time.sleep(1)
    m.never("CONSOLE: mouse 1, button")  # (those were only for joining)
    print("input: does the PS/2 mouse work ?")
    ps2.check()
    print("input: are the PS/2 keyboard's keys let go ?")
    check_keys(m, ps2, ["a"], ["shift", "b"], ["ctrl", "alt", "shift_r", "right"], ["caps_lock"], ["caps_lock"])
    m.press("ret")

    print("input: do they still work once their driver's been restarted ?")
    m.type("drivers restart keyboard")
    m.wait("CONSOLE: mouse 1\n", 20)
    time.sleep(3)
    ps2.click(2)
    m.type("echo typed")
    m.wait_screen("\ntyped", 10)

    print("input: do USB ones ?")
    two.boot_test.monitor(m.monitor, "device_add usb-mouse,id=mouse,port=1,bus=usb.0")
    m.wait("USB-MOUSE: mouse 1 is ready, with a wheel", 20)
    usb = Mouse(m, 2)
    time.sleep(1)
    m.join_mouse(2)
    usb.check()
    two.boot_test.monitor(m.monitor, "device_add usb-kbd,id=kbd,port=2,bus=usb.0")
    m.wait("USB-KEYBOARD: keyboard 1 is ready", 20)
    time.sleep(1)
    check_keys(m, usb, ["shift_r", "c"], ["alt_r", "right"], ["num_lock"])

    print("input: is a key let go if its keyboard's unplugged ?")
    two.boot_test.monitor(m.monitor, "sendkey z 20000")
    usb.wait_held(1, 5)
    two.boot_test.monitor(m.monitor, "device_del kbd")
    m.wait("USB-KEYBOARD: keyboard 1 is gone", 10)
    usb.wait_held(0, 2)
    two.boot_test.monitor(m.monitor, "device_del mouse")
    m.wait("USB-MOUSE: mouse 1 is gone", 10)
    ps2.move(1, 2)
    ps2.click(1)
    m.never(two.BAD)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="input."))
    m = two.Machine(args, work, "input", "52:54:00:12:34:56", "user",
                    ("-device", "qemu-xhci,id=usb", "-smp", str(args.processors)), programs="usb")
    try:
        check(m)
    except two.Failed as e:
        print(f"input: FAIL: {e}")
        print(m.screen())
        print("\n".join(m.said().split("\n")[-60:]))
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("input: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
