--[[
git that runs on BFOS, for /tools (see tools/image). It works with what's on the disk here:
and what a git daemon has: there's no HTTP or SSH yet. What it's built without is in config.mak
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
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
bd:mkdir('', { bin, share .. '/git-core/templates' })
bd:cmd(src, bd.staging .. '/usr/bin/i686-pc-bfos-strip', { '-o', bin .. '/git', 'git' })
for _, name in ipairs({ 'git-receive-pack', 'git-upload-pack' }) do
    bd:ln('', { '-sfn' }, 'git', bin .. '/' .. name)
end
-- (for it to try)
bd:cp('', { '-r' }, 'example', share .. '/git')
