-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'

depend('os/' .. feature('os'))

bd = builddir()

bd:fetch {
    method = 'deps',
    to = 'root',
}

tarball_name = 'rootfs.tar'

bd:cmd('', 'tar', {'-cpf', tarball_name, '-C', 'root', '.'})

bd:cp('', {}, tarball_name, bd.new_staging)
bd:cp('', {}, tarball_name, bd.new_install)
bd:installfile(tarball_name)
