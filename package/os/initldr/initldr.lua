require 'helpers/buildsys'

-- initldr (svn r1108), started by GRUB. It has no kernel to load yet.
depend('initldr')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', ': > "$0"', bd.new_install .. '/boot/modules.list' })
