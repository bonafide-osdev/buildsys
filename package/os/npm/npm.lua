require 'helpers/buildsys'

-- NPM (Network Process Migration, svn r933): a new kernel, from MNO's,
-- with nothing for it to run yet.
depend('npm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', ': > "$0"', bd.new_install .. '/boot/modules.list' })
