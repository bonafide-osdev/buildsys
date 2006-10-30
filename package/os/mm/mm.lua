require 'helpers/buildsys'

-- MM (mighty micro, svn r1038). GRUB starts initldr, which starts it (since svn
-- r1119): it's the first module. MM starts loader (since svn r1135), which stops
-- at its first system call, as MM doesn't have any yet.
depend('initldr')
depend('mm')
depend('loader')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', {
    '-c', 'printf "%s\\n" "$@" > "$0"', bd.new_install .. '/boot/modules.list',
    'kernel.bin', 'loader.bin',
})
