-- BFOS for x86, with NPM as its kernel. (No keyboard, screen or network: NPM can't give
-- drivers what they need)
feature('debug', 'yes')
feature('serial', 'yes')
-- (yes: the debug output goes to the screen too, instead of the console)
feature('debug-screen', 'no')
feature('bochs-e9', 'yes')

require 'targets/npm'
