require 'helpers/buildsys'

--[[
The programs started at boot, in the order GRUB loads them as modules
(the SUBDIRS order of the original user/Makefile). Each is installed as
/boot/<name>.bin by its package.
]]
local modules = {
    { package = 'idle',    bins = { 'idle' } },
    { package = 'keyb',    bins = { 'keyb' } },
    { package = 'console', bins = { 'console' } },
    { package = 'test',    bins = { 'test' } },
    { package = 'shmem',   bins = { 'shmem1', 'shmem2' } },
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
