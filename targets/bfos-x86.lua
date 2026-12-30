-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- BFOS for x86
feature('debug', 'yes')
feature('serial', 'yes')
-- (yes: the debug output goes to the screen too, instead of the console)
feature('debug-screen', 'no')
feature('debug-serial', 'no')
feature('bochs-e9', 'yes')
feature('mm:arch', 'x86')
feature('initldr:arch', 'x86')

require 'targets/bfos'
