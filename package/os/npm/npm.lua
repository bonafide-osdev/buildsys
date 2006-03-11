require 'helpers/buildsys'

-- NPM (Network Process Migration, svn r933): a new kernel, from MNO's,
-- and from svn r935 a program for it to load.
depend('npm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', { '-c', 'echo testapp > "$0"', bd.new_install .. '/boot/modules.list' })
