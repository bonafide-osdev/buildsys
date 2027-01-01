#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD with the tools disk (target bfos-tools), and run what's on that from crash.

tools.py IMAGE TOOLS [--keep DIR] [--machine i386] [--memory MB] [--processors N]

The disk isn't changed: qemu keeps what's written somewhere else. What the machine said is in
DIR/tools.
"""
import argparse
import functools
import hashlib
import http.server
import importlib.util
import os
import ssl
import subprocess
import sys
import tempfile
import time
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)


WEB, TLS, TLS_WRONG = 8000, 8443, 8444  # (the web servers' ports: http, https, and https with a certificate for another)


class Web(http.server.BaseHTTPRequestHandler):
    """git's own program for web servers has the repositories, and what's in /file/ is a file of the first one."""

    def __init__(self, env, *args):
        self.env = env
        super().__init__(*args)

    def log_message(self, *args):
        """Not on the screen."""

    def give(self, status, headers, data):
        """Answer."""
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        """Or do_POST."""
        if self.path in ("/file/one", "/file/none", "/file/ca.pem", "/file/count.tar.gz"):
            file = os.path.join(self.env["GIT_PROJECT_ROOT"], "repo", self.path[6:])
            if not os.path.exists(file):
                self.give(404, (), b"")
                return
            with open(file, "rb") as f:
                self.give(200, (), f.read())
            return
        path, _, query = self.path.partition("?")
        length = self.headers.get("Content-Length", "0")
        env = dict(self.env, PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=self.command, REMOTE_ADDR="10.0.2.15",
                   CONTENT_TYPE=self.headers.get("Content-Type", ""), CONTENT_LENGTH=length,
                   HTTP_CONTENT_ENCODING=self.headers.get("Content-Encoding", ""),
                   GIT_PROTOCOL=self.headers.get("Git-Protocol", ""))
        said = subprocess.run(["git", "http-backend"], env=env, input=self.rfile.read(int(length)), stdout=subprocess.PIPE,
                              check=True).stdout
        head, _, data = said.partition(b"\r\n\r\n")
        headers = [line.split(": ", 1) for line in head.decode().split("\r\n")]
        status = [value for name, value in headers if name == "Status"]
        self.give(int(status[0].split()[0]) if status else 200, [h for h in headers if h[0] != "Status"], data)

    do_POST = do_GET


def hello(m):
    """C and C++."""
    print("tools: do programs from the compiler work ?")
    m.type("hello 1 2")
    m.wait_screen("Hello from hello, with 2 arguments, in /", 30)
    m.wait_screen("a temporary file", 15)
    m.wait_screen("3.143 and the time's right", 15)
    m.type("hellopp")
    m.wait_screen("C++ from hellopp", 30)
    m.wait_screen("one=0 three=2 two=1 43.5", 15)
    m.type("threads")
    m.wait_screen("threads: all right", 60)


def compilers(m):
    """The same programs, compiled there."""
    print("tools: does binutils work ?")
    m.type("ld --version")
    m.wait_screen("GNU ld (GNU Binutils)", 30)
    print("tools: can it compile C ?")
    m.type("gcc -O2 -Wall -o /mem/mine /tools/share/hello.c")
    m.type("/mem/mine a b c")
    m.wait_screen("with 3 arguments, in /", 240)
    m.wait_screen("3.143 and the time's right", 15)
    print("tools: and C++ ?")
    m.type("g++ -O2 -Wall -o /mem/minepp /tools/share/hellopp.cpp")
    m.type("cd /mem")
    m.type("./minepp")
    m.wait_screen("C++ from ./minepp", 600)
    m.wait_screen("one=0 three=2 two=1 43.5", 15)
    print("tools: and D ?")
    m.type("gdc -O2 -o /mem/hellod /tools/share/hello.d")
    m.type("/mem/hellod")
    m.wait_screen("D says meow caught, 2 and 1", 300)


def scripts(m):
    """The shell, and make with it."""
    print("tools: does the shell work ?")
    m.type("/tools/share/scripts.sh one 'two words'")
    m.wait_screen("scripts: all right", 120)
    m.type("hello shell")
    m.wait_screen("system returned 12, and popen reads", 30)
    print("tools: and make ?")
    m.type("cp -r /tools/share/example /mem/example")
    m.type("cd /mem/example")
    m.type("make count")
    m.wait_screen("19 of 19 lines", 300)
    m.type("./sums")
    m.wait_screen("made by make: 321", 15)
    m.type("make sums")
    m.wait_screen("'sums' is up to date", 30)
    m.type("make broken")
    m.wait_screen("[Makefile:20: broken] Error 1", 60)
    print("tools: and nasm ?")
    m.type("nasm -f elf32 -o /mem/hello.o /tools/share/nasm/hello.asm")
    m.type("gcc -o /mem/asm /mem/hello.o")
    m.type("/mem/asm")
    m.wait_screen("assembled here: 42", 120)


def buildsyspp(m):
    """The program that builds all of this."""
    print("tools: and buildsyspp ?")
    m.type("cp -r /tools/share/buildsyspp /mem/packages")
    m.type("cd /mem/packages")
    m.type("./try.sh")
    m.wait_screen("buildsyspp: all right", 600)


def certificates(work, ca):
    """Make one for who's to be trusted (in the file ca), and two that they've signed: one for the address that BFOS knows us
    by, and one for someone else's name."""
    def make(name, *args):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "30",
                        "-subj", "/CN=" + name, "-keyout", os.path.join(work, name + ".key"), *args], check=True,
                       stderr=subprocess.DEVNULL)

    make("ca", "-out", ca)
    for name, what in (("good", "IP:10.0.2.2"), ("wrong", "DNS:example.com")):
        make(name, "-out", os.path.join(work, name + ".pem"), "-addext", "subjectAltName=" + what, "-CA", ca,
             "-CAkey", os.path.join(work, "ca.key"))


def without_random(machine, digest):
    """A processor without its own random numbers: TLS works once enough has happened."""
    print("tools: and without the processor's random numbers ?")
    m = machine("old", "qemu32")
    try:
        m.ready(60)
        m.crash()
        m.type("lock never")  # (it can be a long time between keys)
        m.wait_screen("crash", 20)
        m.type(f"curl -f http://10.0.2.2:{WEB}/file/none")
        m.wait_screen("(curl returned 22)", 30)
        end = time.time() + 120
        while digest not in m.screen():  # (typing these helps)
            if time.time() > end:
                raise two.Failed("there still aren't enough random numbers:\n" + m.screen())
            m.type(f"curl -k -o /mem/one https://10.0.2.2:{TLS}/file/one")
            m.type("sha256sum /mem/one")
            time.sleep(5)
    finally:
        m.qemu.kill()
        m.qemu.wait()


def downloads(m, archive):
    """buildsyspp's example again, but it has to get the archive from here."""
    print("tools: can buildsyspp download something ?")
    subprocess.run(["tar", "-czf", archive, "-C", os.path.join(HERE, "../package/tools/buildsyspp/example/package/count"), "count"],
                   check=True)
    with open(archive, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    m.type("cp -r /tools/share/buildsyspp /mem/fetch")
    m.type("cd /mem/fetch")
    m.type("rm dl/count.tar.gz")
    m.type(f"sed -i 's,nowhere,http://10.0.2.2:{WEB}/file,' package/count/count.lua")
    m.type(f"sed -i 's, .*, {digest},' package/count/Digest")
    m.type("buildsys targets/example --quietly")
    m.type("output/example/words/new/install/bin/words")
    m.wait_screen("\nhello, there are 4 words", 200)
    m.type("sha256sum dl/count.tar.gz")
    m.wait_screen(digest + "  dl/", 10)
    m.type("cd /")


def git(m, machine):
    """What buildsyspp gets source with. machine starts another one."""
    print("tools: and git ?")
    m.type("cd /")
    m.type("/tools/share/git/try.sh /mem/git")
    m.wait_screen("git: all right", 300)
    print("tools: can it get something from here ?")
    work = tempfile.mkdtemp(prefix="git.", dir=m.work)  # (--keep's directory can have the last time's)
    repo = os.path.join(work, "repo")
    env = dict(os.environ, HOME=work, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@example.com",
               GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@example.com")

    def here(*args):
        return subprocess.run(["git", "-C", repo, *args], check=True, env=env, stdout=subprocess.PIPE, text=True).stdout

    os.makedirs(repo)
    here("init", "-q", "-b", "main")
    for name in ("one", "two"):
        with open(os.path.join(repo, name), "wb") as f:
            f.write(os.urandom(500000))
        here("add", name)
        here("commit", "-q", "-m", name)
    here("config", "http.receivepack", "true")
    certificates(work, os.path.join(repo, "ca.pem"))
    server = subprocess.Popen(["git", "daemon", "--export-all", "--listen=127.0.0.1", "--base-path=" + work, repo], env=env)
    webs = []
    for port, certificate in ((WEB, None), (TLS, "good"), (TLS_WRONG, "wrong")):
        web = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Web, dict(env, GIT_PROJECT_ROOT=work,
                                                                                              GIT_HTTP_EXPORT_ALL="1")))
        if certificate:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(*(os.path.join(work, certificate + end) for end in (".pem", ".key")))
            web.socket = context.wrap_socket(web.socket, server_side=True)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        webs.append(web)
    try:
        m.type(f"curl -s -o /mem/ca http://10.0.2.2:{WEB}/file/ca.pem")
        for name, url in (("got", "git://10.0.2.2"), ("web", f"http://10.0.2.2:{WEB}"), ("tls", f"https://10.0.2.2:{TLS}")):
            m.type(f"git -c http.sslcainfo=/mem/ca clone -q {url}/repo /mem/{name}")
            m.type(f"git -C /mem/{name} log --oneline")
            m.wait_screen(" one\n", 60)
            m.type(f"git -C /mem/{name} fsck --no-progress")
            m.type(f"git -C /mem/{name} rev-parse HEAD")
            m.wait_screen(f"/mem/{name} rev-parse HEAD\n" + here("rev-parse", "HEAD"), 60)
            m.type(f"git -C /mem/{name} status --short --branch")
            m.wait_screen("## main...origin/main\n$", 15)
        print("tools: and send something back ?")
        m.type("git -C /mem/web push -q origin HEAD:refs/heads/back")
        m.type("echo it is sent")
        m.wait_screen("\nit is sent", 30)
        if here("rev-parse", "back") != here("rev-parse", "HEAD"):
            raise two.Failed("what it pushed isn't here")
        print("tools: does curl work ?")
        with open(os.path.join(repo, "one"), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        m.type(f"curl -s -o /mem/one http://10.0.2.2:{WEB}/file/one")
        m.type("sha256sum /mem/one")
        m.wait_screen(digest, 30)
        m.type(f"curl -f http://10.0.2.2:{WEB}/file/none")
        m.wait_screen("(curl returned 22)", 15)
        downloads(m, os.path.join(repo, "count.tar.gz"))
        print("tools: does it know who to trust ?")
        m.type("cd /mem")
        m.type(f"curl -s --cacert /mem/ca -o /mem/two https://10.0.2.2:{TLS}/file/one")
        m.type("cmp one two")
        m.type("echo it is the same")
        m.wait_screen("/mem$cmp one two\n/mem$echo it is the same\nit is the same", 30)
        # (with the list that it comes with, which doesn't have ours, and then a server with someone else's name)
        for options, port in (("-S", TLS), ("-S --cacert /mem/ca", TLS_WRONG)):
            m.type("cd /")
            m.type(f"curl -s {options} https://10.0.2.2:{port}/file/one")
            m.wait_screen(f"{port}/file/one\ncurl: (60)", 30)
            m.wait_screen("(curl returned 60)", 5)
        m.type(f"git clone -q https://10.0.2.2:{TLS}/repo /mem/no")
        m.wait_screen("(git returned 128)", 30)
        without_random(machine, digest)
    finally:
        for web in webs:
            web.shutdown()
            web.server_close()
        server.terminate()
        server.wait()


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("tools", help="the tools disk")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=512, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="tools."))
    disk = f"file={os.path.abspath(args.tools)},format=raw,if=virtio,snapshot=on"

    def machine(name, processor):
        return two.Machine(args, work, name, "52:54:00:12:34:56", "user",
                           ("-cpu", processor, "-smp", str(args.processors), "-drive", disk), "all")

    m = machine("tools", "max")  # (with random numbers, for TLS)
    try:
        m.ready(60)
        m.crash()
        m.type("lock never")  # (it can be a long time between keys)
        for part in (hello, compilers, scripts, buildsyspp):
            part(m)
        git(m, machine)
    except two.Failed as e:
        print(f"tools: FAIL: {e}")
        print(m.screen())
        print(m.said()[-2500:])
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("tools: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
