require 'helpers/buildsys'

-- ostest (svn r754): a new system, just a kernel so far. boot_ap, the code
-- that starts another processor, is loaded as its first module.
depend('kernel')
depend('ostest')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', 'echo boot_ap > "$0"', bd.new_install .. '/boot/modules.list' })
