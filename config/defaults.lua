-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- Build defaults
feature('job-limit', '1')
feature('load-limit', '8')
feature('target-tuple', 'i686-elf')
feature('cross-prefix', feature('target-tuple') .. '-')
-- Programs use shared libraries (no: everything's in each program)
feature('shared-libs', 'yes')

require('config/versions-' .. feature('os'))
