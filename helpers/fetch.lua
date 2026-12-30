-- SPDX-FileCopyrightText: 2026 Scott Parlane
-- SPDX-License-Identifier: GPL-3.0-only

require 'helpers/buildsys'

--[[
Fetch the source of a BFOS component.

The location comes from the package's scoped 'url' feature, set in
config/versions-<os>.lua as feature('<package>:url', '<git url>#<commit>').

When the 'local-repos' feature is set (build.sh does this when BFOS_REPOS
is set), the repository is fetched from <local-repos>/<repo name>
instead of the server; the commit is the same either way. (It can be a git daemon's URL too:
scripts/self.py does that.)

Returns the directory (relative to the build directory) holding the source.
]]
function fetch_component(bd)
    local url = feature('url')
    if url == nil then
        error('no url feature set for package ' .. name())
    end

    local giturl, ref = url:match('^(.*)#(.*)$')
    if giturl == nil then
        error('url for package ' .. name() .. ' must end in #<commit>: ' .. url)
    end

    local repo = giturl:match('([^/:]+)%.git$') or giturl:match('([^/:]+)$')

    local local_repos = feature('local-repos')
    if local_repos ~= nil and local_repos ~= '' then
        giturl = local_repos .. '/' .. repo
    end

    bd:fetch {
        method = 'git',
        uri = giturl,
        branch = ref,
        reponame = repo,
    }

    return repo
end
