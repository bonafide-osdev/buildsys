-- A library, from an archive, with a patch for it
require 'helpers/buildsys'

local bd = builddir()

bd:extract(bd:fetch {
    method = 'dl', -- (it's there already: see tools/buildsyspp)
    uri = 'nowhere/count.tar.gz',
})
bd:patch('count', 1, { 'spaces.patch' })
bd:make('count', { 'install', 'DESTDIR=' .. bd.new_staging })
