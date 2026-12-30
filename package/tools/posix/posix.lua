-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
What programs from somewhere else are linked with: crt0.o starts them, connected to the file
systems, and libbfos.a has what newlib needs from BFOS (lib, and the libraries that posix_spawn,
files and sockets are in). It goes beside the compiler, which looks for both by itself.
]]
require 'helpers/buildsys'

depend('lib')
depend('libauth')
depend('libthing')
depend('libudp')
depend('libvfs')
depend('newlib')
depend('tools/cross-gcc')

local bd = builddir()

bd:fetch {
    method = 'copyfile',
    uri = 'Makefile',
}
bd:make('.', { 'install', 'STAGING=' .. bd.staging, 'DESTDIR=' .. bd.new_staging })
