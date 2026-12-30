-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
binutils that runs on BFOS, for /tools (see tools/image)
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local version = '2.47'
local src = 'binutils-' .. version

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://ftp.gnu.org/gnu/binutils/' .. src .. '.tar.xz',
})
bd:patch(src, 1, { './package/tools/cross-binutils/bfos.patch' })

local env = {
    'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin',
    'ac_cv_func_getrusage=no', -- (BFOS doesn't count what programs use)
}
bd:mkdir('', 'build')
bd:cmd('build', '../' .. src .. '/configure', {
    '--build=x86_64-pc-linux-gnu',
    '--host=i686-pc-bfos',
    '--target=i686-pc-bfos',
    '--prefix=/tools',
    '--disable-nls',
    '--disable-werror',
    '--disable-gdb',
    '--disable-gprofng',
    '--disable-plugins',
    '--without-zstd',
    'CFLAGS=-Os',
    'CXXFLAGS=-Os',
}, env)
bd:make('build', { '-j4', 'MAKEINFO=true' }, env)
bd:make('build', { 'install-strip', 'MAKEINFO=true', 'DESTDIR=' .. bd.new_install }, env)
