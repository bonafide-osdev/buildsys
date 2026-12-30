-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
Do programs made by the compiler for BFOS work ? In C, and in C++ (with exceptions, streams, threads
and file systems)
]]
require 'helpers/buildsys'

depend('tools/cross-gcc')
depend('tools/posix')

local bd = builddir()

for _, file in ipairs({ 'hello.c', 'hellopp.cpp', 'threads.cpp' }) do
    bd:fetch {
        method = 'copyfile',
        uri = file,
    }
end
local tool = bd.staging .. '/usr/bin/i686-pc-bfos-'
local dir = bd.new_install .. '/tools/bin'
bd:mkdir('', dir)
bd:cmd('', tool .. 'gcc', {
    '-O2', '-Wall', '-Wextra', '-s', '-o', dir .. '/hello', 'hello.c',
})
bd:cmd('', tool .. 'g++', {
    '-O2', '-Wall', '-Wextra', '-s', '-o', dir .. '/hellopp', 'hellopp.cpp',
})
bd:cmd('', tool .. 'g++', {
    '-O2', '-Wall', '-Wextra', '-s', '-o', dir .. '/threads', 'threads.cpp',
})
-- (for the compiler on BFOS to try)
bd:mkdir('', bd.new_install .. '/tools/share')
bd:cp('', {}, { 'hello.c', 'hellopp.cpp' }, bd.new_install .. '/tools/share/')
