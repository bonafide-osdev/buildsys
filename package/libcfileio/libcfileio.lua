require 'helpers/bfos'

depend('lib')
depend('libthing') -- streams are things (svn r696)
depend('libvfs') -- fopen's files
depend('libconsole') -- stdin, stdout and stderr

bfos.component()
