#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD, and start programs from crash: with arguments, here and in a new terminal. Then ping.

programs.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N] [--harddisk TARGET]

The program is mostly package/libtest's showargs. What the machine said is in DIR/programs.
"""
import argparse
import importlib.util
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def load(file):
    """Another of these scripts."""
    spec = importlib.util.spec_from_file_location(file, os.path.join(HERE, file + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


two = load("two-machines")


def programs(m):
    """Arguments, what's typed, and how they end."""
    print("programs: do they get their arguments ?")
    m.type('showargs one "two and three" four')
    m.wait_screen("It has 4: [showargs] [one] [two and three] [four]", 15)
    m.type("showargs")
    m.wait_screen("It has 1: [showargs]", 15)
    m.type("showargs  1 2 3 4   5 6 7 8 9 10 '' 12 ")
    m.wait_screen("It has 13: [showargs] [1] [2] [3] [4] [5] [6] [7] [8] [9] [10] [] [12]", 15)
    print("programs: does crash know what they returned ?")
    m.type("showargs return 42")
    m.wait_screen("(showargs returned 42)", 15)
    m.type("showargs exit 43")
    m.wait_screen("(showargs returned 43)", 15)
    m.type("showargs lots")
    m.wait_screen("That was 10000", 15)
    print("programs: can they read what's typed ?")
    m.type("showargs read")
    m.wait_screen("[read]", 15)
    m.type("hello there")
    m.wait_screen("Line 1 is <hello there>", 15)
    m.type("again")
    m.wait_screen("Line 2 is <again>", 15)
    m.press("ctrl-d")
    m.wait_screen("There were 2 lines", 15)
    m.type("nosuchprogram 1")
    m.wait_screen("Command not found: nosuchprogram", 15)


def ping(m):
    """Computers that are there, and one that isn't."""
    print("programs: does ping work ?")
    m.type("ping -c 2 10.0.2.2")
    m.wait_screen("2 sent, 2 answered (0% lost)", 20)
    print("\n".join(line for line in m.screen().split("\n") if "ms" in line))
    m.type("ping -c 1 -s 5000 10.0.2.2")
    m.wait_screen("1 sent, 1 answered (0% lost)", 20)
    m.type("ping -c 1 10.0.2.77")
    m.wait_screen("1 sent, 0 answered (100% lost)", 20)
    m.type("ping")
    m.wait_screen("Usage: ping", 15)


def free_pages(m):
    """How many there are, once a program that does nothing much has ended."""
    m.kernel.skip()
    m.type("showargs count")
    m.kernel.wait(r"Destroyed process 'showargs'", 15)
    return int(re.findall(r"Destroyed process 'showargs' \((\d+) pages", m.kernel.said())[-1])


def ctrl_c(m):
    """It ends all of a program, whatever that's doing, and what's typed isn't lost."""
    print("programs: does Ctrl-C stop them ?")
    gone = r"Destroyed process 'showargs'"
    m.kernel.skip()
    m.type("showargs busy")
    m.wait_screen("It's busy", 15)
    m.press("ctrl-c")
    m.wait_screen("^C", 15)
    m.kernel.wait(gone, 10)
    m.type("showargs catch")
    m.wait_screen("It's ready", 15)
    m.press("ctrl-c")
    m.wait_screen("It got signal 2", 15)
    m.press("ctrl-c")  # (it doesn't get to do anything about the second)
    m.kernel.wait(gone, 10)
    m.type("showargs read")
    m.wait_screen("[read]", 15)
    m.type("before")
    m.wait_screen("<before>", 15)
    m.press("ctrl-c")
    m.kernel.wait(gone, 10)
    m.type("showargs exit 44")
    m.wait_screen("(showargs returned 44)", 15)
    m.kernel.wait(gone, 10)  # (it was another thread that did)
    m.type("showargs nap")
    m.wait_screen("[nap]", 15)
    m.type("showargs typed early")
    m.wait_screen("It has 3: [showargs] [typed] [early]", 15)
    print("programs: what if a lot are stopped ?")
    before = free_pages(m)
    m.type("manystops")
    m.wait_screen("200 were stopped", 90)
    time.sleep(2)  # (the last few could still be ending)
    after = free_pages(m)
    print(f"programs: {before} pages were free, and then {after}")
    if after < before - 100:  # (it's half a page for each)
        raise two.Failed("that's memory gone")


def terminal(m):
    """One with its own console, while crash does something else."""
    print("programs: does new make a terminal ?")
    m.type("new showargs read")
    m.wait_screen("showargs has a new terminal", 15)
    m.wait("LOADER: started '/bfos/progs/showargs.bin'", 15)
    m.type("showargs still here")
    m.wait_screen("It has 3: [showargs] [still] [here]", 15)
    m.press("f1")
    m.press("ctrl-" + m.wait_shown(r"(\d): showargs\.bin", 15))
    m.wait_screen("It has 2: [/bfos/progs/showargs.bin] [read]", 15)
    m.type("over here")
    m.wait_screen("Line 1 is <over here>", 15)
    m.press("ctrl-d")
    m.wait_screen("(Press Enter to close this)", 15)
    m.press("ret")
    m.press("ctrl-" + m.wait_shown(r"(\d): crash", 15))
    m.wait_screen("It has 3: [showargs] [still] [here]", 15)


def fault(m):
    """One that crashes doesn't leave crash waiting for ever."""
    m.never(two.BAD)
    print("programs: what if one crashes ?")
    m.type("showargs fault")
    m.wait_screen("showargs stopped without saying why", 15)
    if "Data start = " in m.kernel.said():  # (only MM stops it writing to its code)
        print("programs: can one write to its code, or run its data ?")
        m.type("showargs change")
        m.type("showargs changed")
        m.wait_screen("It has 2: [showargs] [changed]", 15)
        if "It changed its code" in m.screen():
            raise two.Failed("a program could write to its own code")
        m.type("showargs run")
        m.type("showargs ran")
        m.wait_screen("It has 2: [showargs] [ran]", 15)
        # (32-bit x86 has nothing to stop that with)
        if ("It ran its data" in m.screen()) != (m.machine == "i386"):
            raise two.Failed("running what's in a program's data isn't as expected")
    m.type("showargs after")
    m.wait_screen("It has 2: [showargs] [after]", 15)
    print("programs: does a process's cap say that it has ended ?")
    m.type("endings")
    m.wait_screen("endings: all right", 30)
    print("programs: can they list directories and rename files ?")
    m.type("filetest")
    m.wait_screen("filetest: all right", 30)
    print("programs: can they be in a directory ?")
    m.type("cd /bfos/boot/../progs")
    m.wait_screen("/bfos/progs$", 15)
    m.type("./showargs.bin from here")
    m.wait_screen("It has 3: [./showargs.bin] [from] [here]", 15)
    m.type("cd nowhere")
    m.wait_screen("Can't go to nowhere", 15)
    m.type("cd")
    print("programs: do posix_spawn, pipes and signals work ?")
    m.type("spawning")
    m.wait_screen("spawning: all right", 60)
    print("programs: can one use the hardware ?")
    m.type("rights")
    m.wait_screen("rights: all right", 30)


def move(m):
    """A program can be taken apart and put together again, whatever it's doing (which it does 1000
    times), unless it has something that has to stay here."""
    print("programs: can one be moved ?")
    m.type("movetest")
    m.wait_shown(r"movetest: (all right|this kernel can't move programs)", 300)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image, or harddisk.py's")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    ap.add_argument("--harddisk", metavar="TARGET", help="start from a hard disk with what's on this target's CD")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="programs."))
    if args.harddisk:
        os.makedirs(work, exist_ok=True)
        args.image = os.path.join(work, "harddisk.img")
        load("harddisk").make_from(args.harddisk, args.image)
    m = two.Machine(args, work, "programs", "52:54:00:12:34:56", "user", ("-smp", str(args.processors)),
                    "net" if args.processors == 1 and two.is_cd(args.image) else "all")
    # (more at once finds more that's wrong. And "net" has no driver for a hard disk's files)
    try:
        m.ready(60)
        if f"{args.processors} of {args.processors} processors are ready" not in m.kernel.said() and args.processors > 1:
            raise two.Failed("it didn't find all of its processors")
        m.crash()
        for part in (programs, ping, ctrl_c, terminal, fault, move):
            part(m)
    except two.Failed as e:
        print(f"programs: FAIL: {e}")
        print(m.said()[-2500:])
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("programs: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
