-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
BusyBox that runs on BFOS, for /tools (see tools/image): sh, and the small programs that building
something else needs. Its shell (hush) is used as it is on machines that have vfork but not fork
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local version = '1.38.0'
local src = 'busybox-' .. version

local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://busybox.net/downloads/' .. src .. '.tar.bz2',
})
bd:patch(src, 1, { './package/tools/busybox/bfos.patch' })
for _, file in ipairs({ 'bfos.h', 'bfos.c', 'config', 'Makefile', 'scripts.sh' }) do
    bd:fetch {
        method = 'copyfile',
        uri = file,
    }
end
bd:fetch {
    method = 'copyfile',
    uri = 'compat',
    to = 'compat',
}
bd:make('.', { 'install', 'SRC=' .. src, 'STAGING=' .. bd.staging, 'DESTDIR=' .. bd.new_install })
