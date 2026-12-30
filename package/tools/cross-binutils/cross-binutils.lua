-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
binutils for the compiler that makes programs for BFOS (see tools/cross-gcc)
]]
require 'helpers/buildsys'

local version = '2.47'

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

local tarball = bd:fetch {
    method = 'dl',
    uri = 'https://ftp.gnu.org/gnu/binutils/binutils-' .. version .. '.tar.xz',
}
bd:extract(tarball)
bd:patch('binutils-' .. version, 1, { 'bfos.patch' })

bd:mkdir('', 'build')
bd:cmd('build', '../binutils-' .. version .. '/configure', {
    '--target=i686-pc-bfos',
    '--prefix=/usr',
    '--disable-nls',
    '--disable-werror',
    '--disable-gdb',
    '--disable-gprofng',
    '--without-zstd',
    'CFLAGS=-O2',
    'CXXFLAGS=-O2',
})
bd:make('build', {
    '-j' .. feature('job-limit'),
    '-l' .. feature('load-limit'),
    'MAKEINFO=true',
})
bd:make('build', { 'install-strip', 'MAKEINFO=true', 'DESTDIR=' .. bd.new_staging })
