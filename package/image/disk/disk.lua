-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'

depend('image/rootfs')

bd = builddir()

rootfs_tarball = bd.staging .. '/rootfs.tar'

bd:mkdir('', {'disk'})
bd:cmd('disk', 'tar', {'-xpf', rootfs_tarball})

bd:fetch {
    method = 'copyfile',
    uri = 'create-grub-menu.sh',
}
bd:cmd('disk', 'sh', {'../create-grub-menu.sh'})

bd:cmd('', 'grub-mkrescue', {'-o', 'boot.cd', 'disk', '--', '-volid', 'BFOS'})

bd:cp('', {}, 'boot.cd', bd.new_install)
bd:installfile('boot.cd')
