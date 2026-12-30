-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
zlib, as a library for programs on BFOS (tools/git)
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local src = 'zlib-1.4'

local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://zlib.net/' .. src .. '.tar.xz',
})
local env = {
    'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin',
    'CHOST=i686-pc-bfos',
    'CFLAGS=-O2 -Wall -Wextra',
}
local to = bd.new_staging .. '/usr/i686-pc-bfos'
bd:cmd(src, './configure', { '--static' }, env)
bd:make(src, { 'libz.a' }, env)
bd:mkdir('', { to .. '/include', to .. '/lib' })
bd:cp(src, {}, { 'zlib.h', 'zconf.h' }, to .. '/include/')
bd:cp(src, {}, 'libz.a', to .. '/lib/')
