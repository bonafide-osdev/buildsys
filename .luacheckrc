-- buildsyspp provides these to package scripts.
std = 'lua52'
globals = {
    -- buildsyspp
    'builddir', 'depend', 'feature', 'intercept', 'name',
    -- helpers
    'bfos', 'programs', 'fetch_component',
    -- package-level variables shared with helpers
    'bd', 'helper_files', 'rootfs_tarball', 'tarball_name',
}
max_line_length = 100

-- Generated, one long line per component.
files['config/versions-*.lua'] = { max_line_length = false }
