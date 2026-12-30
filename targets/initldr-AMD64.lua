-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- initldr for AMD64, with its own test kernel: there isn't a real one yet
feature('debug', 'yes')
feature('serial', 'yes')
feature('debug-screen', 'yes')
feature('debug-serial', 'no')
feature('bochs-e9', 'yes')
feature('initldr:arch', 'AMD64')
feature('os', 'initldr')

require 'config/defaults'

depend('image/disk')
