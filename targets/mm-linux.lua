-- MM as an ordinary Linux program (32-bit), made by the build container's own
-- compiler
feature('debug', 'yes')
feature('cross-prefix', '')
feature('mm:arch', 'linux')

require 'targets/mm'

depend('mm')
