#!/bin/sh
# Build this, again when there's nothing to do, and then with something different. Only what's
# changed, and what uses that, is built
built() {
	buildsys targets/example "$@" > log 2>&1 || { cat log; exit 1; }
	# shellcheck disable=SC2046,SC2005 # (all on one line)
	echo $(sed -n 's/^example,\([a-z.]*\): Building \.\.\.$/\1/p' log)
	output/example/words/new/install/bin/words
}
wrong=0
is() {
	[ "$1" = "$2" ] || { echo "WRONG: '$1', not '$2'"; wrong=1; }
}
is "$(built)" "count words example.lua
hello, there are 4 words"
is "$(built)" "
hello, there are 4 words"
is "$(built -- greeting=goodbye)" "words example.lua
goodbye, there are 4 words"
sed -i 's/built /built here /' package/words/main.c
is "$(built)" "words example.lua
hello, there are 5 words"
[ $wrong = 0 ] && echo "buildsyspp: all right"
