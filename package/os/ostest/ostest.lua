require 'helpers/buildsys'

-- ostest (svn r754): a new system, just a kernel so far, with no modules.
depend('kernel')
depend('ostest')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', ': > "$0"', bd.new_install .. '/boot/modules.list' })
