require 'helpers/buildsys'

--[[
The programs started at boot, in the order GRUB loads them as modules
(the SUBDIRS order of the original user/Makefile). Each is installed as
/boot/<name>.bin by its package.
]]
local modules = {
    { package = 'auth',    bins = { 'auth' } },
    { package = 'idle',    bins = { 'idle' } },
    { package = 'console', bins = { 'console' } },
    { package = 'lock',    bins = { 'lock' } },
    { package = 'vfs',     bins = { 'vfs' } },
    { package = 'video',   bins = { 'video' } },
    { package = 'pci',     bins = { 'pci' } },
    { package = 'serial',  bins = { 'serial' } },
    { package = 'floppy',  bins = { 'floppy' } },
    { package = 'keyb',    bins = { 'keyb' } },
    { package = 'ide',     bins = { 'ide' } },
    { package = 'keyb-echo',bins = { 'keyb-echo' } },
    { package = 'c++test', bins = { 'cpptest' } },
    { package = 'ne2k',    bins = { 'ne2k' } },
    { package = 'IPv4',    bins = { 'ipv4' } },
    { package = 'UDP',     bins = { 'udp' } },
}

depend('kernel')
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
