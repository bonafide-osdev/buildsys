-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
GNU make that runs on BFOS, for /tools (see tools/image). Its shell is in tools/busybox
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local version = '4.4.1'
local src = 'make-' .. version

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://ftp.gnu.org/gnu/make/' .. src .. '.tar.gz',
})
bd:patch(src, 1, { './package/tools/make/bfos.patch' })

local env = {
    'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin',
    -- (posix_spawn says so itself when there's no such program. configure can't try it)
    'make_cv_synchronous_posix_spawn=yes',
}
bd:mkdir('', 'build')
bd:cmd('build', '../' .. src .. '/configure', {
    '--build=x86_64-pc-linux-gnu',
    '--host=i686-pc-bfos',
    '--prefix=/tools',
    '--disable-nls',
    '--disable-load', -- (programs from here can't use shared libraries yet)
    -- (it's older than what gcc expects by itself, and would say what getcwd is differently)
    'CFLAGS=-Os -std=gnu17 -DPOSIX',
}, env)
bd:make('build', { '-j4', 'MAKEINFO=true' }, env)
bd:make('build', { 'install-strip', 'MAKEINFO=true', 'DESTDIR=' .. bd.new_install }, env)
-- (for it to try)
bd:fetch {
    method = 'copyfile',
    uri = 'example',
    to = 'example',
}
bd:mkdir('', bd.new_install .. '/tools/share')
bd:cp('', { '-r' }, 'example', bd.new_install .. '/tools/share/')
