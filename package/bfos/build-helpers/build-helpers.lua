require 'helpers/buildsys'

bd = builddir()

helper_files = {
    'Makefile.common',
}

bd:mkdir(bd.new_staging, {'build'})

for _, f in ipairs(helper_files) do
    bd:fetch {
        method = 'copyfile',
        uri = f,
    }
    bd:cp('', {}, f, bd.new_staging .. '/build/' .. f)
end
