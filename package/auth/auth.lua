require 'helpers/bfos'

depend('lib')
depend('kernel') -- for auth.h, the messages the kernel sends auth

bfos.component()
