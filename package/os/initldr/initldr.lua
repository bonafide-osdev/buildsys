require 'helpers/buildsys'

-- initldr (svn r1108), started by GRUB, with MM as a module (svn r1112). It
-- only finds and maps it: it doesn't start it yet.
depend('initldr')
depend('mm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', 'echo kernel-initldr.bin > "$0"', bd.new_install .. '/boot/modules.list' })
