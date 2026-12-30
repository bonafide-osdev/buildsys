-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- BFOS for x86, with NPM as its kernel. (It has the same system calls as MM, but only uses
-- one processor)
feature('debug', 'yes')
feature('serial', 'yes')
-- (yes: the debug output goes to the screen too, instead of the console)
feature('debug-screen', 'no')
feature('debug-serial', 'no')
feature('bochs-e9', 'yes')

require 'targets/npm'
