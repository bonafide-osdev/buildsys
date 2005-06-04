require 'helpers/bfos'

depend('libc')
depend('kernel') -- for auth.h, the messages the kernel sends auth

bfos.component()
