-- initldr, which gets the machine ready for a kernel (MM)
feature('debug', 'yes')
feature('serial', 'yes')
feature('debug-screen', 'yes')
feature('bochs-e9', 'yes')

depend('image/disk')
feature('os', 'initldr')
feature('mm:arch', 'x86')

require 'config/defaults'
require 'config/versions-mm'
