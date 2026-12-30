-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/bfos'

-- (which machine it's for: see its Makefile)
bfos.component({ 'ARCH=' .. feature('arch') })
