require 'helpers/buildsys'

--[[
What GRUB loads as modules, in order. Each is installed as /boot/<name>.bin by
its package. The kernel starts the first, loader (svn r943), which starts the
ELF programs after it.

Svn r938 replaced the kernel with NPM's, whose system calls (capabilities) few
programs use yet. r1072 removed the others: they come back when they've been
rewritten to use them (the old ones are on the claude-oldtrunk branch).
]]
local modules = {
    { package = 'loader', bins = { 'loader' } },
    { package = 'auth',   bins = { 'auth' } },
    { package = 'test',   bins = { 'test' } },
}

depend(feature('kernel'))
depend('lib')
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
