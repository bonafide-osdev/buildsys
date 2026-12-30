-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
Lua, as a library for programs on BFOS (tools/buildsyspp). It's the version that buildsyspp uses
here too.
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local src = 'lua-5.2.4'

local bd = builddir()

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://www.lua.org/ftp/' .. src .. '.tar.gz',
})
local tool = bd.staging .. '/usr/bin/i686-pc-bfos-'
local to = bd.new_staging .. '/usr/i686-pc-bfos'
bd:make(src .. '/src', {
    'liblua.a',
    'CC=' .. tool .. 'gcc -std=gnu99',
    'AR=' .. tool .. 'ar rcu',
    'RANLIB=' .. tool .. 'ranlib',
    'CFLAGS=-Os -Wall -Wextra',
})
bd:mkdir('', { to .. '/include', to .. '/lib' })
bd:cp(src .. '/src', {}, { 'lua.h', 'luaconf.h', 'lualib.h', 'lauxlib.h' }, to .. '/include/')
bd:cp(src .. '/src', {}, 'liblua.a', to .. '/lib/')
