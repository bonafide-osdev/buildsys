require 'helpers/buildsys'

-- MM (mighty micro), started by GRUB (svn r1038). It doesn't load modules yet.
depend('mm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', ': > "$0"', bd.new_install .. '/boot/modules.list' })
