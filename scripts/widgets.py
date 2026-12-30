#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD in a graphics mode, and use a window that has one of everything in libwidget, and the launcher.

widgets.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N]

FONT is libdraw's font/spleen-8x16.bdf. DIR/widgets has what the machine said, and a picture of its screen. The window is
package/libtest/widgets.c's: its last line says what was done.
"""
import argparse
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("terminal", os.path.join(HERE, "terminal.py"))
terminal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(terminal)
graphics, two = terminal.graphics, terminal.two

GAP = 8  # (libwidget's, around everything)
# Where the middle of each is, from the top left of what's in the window
MENU_FILE, MENU_SAY = (28, 20), (76, 20)
MENU_SAY_SECOND = (90, 63)
ENTRY = (150, 52)
LIST_LINE_2 = (60, 97)
TICK, BUTTON = (16, 174), (240, 174)


class Widgets(terminal.Desktop):
    """The window with one of everything."""

    def said(self):
        """Its last line."""
        where, picture = self.front()
        if where is None or self.title() != "Widgets":
            return ""
        return self.text(picture, where[0] + GAP, where[1] + where[3] - GAP - terminal.HEIGHT, 32, 1).strip()

    def says(self, text):
        """Until it's this."""
        self.wait(f"it doesn't say '{text}'", lambda: self.said() == text)

    def click(self, where, *buttons):
        """The mouse's button, there."""
        (x, y, _, _), _ = self.front()
        self.mouse.go(x + where[0], y + where[1])
        for button in buttons or (1, 0):
            self.mouse.buttons(button)

    def lines(self):
        """What can be seen of the launcher's list."""
        where, picture = self.front()
        if where is None or self.title() != "Start a program":
            return []
        return self.text(picture, where[0] + 13, where[1] + 65, 20, 10).split()


def check_keys(d):
    """Without the mouse."""
    m = d.m
    print("widgets: do they work with the keyboard ?")
    d.start("widgets")
    d.wait_title("Widgets")
    d.says("Nothing yet")
    m.type("Hello", enter=False)
    d.says("Typed 'Hello'")
    m.press("home", "delete", "shift-j", "end", "backspace")
    d.says("Typed 'Jell'")
    m.press("ret")
    d.says("Entered")
    m.press("tab", "down", "down", "end")
    d.says("Line 100")
    m.press("pgup")
    d.says("Line 95")
    m.press("ret")
    d.says("Opened")
    m.press("tab", "spc")
    d.says("The button can't be used")
    m.press("tab")  # (so this is the entry, as the button's passed over)
    m.type("a", enter=False)
    d.says("Typed 'a'")
    m.press("shift-tab", "spc")
    d.says("The button can be used")
    m.press("tab", "spc")
    d.says("Pressed")
    m.press("f10", "right", "down", "ret")
    d.says("The second item")


def check_mouse(d):
    """With it."""
    m = d.m
    print("widgets: and with the mouse ?")
    d.click(BUTTON)
    d.says("Pressed")
    d.click(TICK)
    d.says("The button can't be used")
    d.click(BUTTON)
    d.click(TICK)
    d.says("The button can be used")
    d.click(MENU_SAY)
    d.click(MENU_SAY_SECOND)
    d.says("The second item")
    m.press("tab")  # (the button that was clicked last isn't there: this is what's after the tick)
    m.press("spc")
    d.says("Pressed")
    d.click(LIST_LINE_2)
    d.says("Line 96")  # (the top one is 95, from page up)
    d.click(ENTRY)
    m.type("b", enter=False)
    d.says("Typed 'ab'")
    m.press("ctrl-c", "ctrl-v")
    d.says("Typed 'abab'")
    m.press("backspace", "backspace")
    d.says("Typed 'ab'")


def check_size(d):
    """Larger, and closed."""
    print("widgets: does it all move when the window's larger ?")
    (x, y, width, height), _ = d.front()
    d.mouse.go(x + width + 1, y + height + 1)
    d.mouse.buttons(1)
    d.mouse.go(x + width + 101, y + height + 81)
    d.mouse.buttons(0)
    d.wait("it isn't larger", lambda: d.front()[0][2:] == (width + 100, height + 80))
    d.says("Typed 'ab'")
    d.click((BUTTON[0] + 100, BUTTON[1] + 80))
    d.says("Pressed")
    d.click(MENU_FILE)
    d.click((MENU_FILE[0], MENU_SAY_SECOND[1] - 20))
    d.wait_title(None)


def check_launcher(d):
    """Choosing a program."""
    m = d.m
    print("widgets: does the launcher list the programs ?")
    d.mouse.away()  # (it would be in front of what's read)
    m.press("alt-f2")
    d.wait_title("Start a program")
    d.wait("there aren't any programs", lambda: len(d.lines()) == 10)
    m.type("widg", enter=False)
    d.wait("only widgets starts with that", lambda: d.lines() == ["widgets"])
    m.press("tab", "down", "ret")
    d.wait_title("Widgets")
    d.close()
    d.mouse.away()
    d.wait_title(None)
    m.press("alt-f2")
    d.wait_title("Start a program")
    m.press("esc")
    d.wait_title(None)


def check(m):
    """All of it."""
    m.ready(60)
    m.type("tester")
    m.type("imatester")
    m.wait_screen("F4 to see your windows", 20)
    m.press("f4")
    d = Widgets(m)
    d.wait("the windows aren't shown", lambda: m.picture()[2][:3] == graphics.BACKGROUND)
    d.mouse.x, d.mouse.y = d.mouse.width // 2, d.mouse.height // 2
    d.wait_title(None)
    d.mouse.go(d.mouse.width - 1, d.mouse.height - 1)
    check_keys(d)
    check_mouse(d)
    check_size(d)
    check_launcher(d)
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
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="widgets."))
    font = graphics.read_font(args.font)
    m = graphics.Graphics(font, args, work, "widgets", "52:54:00:12:34:56", "user", ("-smp", str(args.processors)), programs="graphics")
    try:
        check(m)
    except two.Failed as e:
        print(f"widgets: FAIL: {e}")
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("widgets: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
