-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
tools.img, a disk (ext2, so it can be written) with the compiler for BFOS and what's made with it.
BFOS has it at /tools:

  qemu-system-i386 -m 512 -cdrom boot.cd -drive file=tools.img,format=raw,if=virtio
]]
require 'helpers/buildsys'

depend('tools/binutils')
depend('tools/buildsyspp')
depend('tools/busybox')
depend('tools/certificates')
depend('tools/curl')
depend('tools/gcc')
depend('tools/git')
depend('tools/hello')
depend('tools/libd')
depend('tools/make')
depend('tools/nasm')

local bd = builddir()

bd:fetch {
    method = 'deps',
    to = 'root',
}
bd:cmd('', 'truncate', { '-s', '512M', 'tools.img' })
bd:cmd('', 'mke2fs', {
    '-q', '-F', '-t', 'ext2', '-I', '128', '-L', 'tools', '-d', 'root/tools', 'tools.img',
})
bd:mkdir('', bd.new_install)
bd:cp('', { '--sparse=always' }, 'tools.img', bd.new_install)
bd:installfile('tools.img')
