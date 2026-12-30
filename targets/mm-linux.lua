-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- MM as an ordinary Linux program (32-bit), made by the build container's own
-- compiler
feature('debug', 'yes')
feature('cross-prefix', '')
feature('mm:arch', 'linux')
feature('os', 'mm')

require 'config/defaults'

depend('mm')
