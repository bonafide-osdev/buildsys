# Trouble with buildsyspp

What has gone wrong with it here, and what was done. `patches/buildsyspp/` has our fixes, which `build.sh`
puts on top of the commit in `config/buildsyspp.version`. When upstream has them, take them out and move
to a commit that does.

Add new ones here: what was done, what happened (the message), how to get past it, and whether it repeats.

## Fixed by our patches
1. **It crashes as it exits.** "terminate called after throwing an instance of 'std::system_error'", "what():
   Invalid argument", exit status 134 and a `core.N`. `main` returned while threads that were building
   packages still used its locks. It could happen when a package failed (16 of 80 tries in a test made for
   it), and after a build that had worked too (11 of 1000). `--keep-going` helps with only the first.
   With the patch: 0 of 80, and 0 of 1000.
2. **Empty or partial object files.** When a package failed, or it was interrupted, what the others were running
   was killed with the container, part way through a file. The next build uses it, as it's newer
   than its source, and fails to link (or worse). Now they're told to stop, so that make deletes it, and
   it waits for them. SIGTERM is handled as well.
   - To find old ones: `find output/TARGET -name "*.o" -size 0`. Remove the .o, its .a and that package's
     `.build.info`, and build again.
3. **Packages that seem slow to finish.** A command could inherit the pipe for another package's output, and
   that package then wasn't finished until both had ended. (3 of 10 builds in a test made for it.)
4. **"Building failed", and nothing else,** with `--quietly`. It now says which `build.log` to look in.
5. **No `build.log` at all,** for any package, the first time that a target was built. It was opened before its
   directory was made.
6. **`builddir(true)` always built the package,** and all that depend on it. It emptied the work directory before
   looking at whether anything had changed, and that's where it looks. Now it's only when it has to be built. It's
   for packages that can't be built on top of the last build: ones with a patch that adds a file ("The next patch
   would create the file ..., which already exists!"), or a configure script that remembers what it found.

## Not fixed
7. **Files that a commit deleted stay in `output/TARGET/PACKAGE/work`,** so something that's gone can still be
   built or included. Build that package with `--clean`.
8. (This wasn't buildsyspp: it builds what uses a feature again when that changes. Our makefiles kept the old
   objects in `work`, as make only looks at files' times. `Makefile.common` compares the options too now.)
9. **Its unit tests don't compile with glibc 2.34 or later,** because of Catch2 2.11.3. Give cmake
   `-DCMAKE_CXX_FLAGS=-DCATCH_CONFIG_NO_POSIX_SIGNALS`, or use Catch2 2.13.5 or later.
10. **Two packages can't put the same file in a staging directory,** even if it's the same: "tar: Cannot open: File
   exists" is in the log of the package that has the file, and the one that failed says nothing.
11. **A command is looked for in buildsyspp's own PATH,** not in the one that the package gives it. ("failed to exec")
   What it runs does get the package's. Use the whole path of the command.
12. **`copyto` doesn't use the name that it's given** (for a file from `dl` that isn't an archive). The copy has the
   file's own name.

## Our own
- Two builds can't use the same `output` at the same time.
