require 'helpers/buildsys'

-- NPM (Network Process Migration, svn r933): a new kernel, from MNO's,
-- and from svn r935 a program for it to load.
-- (From svn r941 it loads every module: it's there twice, to show that.)
depend('npm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
local write_list = 'printf "testapp\\ntestapp\\n" > "$0"'
bd:cmd('', 'sh', { '-c', write_list, bd.new_install .. '/boot/modules.list' })
