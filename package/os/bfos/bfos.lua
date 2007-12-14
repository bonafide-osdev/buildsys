require 'helpers/buildsys'
require 'helpers/programs'

depend(feature('kernel'))
depend('lib')

programs.install('npm')
