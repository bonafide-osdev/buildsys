-- SPDX-FileCopyrightText: 2026-2027 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
mbedTLS, as libraries for the system's own programs (remote). tools/mbedtls is the same for what's
built with BFOS's own compiler, and has the patch and bfos.c
]]
require 'helpers/buildsys'

depend('lib')
depend('newlib')

local src = 'mbedtls-4.1.2'
local site = 'https://github.com/Mbed-TLS/mbedtls/releases/download/'

local bd = builddir()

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
local tool = feature('cross-prefix')
bd:make(src .. '/library', {
    '-j' .. feature('job-limit'),
    '-l' .. feature('load-limit'),
    '-o', wrappers .. '.h',
    '-o', wrappers .. '_no_static.c',
    'GEN_FILES=',
    'CC=' .. tool .. 'gcc',
    'AR=' .. tool .. 'ar',
    'RANLIB=' .. tool .. 'ranlib',
    'CFLAGS=-Os -D_GNU_SOURCE -D__bfos__ -isystem ' .. bd.staging .. '/include' ..
        ' -fno-pic -fno-stack-protector -ffunction-sections -fdata-sections' ..
        ' -fomit-frame-pointer -fno-asynchronous-unwind-tables',
    'static',
})

bd:mkdir('', { bd.new_staging .. '/include', bd.new_staging .. '/lib' })
for _, from in ipairs({ '', '/tf-psa-crypto', '/tf-psa-crypto/drivers/builtin' }) do
    bd:cp(src .. from, { '-r' }, 'include/.', bd.new_staging .. '/include/')
end
bd:cp(src .. '/library', {}, { 'libmbedtls.a', 'libmbedx509.a', 'libmbedcrypto.a' },
    bd.new_staging .. '/lib/')
