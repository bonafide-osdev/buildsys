-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'
require 'helpers/programs'

-- MM (mighty micro, svn r1038). GRUB starts initldr, which starts it (since svn
-- r1119): it's the first module. MM starts loader (since svn r1135), which starts
-- the other programs now that it has system calls (svn r1156): the same ones as on
-- NPM's kernel (see os/npm).
depend('initldr')
depend('mm')

programs.install('mm', { 'kernel.bin' })
