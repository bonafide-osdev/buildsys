-- A program that uses it
require 'helpers/buildsys'

depend('count')

local bd = builddir()

bd:fetch {
    method = 'copyfile',
    uri = 'main.c',
}
bd:mkdir('', bd.new_install .. '/bin')
bd:cmd('', 'gcc', {
    '-O2', '-Wall', '-I' .. bd.staging .. '/include', '-DGREETING="' .. feature('greeting') .. '"',
    '-o', bd.new_install .. '/bin/words', 'main.c', '-L' .. bd.staging .. '/lib', '-lcount',
})
