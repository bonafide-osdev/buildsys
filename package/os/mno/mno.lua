require 'helpers/buildsys'

-- MNO, the Migrating Networked Os (svn r884): a new kernel, and
-- from svn r908 a program for it to load.
depend('mno')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', 'echo testapp > "$0"', bd.new_install .. '/boot/modules.list' })
