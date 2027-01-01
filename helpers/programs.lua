-- SPDX-FileCopyrightText: 2026-2027 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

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

What a program's allowed to do is in 'rights': 'h' is using the hardware (I/O ports, physical
memory and interrupts), 'm' is reading the modules (auth's users are in one), and 'n' is
connecting this machine to others. loader gives it those. Nothing that a user starts has any.
'r' is for a service that's started again if it ends. (devmgr sees to drivers.)

One that isn't in the package of the same name has 'package'.

One with 'only' is just for that kernel ('npm' or 'mm'). (None are: they have the same
system calls.)

What one can't work without is in 'needs': a set (see below) that has it gets those too.
'test' says that it's only there to test the rest, and 'broken' that it crashes: only a set that
has its name gets it. 'graphics' is for one that's only in the sets that have a graphics mode.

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
    { name = 'auth', rights = 'm' },
    { name = 'devmgr', type = 'a', needs = { 'auth' } },
    { name = 'vfs', type = 'a', needs = { 'devmgr' } },
    { name = 'console', type = 'a', needs = { 'devmgr' } },
    {
        name = 'graphics-engine', type = 'a', rights = 'r',
        needs = { 'console', 'video' }, graphics = true,
    },
    { name = 'net', type = 'a', needs = { 'devmgr' } },
    { name = 'cluster', type = 'a', rights = 'n', needs = { 'net' } },
    { name = 'pci', type = 'd', rights = 'h', needs = { 'devmgr' } },
    { name = 'ide', type = 'd', rights = 'h', needs = { 'vfs', 'pci' } },
    { name = 'ahci', type = 'd', rights = 'h', needs = { 'vfs', 'pci' } },
    { name = 'nvme', type = 'd', rights = 'h', needs = { 'vfs', 'pci' } },
    { name = 'xhci', type = 'd', rights = 'h', needs = { 'pci' } },
    { name = 'uhci', type = 'd', rights = 'h', needs = { 'pci' } },
    { name = 'ehci', type = 'd', rights = 'h', needs = { 'pci', 'uhci' } },
    { name = 'usb-storage', type = 'd', needs = { 'vfs', 'xhci', 'ehci' } },
    { name = 'keyboard', type = 'd', rights = 'h', needs = { 'console' } },
    { name = 'usb-keyboard', type = 'd', needs = { 'console', 'xhci', 'ehci' } },
    { name = 'usb-mouse', type = 'd', needs = { 'console', 'xhci', 'ehci' } },
    { name = 'rtl8139', type = 'd', rights = 'h', needs = { 'net', 'pci' } },
    { name = 'rtl8125', type = 'd', rights = 'h', needs = { 'net', 'pci' } },
    { name = 'e1000', type = 'd', rights = 'h', needs = { 'net', 'pci' } },
    { name = 'virtio-net', type = 'd', rights = 'h', needs = { 'net', 'pci' } },
    { name = 'video', type = 'd', rights = 'hm', needs = { 'console' } },
    { name = 'serial', type = 'd', rights = 'h', needs = { 'devmgr' } },
    { name = 'ramdisk', type = 'd', needs = { 'vfs' } },
    { name = 'floppy', type = 'd', rights = 'h', needs = { 'vfs' } },
    { name = 'virtio-blk', type = 'd', rights = 'h', needs = { 'vfs', 'pci' } },
    { name = 'fat', type = 'd', needs = { 'vfs' } },
    { name = 'ext2', type = 'd', needs = { 'vfs' } },
    { name = 'iso9660', type = 'd', needs = { 'vfs', 'ide', 'ahci' } },
    { name = 'memfs', type = 'd', needs = { 'vfs' } },
    { name = 'test', test = true },
    { name = 'dtest', type = 'a', needs = { 'auth' }, test = true },
    { name = 'ping', needs = { 'pong' }, test = true },
    { name = 'pong', test = true },
    { name = 'sleep', test = true },
    { name = 'testconsole', type = 'a', needs = { 'console' }, test = true },
    { name = 'testthing', type = 'a', needs = { 'console' }, test = true },
    { name = 'compliance', rights = 'h', test = true },
    { name = 'crash', type = 'o', needs = { 'auth', 'console', 'keyboard', 'video' } },
    { name = 'session', type = 'o', needs = { 'graphics-engine' }, graphics = true },
    { name = 'terminal', type = 'o', needs = { 'session', 'crash' }, graphics = true },
    { name = 'launcher', type = 'o', package = 'terminal', needs = { 'terminal' },
        graphics = true },
    { name = 'remote', type = 'o', needs = { 'session', 'net', 'vfs' }, graphics = true },
    { name = 'clustertest', type = 'o', package = 'cluster', needs = { 'cluster' } },
    { name = 'crasher', type = 'd', package = 'libtest', needs = { 'devmgr' }, broken = true },
}

-- What can be started, each with an entry in GRUB's menu (the first one's the default). A
-- machine whose version (see qemu's -smbios type=1) is 'bfos-' and one's name starts that. They
-- have the programs in 'programs', and what those need. (Or all of them, or all but the tests.)
-- The files on the CD are the same whichever it is. (graphics: GRUB sets a graphics mode for it.
-- one: the kernel doesn't use the computer's other processors)
local sets = {
    { name = 'all', title = 'BFOS', programs = 'all' },
    { name = 'usual', title = 'BFOS without the tests', programs = 'usual' },
    { name = 'graphics', title = 'BFOS in a graphics mode', programs = 'usual', graphics = true },
    { name = 'one', title = 'BFOS with one processor', programs = 'usual', one = true },
    { name = 'one-graphics', title = 'BFOS in a graphics mode, with one processor',
        programs = 'usual', graphics = true, one = true },
    { name = 'small', title = 'BFOS with only a console', programs = { 'crash' } },
    { name = 'files', title = 'BFOS with files', programs = {
        'crash', 'iso9660', 'fat', 'ext2', 'memfs', 'nvme', 'virtio-blk',
    } },
    { name = 'net', title = 'BFOS with files and a network', programs = {
        'crash', 'iso9660', 'memfs', 'e1000', 'rtl8139', 'rtl8125', 'virtio-net',
    } },
    { name = 'cluster', title = 'BFOS with other machines', programs = {
        'crash', 'iso9660', 'ext2', 'memfs', 'e1000', 'clustertest',
    } },
    { name = 'usb', title = 'BFOS with USB', programs = {
        'crash', 'iso9660', 'fat', 'ext2', 'memfs', 'usb-storage', 'usb-keyboard', 'usb-mouse',
    } },
    { name = 'drivers', title = 'BFOS with a driver that crashes', programs = {
        'crash', 'iso9660', 'ext2', 'memfs', 'virtio-blk', 'nvme', 'e1000', 'rtl8139', 'virtio-net',
        'crasher',
    } },
}

-- Which programs are in a set, by name
local function find_programs(set)
    local by_name, found = {}, { loader = true }
    for _, p in ipairs(list) do
        by_name[p.name] = p
    end
    local function add(name)
        if found[name] then
            return
        end
        if by_name[name] == nil then
            error("there isn't a program called " .. name)
        end
        found[name] = true
        for _, n in ipairs(by_name[name].needs or {}) do
            add(n)
        end
    end
    for _, p in ipairs(list) do
        local wanted = set.programs == 'all' or (set.programs == 'usual' and not p.test)
        if wanted and not p.broken and (set.graphics or not p.graphics) then
            add(p.name)
        end
    end
    if type(set.programs) == 'table' then
        for _, name in ipairs(set.programs) do
            add(name)
        end
    end
    return found
end

-- Depend on the programs for a kernel, and write /boot/sets/NAME for each set: its title, and
-- then its modules (after the ones in first, if there are any). /boot/sets/list has their names,
-- and what's special about them.
function programs.install(kernel, first)
    local shared = (feature('shared-libs') == 'yes')
    for _, p in ipairs(list) do
        if p.only == nil or p.only == kernel then
            depend(p.package or p.name)
        end
    end
    if shared then
        for _, l in ipairs(libraries) do
            depend(l.package)
        end
        depend('libtest')
    end
    depend('users')

    local bd = builddir()
    bd:mkdir(bd.new_install, {'boot'})
    bd:mkdir(bd.new_install, {'boot/sets'})
    local function write(name, lines)
        local args = { '-c', 'printf "%s\\n" "$@" > "$0"', bd.new_install .. '/boot/sets/' .. name }
        for _, l in ipairs(lines) do
            table.insert(args, l)
        end
        bd:cmd('', 'sh', args)
    end

    write('../one-processor', { 'this is for the kernel, which only looks for its name' })
    local names = {}
    for _, set in ipairs(sets) do
        local found = find_programs(set)
        local lines = { set.title }
        for _, l in ipairs(first or {}) do
            table.insert(lines, l)
        end
        for _, p in ipairs(list) do
            if found[p.name] and (p.only == nil or p.only == kernel) then
                local after = (p.type or (p.rights and '-') or '') .. (p.rights or '')
                table.insert(lines, p.name .. '.bin' .. (after ~= '' and (' ' .. after) or ''))
            end
            if p.name == 'loader' and shared then
                for _, l in ipairs(libraries) do
                    table.insert(lines, l.name .. '.so s')
                end
            end
        end
        table.insert(lines, 'users.txt')
        if set.one then
            table.insert(lines, 'one-processor')
        end
        write(set.name, lines)
        table.insert(names, set.name .. (set.graphics and ' graphics' or ''))
    end
    write('list', names)
end
