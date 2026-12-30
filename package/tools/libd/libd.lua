-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
What the D compiler on BFOS needs to make programs: libd, where gdc looks for its own runtime
(there's no Phobos), and what that has to import
]]
require 'helpers/buildsys'

depend('libd')
depend('tools/cross-gcc')

local bd = builddir()

for _, file in ipairs({ 'dso.c', 'hello.d', 'libgphobos.spec' }) do
    bd:fetch {
        method = 'copyfile',
        uri = file,
    }
end
local dir = bd.new_install .. '/tools/lib/gcc/i686-pc-bfos/16.2.0'
bd:mkdir('', { dir .. '/include', bd.new_install .. '/tools/share' })
bd:cmd('', bd.staging .. '/usr/bin/i686-pc-bfos-gcc', {
    '-O2', '-c', 'dso.c', '-o', dir .. '/dso.o',
}, {
    'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin',
})
bd:cp('', {}, bd.staging .. '/lib/libd.a', dir .. '/libgphobos.a')
bd:cp('', {}, 'libgphobos.spec', dir .. '/')
bd:cp('', { '-r' }, bd.staging .. '/include/d', dir .. '/include/')
bd:cp('', {}, 'hello.d', bd.new_install .. '/tools/share/')
