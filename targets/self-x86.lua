-- BFOS for x86, built on BFOS itself (see scripts/self.py). What GRUB would start is all in
-- image/rootfs: there's no GRUB to make a CD with
feature('debug', 'yes')
feature('serial', 'yes')
feature('debug-screen', 'no')
feature('bochs-e9', 'yes')
feature('mm:arch', 'x86')
feature('initldr:arch', 'x86')
feature('os', 'bfos')

-- Its compiler is the only one there, so it's just called gcc
feature('build-tuple', 'i686-pc-bfos')
feature('cross-prefix', '')
-- There's no git either: a directory that has each repository's files, by its name
feature('sources', '/self/src')

require 'config/defaults'
require 'config/versions-mm'
require 'config/versions-initldr'

depend('image/rootfs')
