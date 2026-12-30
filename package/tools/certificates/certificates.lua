-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
Who's trusted to say that a web server is what it says it is, for tools/curl and tools/git: it's
Mozilla's list, which curl's authors make a file of. (There's a new one every few months:
https://curl.se/docs/caextract.html)
]]
require 'helpers/buildsys'

local file = 'cacert-2026-12-03.pem'

local bd = builddir(true)

bd:fetch {
    method = 'dl',
    uri = 'https://curl.se/ca/' .. file,
    copyto = file,
}
bd:mkdir('', bd.new_install .. '/tools/share')
bd:cp('', {}, file, bd.new_install .. '/tools/share/certificates.pem')
