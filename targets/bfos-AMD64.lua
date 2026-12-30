-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- BFOS for AMD64. initldr is a 32-bit program there too
feature('debug', 'yes')
feature('serial', 'yes')
-- (yes: the debug output goes to the screen too, instead of the console)
feature('debug-screen', 'no')
feature('debug-serial', 'no')
feature('bochs-e9', 'yes')
feature('target-tuple', 'x86_64-elf')
feature('mm:arch', 'AMD64')
feature('initldr:arch', 'AMD64')
feature('initldr:cross-prefix', 'i686-elf-')

require 'targets/bfos'
