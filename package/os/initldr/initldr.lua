-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'

-- initldr by itself, to test it (AMD64, svn r1149): it starts its test kernel
depend('initldr')

bd = builddir()

bd:mkdir(bd.new_install, {'boot'})
bd:cmd('', 'sh', {
    '-c', 'printf "%s\\n" "$@" > "$0"', bd.new_install .. '/boot/modules.list',
    'ldrtest.bin',
})
