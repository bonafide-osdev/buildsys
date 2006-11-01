require 'helpers/buildsys'

-- MM (mighty micro, svn r1038). GRUB starts initldr, which starts it (since svn
-- r1119): it's the first module. MM starts loader (since svn r1135), which starts
-- the other programs now that it has system calls (svn r1156): the same ones as on
-- NPM's kernel (see os/bfos).
depend('initldr')
depend('mm')

local modules = { 'loader', 'auth', 'devmgr', 'vfs', 'console', 'test' }

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
local args = {
    '-c', 'printf "%s\\n" "$@" > "$0"', bd.new_install .. '/boot/modules.list',
    'kernel.bin',
}
for _, m in ipairs(modules) do
    depend(m)
    table.insert(args, m .. '.bin')
end
bd:cmd('', 'sh', args)
