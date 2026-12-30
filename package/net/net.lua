-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/bfos'

depend('lib')
depend('libauth')
depend('libdevmgr')
-- (for its tools, such as ping)
depend('libthing')
depend('libudp')

bfos.component()
