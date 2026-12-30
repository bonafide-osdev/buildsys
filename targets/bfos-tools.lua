-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- The compiler for BFOS on x86, and what's made with it: programs from somewhere else. It takes a
-- while, so it isn't part of the other targets
feature('os', 'bfos')
feature('debug', 'yes')
feature('bochs-e9', 'yes')
feature('mm:arch', 'x86')
feature('initldr:arch', 'x86')

require 'config/defaults'
require 'config/versions-mm'
require 'config/versions-initldr'

depend('tools/cross-gcc')
depend('tools/posix')
depend('tools/hello')
depend('tools/image')
