-- MM as a kernel for AMD64, which initldr starts. initldr is a 32-bit program there too
feature('debug', 'yes')
feature('serial', 'yes')
-- (yes: the debug output goes to the screen too, instead of the console)
feature('debug-screen', 'no')
feature('bochs-e9', 'yes')
feature('target-tuple', 'x86_64-elf')
feature('mm:arch', 'AMD64')
feature('initldr:arch', 'AMD64')
feature('initldr:cross-prefix', 'i686-elf-')

require 'targets/mm'

depend('image/disk')
require 'config/versions-initldr'
require 'config/versions-bfos' -- (loader, and what it's built with)
