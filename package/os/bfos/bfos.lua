require 'helpers/buildsys'

--[[
The programs started at boot, in the order GRUB loads them as modules
(the SUBDIRS order of the original user/Makefile). Each is installed as
/boot/<name>.bin by its package.
]]
local modules = {
    { package = 'auth',    bins = { 'auth' } },
    { package = 'console', bins = { 'console' } },
    { package = 'devmgr',  bins = { 'devmgr' } },
    { package = 'vfs',     bins = { 'vfs' } },
    { package = 'net',     bins = { 'net' } },
    { package = 'elfload', bins = { 'elfload' } },
    { package = 'mouse',   bins = { 'mouse' } },
    { package = 'lconsole',bins = { 'lconsole' } },
    { package = 'dma',     bins = { 'dma' } },
    { package = 'floppy',  bins = { 'floppy' } },
    { package = 'ide',     bins = { 'ide' } },
    { package = 'ne2k',    bins = { 'ne2k' } },
    { package = 'pci',     bins = { 'pci' } },
    { package = 'serial',  bins = { 'serial' } },
    { package = 'ramdisk', bins = { 'ramdisk' } },
    { package = 'beep',    bins = { 'beep' } },
    { package = 'ext2',    bins = { 'ext2' } },
    { package = 'fat',     bins = { 'fat' } },
    { package = 'memfs',   bins = { 'memfs' } },
    { package = 'IPv4',    bins = { 'ipv4' } },
    { package = 'UDP',     bins = { 'udp' } },
    { package = 'empty',   bins = { 'empty' } },
    { package = 'idle',    bins = { 'idle' } },
    { package = 'crash',   bins = { 'crash' } },
    { package = 'doomrts', bins = { 'doomrts' } },
}

depend('kernel')
-- The kernel debugger is built and put on the disk, but not loaded (svn's KDEBUG=1 did that)
depend('kdebug')
-- libthing is built as svn's user/Makefile did, though nothing links it yet
depend('libthing')
-- libvfs is built as svn's lib/Makefile did (svn r530), though nothing links it yet
depend('libvfs')
-- libmetakit is built as svn's lib/Makefile did (svn r623), though nothing links it yet
depend('libmetakit')
-- The D test is not built: since svn r238 it imports phobos modules that don't
-- exist yet ("phobos is broken don't even bother"). svn never built it either.
for _, m in ipairs(modules) do
    depend(m.package)
end

bd = builddir()

local list = {}
for _, m in ipairs(modules) do
    for _, b in ipairs(m.bins) do
        table.insert(list, b .. '.bin')
    end
end

bd:mkdir(bd.new_install, {'boot'})
local args = { '-c', 'printf "%s\\n" "$@" > "$0"', bd.new_install .. '/boot/modules.list' }
for _, b in ipairs(list) do
    table.insert(args, b)
end
bd:cmd('', 'sh', args)
