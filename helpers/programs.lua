--[[
The programs that an image has. GRUB loads them as modules, in this order. Each
is installed as /boot/<name>.bin by the package of the same name. The kernel
starts loader (svn r943; NPM's finds it by name from svn r1089), which starts the
others, as they're ELF programs.

A program's type says who loader tells about it (svn r1166): 'a' is auth, and 'd'
is devmgr (it's a driver).

Svn r938 replaced the kernel with NPM's, whose system calls (capabilities) few
programs use yet. r1072 removed the others: they come back when they've been
rewritten to use them (the old ones are on the claude-oldtrunk branch).

A program of type 'o' is optional: loader keeps it until someone asks for it (F2 on the
console, or crash's run).

One that isn't in the package of the same name has 'package'.

One with 'only' is just for that kernel ('npm' or 'mm'). (None are: they have the same
system calls.)

Shared libraries (feature 'shared-libs') are modules too, of type 's': loader puts
them in the programs that need them.
]]
programs = {}

local libraries = {
    { package = 'lib', name = 'libc' },
    { package = 'libd', name = 'libd' },
    { package = 'libdevmgr', name = 'libdevmgr' },
    { package = 'libauth', name = 'libauth' },
    { package = 'libthing', name = 'libthing' },
    { package = 'libconsole', name = 'libcon' },
    { package = 'libvfs', name = 'libvfs' },
    { package = 'libudp', name = 'libudp' },
}

local list = {
    { name = 'loader' },
    { name = 'auth' },
    { name = 'devmgr', type = 'a' },
    { name = 'vfs', type = 'a' },
    { name = 'console', type = 'a' },
    { name = 'net', type = 'a' },
    { name = 'cluster', type = 'a' },
    { name = 'pci', type = 'd' },
    { name = 'ide', type = 'd' },
    { name = 'keyboard', type = 'd' },
    { name = 'mouse', type = 'd' },
    { name = 'rtl8139', type = 'd' },
    { name = 'e1000', type = 'd' },
    { name = 'virtio-net', type = 'd' },
    { name = 'video', type = 'd' },
    { name = 'serial', type = 'd' },
    { name = 'ramdisk', type = 'd' },
    { name = 'floppy', type = 'd' },
    { name = 'virtio-blk', type = 'd' },
    { name = 'fat', type = 'd' },
    { name = 'ext2', type = 'd' },
    { name = 'iso9660', type = 'd' },
    { name = 'memfs', type = 'd' },
    { name = 'test' },
    { name = 'dtest', type = 'a' },
    { name = 'ping' },
    { name = 'pong' },
    { name = 'sleep' },
    { name = 'testconsole', type = 'a' },
    { name = 'testthing', type = 'a' },
    { name = 'compliance' },
    { name = 'crash', type = 'o' },
    { name = 'clustertest', type = 'o', package = 'cluster' },
}

-- Depend on the programs for a kernel, and write /boot/modules.list: they're after the
-- modules in first (if there are any).
function programs.install(kernel, first)
    local lines = first or {}
    local shared = (feature('shared-libs') == 'yes')
    for _, p in ipairs(list) do
        if p.only == nil or p.only == kernel then
            depend(p.package or p.name)
            table.insert(lines, p.name .. '.bin' .. (p.type and (' ' .. p.type) or ''))
        end
        if p.name == 'loader' and shared then
            for _, l in ipairs(libraries) do
                depend(l.package)
                table.insert(lines, l.name .. '.so s')
            end
        end
    end

    if shared then
        depend('libtest')
    end
    depend('users')
    table.insert(lines, 'users.txt')

    local bd = builddir()
    bd:mkdir(bd.new_install, {'boot'})
    local args = { '-c', 'printf "%s\\n" "$@" > "$0"', bd.new_install .. '/boot/modules.list' }
    for _, l in ipairs(lines) do
        table.insert(args, l)
    end
    bd:cmd('', 'sh', args)
end
