#!/bin/sh
# What git is for, from the start: try.sh DIR (a new directory)
# shellcheck disable=SC2015 # (wrong is what both are for)
export GIT_CONFIG_NOSYSTEM=1 HOME="$1"
wrong=0
wrong() {
	echo "WRONG: $*"
	wrong=$((wrong + 1))
}
right() {
	"$@" || wrong "$*"
}
is() { # WHAT IT-SHOULD-BE IT-IS
	[ "$2" = "$3" ] || wrong "$1: '$3', and not '$2'"
}

right mkdir "$1"
right git config --global user.name "Somebody"
right git config --global user.email "somebody@example.com"
right git init -q -b main "$1/first"
cd "$1/first" || exit 1
echo one > file
mkdir directory
echo two > directory/other
ln -s file link
right git add .
right git commit -q -m "The first"
right git checkout -q -b branch
echo three >> file
right git commit -q -a -m "On the branch"
right git checkout -q main
is "file on main" "one" "$(cat file)"
echo four > new
right git add new
right git commit -q -m "On main"
right git merge -q -m "Both" branch
is "the merged file" "one three" "$(tr '\n' ' ' < file | sed 's/ $//')"
is "how many commits" 4 "$(git rev-list --count HEAD)"
is "what's changed" "" "$(git status --short)"
echo five >> new
is "what's changed now" " M new" "$(git status --short)"
git diff --quiet HEAD && wrong "there's no difference"
right git checkout -q new
right git gc -q
right git fsck --no-progress

# One of its own, which gets what's new here and sends some back
right git clone -q "$1/first" "$1/second"
cd "$1/second" || exit 1
is "where it came from" "$1/first" "$(git config --local --get remote.origin.url)"
is "the same commit" "$(git -C "$1/first" rev-parse HEAD)" "$(git rev-parse HEAD)"
is "the link" "file" "$(readlink link)"
echo six > "$1/first/six"
right git -C "$1/first" add six
right git -C "$1/first" commit -q -m "After that"
right git tag -a -m "A tag" v1
right git fetch -q origin --tags
right git checkout -q --detach origin/main
is "what it fetched" "six" "$(cat six)"
right git push -q origin HEAD:refs/heads/back v1
is "what was pushed" "$(git rev-parse HEAD)" "$(git -C "$1/first" rev-parse back)"
is "the tag" "v1" "$(git -C "$1/first" tag)"
is "what's in it" "5" "$(git archive v1 | tar t | wc -l | tr -d ' ')"

if [ "$wrong" = 0 ]; then echo "git: all right"; else echo "git: $wrong are WRONG"; exit 1; fi
