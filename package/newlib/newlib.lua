-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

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

-- lib makes libc.so with this, so it's position independent if there are shared libraries. Linking
-- with that needs newlib's assembly to say what's a function (SOTYPE_FUNCTION)
bd:mkdir('', 'build')
local options = {
    '--host=' .. host,
    '--prefix=/usr',
    '--disable-multilib',
    '--enable-newlib-retargetable-locking',
    'CC=' .. tool .. 'gcc',
    'AS=' .. tool .. 'as',
    'AR=' .. tool .. 'ar',
    'RANLIB=' .. tool .. 'ranlib',
    'CFLAGS=-O2 -g -ffreestanding -fno-stack-protector' ..
        ((feature('shared-libs') == 'yes') and ' -fPIC' or ' -fno-pic') ..
        ' -D_I386MACH_NEED_SOTYPE_FUNCTION' ..
        ' -fomit-frame-pointer -fno-asynchronous-unwind-tables',
}
local jobs = { '-j' .. feature('job-limit'), '-l' .. feature('load-limit') }
local install = { 'install', 'tooldir=' .. bd.new_staging }
-- (its config.guess doesn't know BFOS. And make there has no job server, so each make that this one
-- starts has to be told)
if feature('build-tuple') ~= nil then
    table.insert(options, '--build=' .. feature('build-tuple'))
    -- (what needs what is only for building it again, and takes a shell for each of 1000 files)
    table.insert(options, '--disable-dependency-tracking')
    local make = 'MAKE=make ' .. table.concat(jobs, ' ')
    table.insert(jobs, make)
    table.insert(install, make)
end
bd:cmd('build', '../newlib-' .. version .. '/newlib/configure', options)
bd:make('build', jobs)
bd:make('build', install)
