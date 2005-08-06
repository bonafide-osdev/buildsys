require 'helpers/buildsys'

-- ostest (svn r754): a new system, a kernel, and a test program
-- that it starts from a module.
depend('kernel')
depend('ostest')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', 'echo test.bin > "$0"', bd.new_install .. '/boot/modules.list' })
