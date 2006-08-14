-- MM as a kernel that GRUB starts
feature('debug', 'yes')
feature('serial', 'yes')
feature('debug-screen', 'yes')
feature('bochs-e9', 'yes')
feature('mm:arch', 'x86')

require 'targets/mm'

depend('image/disk')
