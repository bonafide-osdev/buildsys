--[[
Everything programs link as their C library: lib (libuser.a and the start
files) with libconsole, libvfs and libthing, which stdio's streams are made of
(svn r696 built them all into its libc), and libcfileio, the streams
themselves (svn r731). lib's Makefile.user links them, so
programs depend on this rather than on lib.
]]
depend('lib')
depend('libthing')
depend('libvfs')
depend('libconsole')
depend('libcfileio')
