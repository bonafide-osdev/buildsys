-- MM as a kernel, which initldr starts
feature('debug', 'yes')
feature('serial', 'yes')
feature('debug-screen', 'yes')
feature('bochs-e9', 'yes')
feature('mm:arch', 'x86')
feature('initldr:arch', 'x86')

require 'targets/mm'

depend('image/disk')
require 'config/versions-initldr'
require 'config/versions-bfos' -- (loader, and what it's built with)
