-- Build defaults
feature('job-limit', '1')
feature('load-limit', '8')
feature('target-tuple', 'i686-elf')
feature('cross-prefix', feature('target-tuple') .. '-')
-- C programs use shared libraries (no: everything's in each program)
feature('shared-libs', 'yes')

require('config/versions-' .. feature('os'))
