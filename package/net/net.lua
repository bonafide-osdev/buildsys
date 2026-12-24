require 'helpers/bfos'

depend('lib')
depend('libauth')
depend('libdevmgr')
-- (for its tools, such as ping)
depend('libthing')
depend('libudp')

bfos.component()
