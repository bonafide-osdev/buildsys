-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

-- BFOS, with its usual kernel: MM (mighty micro), which initldr starts. The targets for
-- each architecture say what to build
feature('os', 'bfos')

require 'config/defaults'
require 'config/versions-mm'
require 'config/versions-initldr'

depend('image/disk')
