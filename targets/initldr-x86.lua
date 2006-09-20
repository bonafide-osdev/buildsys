-- initldr, which gets the machine ready for a kernel, on its own
feature('debug', 'yes')
feature('serial', 'yes')
feature('debug-screen', 'yes')
feature('bochs-e9', 'yes')

depend('image/disk')
feature('os', 'initldr')

require 'config/defaults'
