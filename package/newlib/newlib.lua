--[[
newlib, the C library, from its own release. bfos.patch says what's changed for
BFOS. The system calls that it needs, and malloc, are in lib.
]]
require 'helpers/buildsys'

local version = '4.6.0.20260123'

local bd = builddir()

local tarball = bd:fetch {
    method = 'dl',
    uri = 'https://sourceware.org/pub/newlib/newlib-' .. version .. '.tar.gz',
}
bd:extract(tarball)
bd:patch('newlib-' .. version, 1, { 'bfos.patch' })

-- (the compiler is still a bare metal one: only newlib is told about BFOS)
local host = feature('target-tuple'):gsub('%-elf$', '-bfos')
local tool = feature('cross-prefix')

bd:mkdir('', 'build')
bd:cmd('build', '../newlib-' .. version .. '/newlib/configure', {
    '--host=' .. host,
    '--prefix=/usr',
    '--disable-multilib',
    '--enable-newlib-retargetable-locking',
    'CC=' .. tool .. 'gcc',
    'AS=' .. tool .. 'as',
    'AR=' .. tool .. 'ar',
    'RANLIB=' .. tool .. 'ranlib',
    'CFLAGS=-O2 -g -ffreestanding -fno-pic -fno-stack-protector' ..
        ' -fomit-frame-pointer -fno-asynchronous-unwind-tables',
})
bd:make('build', {
    '-j' .. feature('job-limit'),
    '-l' .. feature('load-limit'),
})
bd:make('build', { 'install', 'tooldir=' .. bd.new_staging })
