#!/usr/bin/env python3
"""Boot a CD, and start programs from crash: with arguments, here and in a new terminal. Then ping.

programs.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

The program is mostly package/libtest's showargs. What the machine said is in DIR/programs.
"""
import argparse
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)


def programs(m):
    """Arguments, what's typed, and how they end."""
    print("programs: do they get their arguments ?")
    m.type('showargs one "two and three" four')
    m.wait_screen("It has 4: [showargs] [one] [two and three] [four]", 15)
    m.type("showargs")
    m.wait_screen("It has 1: [showargs]", 15)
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
    m.type("showargs after")
    m.wait_screen("It has 2: [showargs] [after]", 15)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="programs."))
    m = two.Machine(args, work, "programs", "52:54:00:12:34:56", "user")
    try:
        m.wait("KeyBoard: the console's id for us is 1", 60)
        m.crash()
        for part in (programs, ping, terminal, fault):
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
