-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
git that runs on BFOS, for /tools (see tools/image). It works with what's on the disk
here, and with git daemons and web servers: there's no SSH yet. What it's built without is
in config.mak
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/curl')
depend('tools/posix')
depend('tools/zlib')

local version = '2.98.0'
local src = 'git-' .. version

local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://www.kernel.org/pub/software/scm/git/' .. src .. '.tar.xz',
})
bd:patch(src, 1, { './package/tools/git/bfos.patch' })
bd:fetch {
    method = 'copyfile',
    uri = 'config.mak',
    to = src,
}
for _, dir in ipairs({ 'compat', 'example' }) do
    bd:fetch {
        method = 'copyfile',
        uri = dir,
        to = dir,
    }
end

-- (it asks uname what it's for)
local env = { 'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin' }
bd:make(src, {
    'git',
    'git-remote-http',
    '-j' .. feature('job-limit'),
    '-l' .. feature('load-limit'),
    'uname_S=BFOS',
    'uname_O=BFOS',
    'uname_M=i686',
    'uname_P=i686',
    'uname_R=1',
    'uname_V=1',
    'BFOS_COMPAT=$(CURDIR)/../compat',
}, env)

-- Nearly everything is in the one program. It starts these two by name, to clone and to push
local bin, share = bd.new_install .. '/tools/bin', bd.new_install .. '/tools/share'
local core = bd.new_install .. '/tools/libexec/git-core'
bd:mkdir('', { bin, core, share .. '/git-core/templates' })
local strip = bd.staging .. '/usr/bin/i686-pc-bfos-strip'
bd:cmd(src, strip, { '-o', bin .. '/git', 'git' })
bd:cmd(src, strip, { '-o', core .. '/git-remote-http', 'git-remote-http' })
bd:ln('', { '-sfn' }, 'git-remote-http', core .. '/git-remote-https')
for _, name in ipairs({ 'git-receive-pack', 'git-upload-pack' }) do
    bd:ln('', { '-sfn' }, 'git', bin .. '/' .. name)
end
-- (for it to try)
bd:cp('', { '-r' }, 'example', share .. '/git')
