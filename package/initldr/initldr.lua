require 'helpers/bfos'

-- (which machine it's for: see its Makefile)
bfos.component({ 'ARCH=' .. feature('arch') })
