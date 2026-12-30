-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
The compiler that makes programs for BFOS, i686-pc-bfos-gcc and g++, for programs that come from
somewhere else. (BFOS itself is made with a bare metal one.) It finds what it needs from where it is
itself, so it works in the staging directory of whatever depends on it.

tools/posix has what programs are linked with.
]]
require 'helpers/buildsys'

depend('newlib')
depend('tools/cross-binutils')

local version = '16.2.0'
local src = 'gcc-' .. version

-- (true: what was configured last time could be wrong now, so it starts with an empty directory)
local bd = builddir(true)

bd:extract(bd:fetch {
    method = 'dl',
    uri = 'https://ftp.gnu.org/gnu/gcc/' .. src .. '/' .. src .. '.tar.xz',
})
bd:patch(src, 1, { 'bfos.patch' })
-- (the specs, and so on. It isn't in the patch, as this is easier to change)
bd:fetch {
    method = 'copyfile',
    uri = 'bfos.h',
}
bd:cp('', {}, 'bfos.h', src .. '/gcc/config/i386/bfos.h')
-- (gcc builds these itself, if they're there)
for _, file in ipairs({ 'gmp-6.3.0.tar.bz2', 'mpfr-4.2.2.tar.bz2', 'mpc-1.3.1.tar.gz' }) do
    bd:extract(bd:fetch {
        method = 'dl',
        uri = 'https://gcc.gnu.org/pub/gcc/infrastructure/' .. file,
    })
    bd:ln('', { '-sfn' }, '../' .. file:match('^(.*)%.tar'), src .. '/' .. file:match('^%a+'))
end

-- It's installed beside binutils and newlib's headers, which it needs to build its own libraries
local prefix = bd.new_staging .. '/usr'
local tools = prefix .. '/i686-pc-bfos'
bd:mkdir('', { tools .. '/include', 'build' })
bd:cp('', { '-R' }, bd.staging .. '/include/.', tools .. '/include')

-- (gcc looks there for i686-pc-bfos-as and so on)
local path = { 'PATH=' .. bd.staging .. '/usr/bin:/usr/bin:/bin' }
-- A directory can't be opened as a file. newlib's headers have these though, and that's all that
-- the C++ library looks at. (It has other ways to do what they're for)
for _, name in ipairs({ 'dirfd', 'fchmodat', 'fdopendir', 'openat', 'unlinkat' }) do
    table.insert(path, 'glibcxx_cv_' .. name .. '=no')
end

bd:cmd('build', '../' .. src .. '/configure', {
    '--target=i686-pc-bfos',
    '--prefix=' .. prefix,
    '--with-newlib',
    '--with-arch=i686',
    '--enable-languages=c,c++',
    '--enable-initfini-array',
    '--disable-shared',
    '--enable-threads=posix',
    '--disable-tls',
    '--disable-multilib',
    '--disable-nls',
    '--disable-lto',
    '--disable-plugin',
    '--disable-libssp',
    '--disable-libquadmath',
    '--disable-libgomp',
    '--disable-libatomic',
    '--disable-libsanitizer',
    '--disable-libstdcxx-pch',
    '--without-isl',
    '--without-zstd',
    'CFLAGS=-O2',
    'CXXFLAGS=-O2',
}, path)
bd:make('build', {
    '-j4', -- (nothing else is left to build by then)
    '-l' .. feature('load-limit'),
    'MAKEINFO=true',
}, path)
bd:make('build', { 'install-strip', 'MAKEINFO=true' }, path)
