-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
buildsyspp that runs on BFOS, for /tools (see tools/image). It's the same source as the one that
builds this (which build.sh gets, and puts our patches on), with bfos.patch on top.

Boost is only headers, so they're the ones that are here for that too.
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/lua')
depend('tools/posix')

local bd = builddir(true)

bd:fetch {
    method = 'copyfile',
    uri = './tools/buildsyspp/src',
    to = 'src',
}
bd:patch('.', 1, { './package/tools/buildsyspp/bfos.patch' })
for _, file in ipairs({ 'Makefile', 'sha256.cpp' }) do
    bd:fetch {
        method = 'copyfile',
        uri = file,
    }
end
for _, dir in ipairs({ 'compat', 'example' }) do
    bd:fetch {
        method = 'copyfile',
        uri = dir,
        to = dir,
    }
end
bd:fetch {
    method = 'copyfile',
    uri = './helpers/buildsys.lua',
}
bd:mkdir('', 'boost')
bd:ln('', { '-sfn' }, '/usr/include/boost', 'boost/boost')
bd:make('.', {
    'install',
    '-j' .. feature('job-limit'),
    '-l' .. feature('load-limit'),
    'TOOL=' .. bd.staging .. '/usr/bin/i686-pc-bfos-',
    'DESTDIR=' .. bd.new_install,
})
-- (for it to try)
local share = bd.new_install .. '/tools/share/buildsyspp'
bd:mkdir('', { bd.new_install .. '/tools/share', 'example/dl', 'example/helpers' })
bd:shell('example/package/count', 'tar -czf ../../dl/count.tar.gz count' ..
    ' && echo "count.tar.gz $(sha256sum < ../../dl/count.tar.gz | cut -c1-64)" > Digest')
bd:rm('example/package/count', { '-r' }, 'count')
bd:cp('', {}, 'buildsys.lua', 'example/helpers/')
bd:cp('', { '-r' }, 'example', share)
