require 'helpers/bfos'

depend('lib')
depend('kernel') -- for shared.h, the kernel's shared page (meminfo)

bfos.component()
