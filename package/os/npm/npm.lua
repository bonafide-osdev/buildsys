require 'helpers/buildsys'
require 'helpers/programs'

-- NPM's kernel. GRUB starts it, and it starts loader
depend('npm')
depend('lib')

programs.install('npm')
