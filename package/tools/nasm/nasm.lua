-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
nasm that runs on BFOS, for /tools (see tools/image). It's the version that BFOS is built with
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local version = '2.16.03'
local src = 'nasm-' .. version

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://www.nasm.us/pub/nasm/releasebuilds/' .. version .. '/' .. src .. '.tar.xz',
})
bd:patch(src, 1, { './package/tools/nasm/bfos.patch' })

local env = {
    'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin',
}
-- (it can only be built in the same directory as its source)
bd:cmd(src, './configure', {
    '--build=x86_64-pc-linux-gnu',
    '--host=i686-pc-bfos',
    '--prefix=/tools',
    'CFLAGS=-Os',
}, env)
bd:make(src, { '-j4', 'nasm', 'ndisasm' }, env)
-- (buildsyspp looks for a command in its own PATH, not in env's)
bd:cmd(src, bd.staging .. '/usr/bin/i686-pc-bfos-strip', { 'nasm', 'ndisasm' })
bd:mkdir('', bd.new_install .. '/tools/bin')
bd:cp(src, {}, 'nasm', bd.new_install .. '/tools/bin/')
bd:cp(src, {}, 'ndisasm', bd.new_install .. '/tools/bin/')
-- (for it to try)
bd:fetch {
    method = 'copyfile',
    uri = 'example',
    to = 'example',
}
bd:mkdir('', bd.new_install .. '/tools/share/nasm')
bd:cp('', {}, 'example/hello.asm', bd.new_install .. '/tools/share/nasm/')
