-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

--[[
Extra methods on buildsyspp's builddir object, wrapping common commands.

Arguments that take a list accept either a single string or a table of
strings.
]]

local _builddir = builddir

-- Append v (a string or a table of strings) to list.
local function append(list, v)
    if type(v) == 'table' then
        for _, x in ipairs(v) do
            table.insert(list, x)
        end
    elseif v ~= nil then
        table.insert(list, v)
    end
    return list
end

function builddir(arg)
    local bd = _builddir(arg or false)

    -- sed -i -e expr files...
    function bd.sed(self, dir, expr, files)
        self:cmd(dir, 'sed', append({'-i', '-e', expr}, files))
    end

    -- mkdir -p paths...
    function bd.mkdir(self, dir, paths)
        self:cmd(dir, 'mkdir', append({'-p'}, paths))
    end

    -- sh -c command
    function bd.shell(self, dir, command, env)
        self:cmd(dir, 'sh', {'-c', command}, env or {})
    end

    -- make options...
    function bd.make(self, dir, options, env)
        self:cmd(dir, 'make', options, env or {})
    end

    -- cp options... src... dest
    function bd.cp(self, dir, options, src, dest)
        self:cmd(dir, 'cp', append(append(append({}, options), src), dest))
    end

    -- mv options... src... dest
    function bd.mv(self, dir, options, src, dest)
        self:cmd(dir, 'mv', append(append(append({}, options), src), dest))
    end

    -- rm options... paths...
    function bd.rm(self, dir, options, paths)
        self:cmd(dir, 'rm', append(append({}, options), paths))
    end

    -- ln options... target link
    function bd.ln(self, dir, options, target, link)
        self:cmd(dir, 'ln', append(append(append({}, options), target), link))
    end

    -- chmod options... paths...
    function bd.chmod(self, dir, options, paths)
        self:cmd(dir, 'chmod', append(append({}, options), paths))
    end

    -- Print a line of output in line with the rest of the build output
    -- (unlike print(), which runs when the package script is read).
    function bd.println(self, fmt, ...)
        self:cmd('', 'echo', {'-e', string.format(fmt, ...)})
    end

    return bd
end
