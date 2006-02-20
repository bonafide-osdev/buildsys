require 'helpers/buildsys'

-- MNO, the Migrating Networked Os (svn r884): a new kernel, with
-- nothing for it to run yet.
depend('mno')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', ': > "$0"', bd.new_install .. '/boot/modules.list' })
