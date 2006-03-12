require 'helpers/buildsys'

--[[
The programs started at boot, in the order GRUB loads them as modules. Each is
installed as /boot/<name>.bin by its package.

Svn r938 replaced the kernel with NPM's, whose system calls (capabilities) no
program uses yet: svn r940 stopped building all but the kernel and libc. Each
comes back once it's been changed to use them.
]]
local modules = {
}

depend('kernel')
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
