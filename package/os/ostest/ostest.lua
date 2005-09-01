require 'helpers/buildsys'

-- ostest (svn r754): a new system, a kernel, and test programs
-- that it starts from modules.
depend('kernel')
depend('ostest')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
local modules = bd.new_install .. '/boot/modules.list'
bd:cmd('', 'sh', { '-c', 'printf "test.bin\\ntest2.bin\\n" > "$0"', modules })
