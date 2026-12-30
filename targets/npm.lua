-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- BFOS with its other kernel, NPM (network process migration, svn r1074)
feature('os', 'npm')

require 'config/defaults'
require 'config/versions-bfos' -- (loader, and the other programs)

depend('image/disk')
