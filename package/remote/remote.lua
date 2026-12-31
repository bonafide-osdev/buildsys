-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/bfos'

depend('lib')
depend('libauth')
depend('libge')
depend('libudp')
depend('libvfs')
depend('mbedtls')

bfos.component()
