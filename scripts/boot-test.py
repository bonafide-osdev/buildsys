#!/usr/bin/env python3
"""Boot a BFOS CD image in qemu and check that it booted.

Runs qemu headless for a while, collecting the serial port, the Bochs/qemu
0xe9 debug port and the VGA text screen. The boot passes if:
  - qemu did not reset (a triple fault exits qemu, because of -no-reboot),
  - the success pattern from the config file appears in the output, and
  - no failure pattern appears.

Config file (default config/boot-test.conf) lines, '#' starts a comment:
  marker = <python regex that must appear>
  fail = <python regex that must not appear>   (may be repeated)
  seconds = <the longest to let it run>
  disk = <MiB>  (attach a blank raw disk of that size as the primary master)
  floppy = <KiB>  (put a blank floppy of that size, such as 1440, in drive A)
  qemu = <extra qemu arguments, split on spaces>  (may be repeated)
  settle = <how long to keep running once the marker shows up on the
            serial or debug port>  (default 2)

Stopping soon after the marker keeps the test about booting: some old
revisions leak kernel resources and fall over after many thousands of
IPCs, long after a successful boot.
"""

import argparse
import os
import re
import socket
import subprocess
import sys
import tempfile
import time


def read_config(path):
    conf = {"marker": None, "fail": [], "seconds": 10, "settle": 2,
            "qemu": [], "disk": 0, "floppy": 0}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if key == "fail":
                conf["fail"].append(value)
            elif key == "qemu":
                conf["qemu"] += value.split()
            elif key in ("seconds", "settle", "disk", "floppy"):
                conf[key] = int(value)
            elif key == "marker":
                conf["marker"] = value
            else:
                sys.exit(f"boot-test: unknown key {key!r} in {path}")
    if conf["marker"] is None:
        sys.exit(f"boot-test: no marker in {path}")
    return conf


def monitor(sock_path, command):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(sock_path)
    s.settimeout(2)
    try:
        s.recv(4096)
    except socket.timeout:
        pass
    s.sendall(command.encode() + b"\n")
    time.sleep(0.5)
    s.close()


def vga_text(path):
    """Turn a dump of the 80x25 VGA text buffer into lines of text."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return ""
    chars = data[0::2]
    lines = []
    for row in range(25):
        line = chars[row * 80:(row + 1) * 80]
        text = "".join(chr(c) if 32 <= c < 127 else " " for c in line)
        lines.append(text.rstrip())
    return "\n".join(lines).rstrip() + "\n"


def read_text(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("latin-1")
    except FileNotFoundError:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--config", default="config/boot-test.conf")
    ap.add_argument("--keep", help="directory to keep the logs in")
    args = ap.parse_args()

    conf = read_config(args.config)
    work = args.keep or tempfile.mkdtemp(prefix="boot-test.")
    os.makedirs(work, exist_ok=True)
    serial = os.path.join(work, "serial.log")
    debugcon = os.path.join(work, "debugcon.log")
    vga = os.path.join(work, "vga.bin")
    mon = os.path.join(work, "monitor.sock")
    # A kept directory still holds the last run's logs, which would match the
    # marker before qemu truncates them
    for path in (serial, debugcon, vga):
        if os.path.exists(path):
            os.unlink(path)

    extra = list(conf["qemu"])
    if conf["disk"]:
        disk = os.path.join(work, "disk.img")
        with open(disk, "wb") as f:
            f.truncate(conf["disk"] * 1024 * 1024)
        extra += ["-drive", f"file={disk},format=raw,if=ide,index=0,media=disk"]
    if conf["floppy"]:
        floppy = os.path.join(work, "floppy.img")
        with open(floppy, "wb") as f:
            f.truncate(conf["floppy"] * 1024)
        extra += ["-drive", f"file={floppy},format=raw,if=floppy,index=0"]

    qemu = subprocess.Popen([
        "qemu-system-i386",
        "-m", "128",
        "-cdrom", args.image,
        "-boot", "d",
        "-display", "none",
        "-serial", "file:" + serial,
        "-debugcon", "file:" + debugcon,
        "-global", "isa-debugcon.iobase=0xe9",
        "-monitor", "unix:" + mon + ",server,nowait",
        "-no-reboot",
    ] + extra)

    reset = False
    deadline = time.time() + conf["seconds"]
    seen = False
    while time.time() < deadline:
        if qemu.poll() is not None:
            reset = True
            break
        if not seen and re.search(conf["marker"],
                                  read_text(serial) + "\n" + read_text(debugcon)):
            seen = True
            deadline = min(deadline, time.time() + conf["settle"])
        time.sleep(0.2)

    if not reset:
        monitor(mon, "pmemsave 0xb8000 4000 " + vga)
        monitor(mon, "quit")
        try:
            qemu.wait(timeout=10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()

    out = {"serial": read_text(serial), "debugcon": read_text(debugcon)}
    out["vga"] = vga_text(vga)

    for name in ("serial", "debugcon", "vga"):
        print(f"----- {name} -----")
        print(out[name].rstrip())
    print("-----")

    everything = "\n".join(out.values())
    ok = True
    if reset:
        print("boot-test: FAIL: qemu exited early (reset or triple fault)")
        ok = False
    if not re.search(conf["marker"], everything):
        print(f"boot-test: FAIL: marker /{conf['marker']}/ not found")
        ok = False
    for pattern in conf["fail"]:
        if re.search(pattern, everything):
            print(f"boot-test: FAIL: failure pattern /{pattern}/ found")
            ok = False
    if ok:
        print(f"boot-test: PASS (marker /{conf['marker']}/)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
