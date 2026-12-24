require 'helpers/buildsys'

-- The list of users, which auth gets from the boot loader (so it's in modules.list)
bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:fetch {
    method = 'copyfile',
    uri = 'users.txt',
}
bd:cp('', {}, 'users.txt', bd.new_install .. '/boot/users.txt')
