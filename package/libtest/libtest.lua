-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'

-- Programs and libraries for trying shared libraries that are on disks (see libtest.h). They're on
-- the CD, in /progs and /lib. crasher is a driver, for trying what devmgr
-- does. (Without the feature 'shared-libs' there's nothing to try)
depend('bfos/build-helpers', 'host')
depend('lib')
depend('libauth')
depend('libdevmgr')
depend('libdraw')
depend('libge')
depend('libthing')
depend('libudp')
depend('libvfs')
depend('libwidget')

bd = builddir()

for _, file in ipairs({ 'Makefile', 'one.mk', 'libtest.h', 'libinlib.c', 'libbeside.c', 'libgone.c',
        'uselibs.c', 'usesgone.c', 'nothing.c', 'manyruns.c', 'hungry.c', 'nettest.c',
        'showargs.c', 'manystops.c', 'endings.c', 'spawning.c',
        'filetest.c', 'owntest.c', 'bigfile.c', 'movetest.c', 'restarts.c', 'crasher.c', 'rights.c',
        'xwjoin.c', 'gewindow.c', 'scribble.c', 'gespeed.c', 'widgets.c' }) do
    bd:fetch {
        method = 'copyfile',
        uri = file,
    }
end

bd:make('.', { 'install',
    'BUILD_HELPERS=' .. bd.staging .. '/build/',
    'GPREFIX=' .. feature('cross-prefix'),
    'STAGING=' .. bd.staging,
    'SHARED_LIBS=1',
    'DESTDIR=' .. bd.new_install,
})
