-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
The compiler that runs on BFOS, for /tools (see tools/image). It's built by tools/cross-gcc, from
the same source, and has the libraries that made. It compiles D as well, which is partly written in
D itself: libd is what that part runs on.
]]
require 'helpers/buildsys'

depend('libd')
depend('tools/cross-gcc')
depend('tools/posix')

local version = '16.2.0'
local src = 'gcc-' .. version

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://ftp.gnu.org/gnu/gcc/' .. src .. '/' .. src .. '.tar.xz',
})
bd:patch(src, 1, { './package/tools/cross-gcc/bfos.patch' })
bd:patch(src, 1, { './package/tools/gcc/d.patch' })
-- (the specs, and so on. It isn't in the patch, as this is easier to change)
bd:fetch {
    method = 'copyfile',
    uri = './package/tools/cross-gcc/bfos.h',
}
bd:cp('', {}, 'bfos.h', src .. '/gcc/config/i386/bfos.h')
for _, file in ipairs({ 'gmp-6.3.0.tar.bz2', 'mpfr-4.2.2.tar.bz2', 'mpc-1.3.1.tar.gz' }) do
    bd:extract(bd:fetch {
        method = 'dl',
        uri = 'https://gcc.gnu.org/pub/gcc/infrastructure/' .. file,
    })
    bd:ln('', { '-sfn' }, '../' .. file:match('^(.*)%.tar'), src .. '/' .. file:match('^%a+'))
end
-- (they don't know about BFOS, but gcc does now)
for _, file in ipairs({ 'gmp/configfsf.sub', 'mpfr/config.sub', 'mpc/build-aux/config.sub' }) do
    bd:cp('', {}, src .. '/config.sub', src .. '/' .. file)
end

-- What it compiles and links programs with
local cross = bd.staging .. '/usr'
local tools = bd.new_install .. '/tools'
bd:mkdir('', { tools .. '/i686-pc-bfos/lib', tools .. '/lib/gcc/i686-pc-bfos', 'build' })
bd:cp('', { '-R' }, cross .. '/i686-pc-bfos/include', tools .. '/i686-pc-bfos/')
-- (its link scripts are in tools/binutils too)
bd:shell('', 'cp ' .. cross .. '/i686-pc-bfos/lib/*.[ao] ' .. tools .. '/i686-pc-bfos/lib/')
bd:cp('', { '-R' }, cross .. '/lib/gcc/i686-pc-bfos/' .. version, tools .. '/lib/gcc/i686-pc-bfos/')

local path = { 'PATH=' .. cross .. '/bin:/usr/bin:/bin', 'STAGING=' .. bd.staging }
-- (what tells the D runtime about the compiler itself)
for _, file in ipairs({ 'gdc', './package/tools/libd/dso.c' }) do
    bd:fetch {
        method = 'copyfile',
        uri = file,
    }
end
bd:mkdir('', bd.staging .. '/d')
bd:cp('', {}, 'gdc', bd.staging .. '/d/')
bd:cmd('', cross .. '/bin/i686-pc-bfos-gcc', {
    '-O2', '-c', 'dso.c', '-o', bd.staging .. '/d/dso.o',
}, path)
bd:cmd('build', '../' .. src .. '/configure', {
    '--build=x86_64-pc-linux-gnu',
    '--host=i686-pc-bfos',
    '--target=i686-pc-bfos',
    '--prefix=/tools',
    '--with-build-sysroot=' .. bd.new_install,
    '--with-native-system-header-dir=/tools/i686-pc-bfos/include',
    '--with-gxx-include-dir=/tools/i686-pc-bfos/include/c++/' .. version,
    '--with-newlib',
    '--with-arch=i686',
    '--enable-languages=c,c++,d',
    '--disable-libphobos',
    '--enable-initfini-array',
    '--disable-shared',
    '--enable-threads=posix',
    '--disable-tls',
    '--disable-multilib',
    '--disable-nls',
    '--disable-lto',
    '--disable-plugin',
    '--disable-bootstrap',
    '--disable-libcc1',
    '--disable-gcov',
    -- (it needs fork, and tools/cross-gcc has done it. STMP_FIXINC is that too)
    '--disable-fixincludes',
    '--without-isl',
    '--without-zstd',
    'GDC=' .. bd.staging .. '/d/gdc',
    'GDCFLAGS=-Os',
    'CFLAGS=-Os',
    'CXXFLAGS=-Os',
}, path)
bd:make('build', { '-j4', 'MAKEINFO=true', 'STMP_FIXINC=', 'all-gcc' }, path)
bd:make('build', {
    'install-strip-gcc', 'MAKEINFO=true', 'STMP_FIXINC=', 'DESTDIR=' .. bd.new_install,
}, path)
