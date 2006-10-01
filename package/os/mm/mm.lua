require 'helpers/buildsys'

-- MM (mighty micro, svn r1038). GRUB starts initldr, which starts it (since svn
-- r1119): it's the first module. It doesn't load the others yet.
depend('initldr')
depend('mm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', 'echo kernel.bin > "$0"', bd.new_install .. '/boot/modules.list' })
