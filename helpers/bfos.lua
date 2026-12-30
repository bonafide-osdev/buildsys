-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'
require 'helpers/fetch'

depend('bfos/build-helpers', 'host')

bfos = {}

-- Features that turn into make variables (set to 1 or 0).
local feature_map = {
    { feature = 'verbose',      make_opt = 'V' },
    { feature = 'debug',        make_opt = 'DEBUG' },
    { feature = 'debug-screen', make_opt = 'DEBUG_SCREEN' },
    { feature = 'debug-serial', make_opt = 'DEBUG_SERIAL' },
    { feature = 'bochs-e9',     make_opt = 'DEBUG_BOCHS' },
    { feature = 'shared-libs',  make_opt = 'SHARED_LIBS' },
}

--[[
Build and install a BFOS component (kernel, library or program) from its
repository. Its Makefile must include $(BUILD_HELPERS)/Makefile.common, which
provides the all, install and install-dev targets. make_args are extra
arguments for make.
]]
function bfos.component(make_args)
    local bd = builddir()
    local src = fetch_component(bd)

    local common = {
        'BUILD_HELPERS=' .. bd.staging .. '/build/',
        'GPREFIX=' .. feature('cross-prefix'),
        'STAGING=' .. bd.staging,
    }
    for _, v in ipairs(make_args or {}) do
        table.insert(common, v)
    end
    for _, fm in ipairs(feature_map) do
        local value = (feature(fm.feature) == 'yes') and '1' or '0'
        table.insert(common, fm.make_opt .. '=' .. value)
    end

    local build = {
        '-j' .. feature('job-limit'),
        '-l' .. feature('load-limit'),
    }
    for _, v in ipairs(common) do
        table.insert(build, v)
    end
    bd:make(src, build)

    local install = { 'install', 'DESTDIR=' .. bd.new_install }
    local install_dev = { 'install-dev', 'DESTDIR=' .. bd.new_staging }
    for _, v in ipairs(common) do
        table.insert(install, v)
        table.insert(install_dev, v)
    end
    bd:make(src, install)
    bd:make(src, install_dev)
end
