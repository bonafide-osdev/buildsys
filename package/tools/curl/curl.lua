-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
curl that runs on BFOS, for /tools (see tools/image), and its library for tools/git. It only has
HTTP and HTTPS, which needs a processor with its own random numbers (see tools/mbedtls)
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/mbedtls')
depend('tools/posix')
depend('tools/zlib')

local src = 'curl-8.24.0'

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://curl.se/download/' .. src .. '.tar.xz',
})
bd:fetch {
    method = 'copyfile',
    uri = 'wget',
}
bd:patch(src, 1, { './package/tools/curl/bfos.patch' })

local options = {
    '--build=x86_64-pc-linux-gnu',
    '--host=i686-pc-bfos',
    '--prefix=/tools',
    '--disable-shared',
    '--with-mbedtls',
    -- (tools/certificates)
    '--with-ca-bundle=/tools/share/certificates.pem',
    '--without-ca-path',
    '--with-zlib',
    '--disable-threaded-resolver',
    'CFLAGS=-Os',
    -- (nothing here has urgent data)
    'CPPFLAGS=-D_GNU_SOURCE -DPOLLPRI=0',
}
for _, name in ipairs({
    'dict', 'docs', 'ftp', 'gopher', 'imap', 'ipfs', 'ipv6', 'ldap', 'ldaps', 'manual', 'mqtt',
    'ntlm', 'pop3', 'rtsp', 'smb', 'smtp', 'telnet', 'tftp', 'unix-sockets', 'websockets',
}) do
    table.insert(options, '--disable-' .. name)
end
for _, name in ipairs({ 'brotli', 'libidn2', 'libpsl', 'nghttp2', 'zstd' }) do
    table.insert(options, '--without-' .. name)
end

local env = { 'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin' }
bd:mkdir('', 'build')
bd:cmd('build', '../' .. src .. '/configure', options, env)
bd:make('build', { '-j' .. feature('job-limit'), '-l' .. feature('load-limit') }, env)

local to = bd.new_staging .. '/usr/i686-pc-bfos'
bd:mkdir('', { to .. '/include', to .. '/lib', bd.new_install .. '/tools/bin' })
bd:cp(src .. '/include', { '-r' }, 'curl', to .. '/include/')
bd:cp('build/lib/.libs', {}, 'libcurl.a', to .. '/lib/')
bd:cmd('build', bd.staging .. '/usr/bin/i686-pc-bfos-strip',
    { '-o', bd.new_install .. '/tools/bin/curl', 'src/curl' })
-- (what buildsyspp downloads with)
bd:cp('', {}, 'wget', bd.new_install .. '/tools/bin/')
