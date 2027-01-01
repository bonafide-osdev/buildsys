-- SPDX-FileCopyrightText: 2026-2027 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
mbedTLS, as libraries for programs on BFOS (tools/curl, for https). Its random numbers are
the kernel's, and there's no TLS until that has some: see bfos.c
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local src = 'mbedtls-4.1.2'
local site = 'https://github.com/Mbed-TLS/mbedtls/releases/download/'

local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = site .. src .. '/' .. src .. '.tar.bz2',
})
bd:patch(src, 1, { './package/tools/mbedtls/bfos.patch' })
bd:fetch {
    method = 'copyfile',
    uri = './package/tools/mbedtls/bfos.c',
}
bd:cp('', {}, 'bfos.c', src .. '/tf-psa-crypto/platform/')

-- (these came with it, and making them again needs more of python than there is)
local wrappers = '../tf-psa-crypto/core/psa_crypto_driver_wrappers'
bd:make(src .. '/library', {
    '-j' .. feature('job-limit'),
    '-l' .. feature('load-limit'),
    '-o', wrappers .. '.h',
    '-o', wrappers .. '_no_static.c',
    'GEN_FILES=',
    'CC=i686-pc-bfos-gcc',
    'AR=i686-pc-bfos-ar',
    'RANLIB=i686-pc-bfos-ranlib',
    'CFLAGS=-Os -D_GNU_SOURCE',
    'static',
}, { 'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin' })

local to = bd.new_staging .. '/usr/i686-pc-bfos'
bd:mkdir('', { to .. '/include', to .. '/lib' })
for _, from in ipairs({ '', '/tf-psa-crypto', '/tf-psa-crypto/drivers/builtin' }) do
    bd:cp(src .. from, { '-r' }, 'include/.', to .. '/include/')
end
bd:cp(src .. '/library', {}, { 'libmbedtls.a', 'libmbedx509.a', 'libmbedcrypto.a' }, to .. '/lib/')
