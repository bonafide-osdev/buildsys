require 'helpers/buildsys'

-- NPM (Network Process Migration, svn r933): a new kernel, from MNO's,
-- and from svn r935 a program for it to load.
depend('npm')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
local write_list = 'echo testapp > "$0"'
bd:cmd('', 'sh', { '-c', write_list, bd.new_install .. '/boot/modules.list' })
