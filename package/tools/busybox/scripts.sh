#!/bin/sh
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
# Things that scripts do on another system, tried on BFOS (see scripts/tools.py)
fail() { echo "WRONG: $*"; wrong=yes; }
same() { [ "$2" = "$3" ] || fail "$1: '$2' isn't '$3'"; }
unexported="a b"
same loop "$(for i in 1 2 3; do echo $i; done | wc -l | tr -d ' ')" 3
same subshell "$(cd /tools; pwd)" /tools
same variable "$(echo "$unexported" | sed 's/ /-/')" a-b
twice() { echo $(($1 * 2)); }
same function "$(twice 21)" 42
same function-in-pipe "$(twice 4 | cat)" 8
same nested "$(echo $(echo $(echo deep)))" deep
same backquotes "`echo old | tr a-z A-Z`" OLD
same arguments "$#:$1:$2" "2:one:two words"
case $0 in *scripts.sh) ;; *) fail "its name is $0";; esac
cd /mem || fail cd
(exit 7); same status $? 7
false || same or $? 1
cat > f1 <<EOF
line one
two $((1 + 1))
EOF
same heredoc "$(tail -n 1 f1)" "two 2"
{ echo out; echo err >&2; } > f2 2>&1
same both "$(cat f2 | tr '\n' ,)" out,err,
same backquotes "$( (echo "a `echo b` `echo \`echo c\``") )" "a b c"
document() { cat <<EOF
$1, "`echo two`"
	three
EOF
}
same document "$( (document one) | tr '\n' /)" 'one, "two"/	three/'
same "grep a\\|b" "$(printf 'one\ntwo\nthree\n' | grep 'x\|two\|r\+e' | tr '\n' ,)" two,three,
# a program has every byte in it, and configure looks for words in them
same "grep a program" "$(grep -l dspmsg /tools/bin/busybox; grep -l BusyBox /tools/bin/busybox)" /tools/bin/busybox
same "sed c\\?" "$(echo 'cab ab' | sed 's/\<c\?a\(b\|c\)/_\1/g')" "_b _b"
same "variables after cd" "$(KEEP=this sh -c 'cd /; cd /mem; sh -c "echo \$KEEP"')" this
same "a shell from /bin" "$(/bin/sh -c 'echo $1' x y)" y
n=5; exec 5> to; echo to five >&$n; n=-; exec 5>&$n
exec 7< to; same "another's stdin" "$(cat <&7)" "to five"; exec 7<&0 < to 6>&1
same "after 7<&0" "$(cat)" "to five"; exec 0<&7 7<&- 6>&-
same "redirect to \$n" "$(cat to)" "to five"
cp f1 f3 && mv f3 f4 && cmp f1 f4 || fail cp
mkdir -p d1/d2 && touch d1/d2/x && same find "$(find d1 -type f)" d1/d2/x
same awk "$(awk '{ n += NF } END { print n }' f1)" 4
same glob "$(echo f*)" "f1 f2 f4"
echo 'read a b; echo "$b"' > s1 && same read "$(echo 1 2 3 | sh s1)" "2 3"
# another program takes the shell's place, and then another takes that one's
echo 'exec 4< f1 > e1; exec env WAS=$$ sh s3' > s2; echo '[ "$WAS" = $$ ] && head -n 1 <&4 && exec tail -n 1 f1' > s3
sh s2 && same exec "$(cat e1 | tr '\n' ,)" "line one,two 2," || fail "exec's status"
# (what it had started is still going then)
echo '(sleep 1; echo late > e2) & exec env WAS=$$ sh s4' > s2; echo '[ "$WAS" = $$ ] && [ ! -e e2 ] && sleep 3 && cat e2' > s4
same "exec with a job" "$(sh s2)" late
sh -c 'exec none' 2> f2; same "exec of nothing" $? 127
sleep 1 & wait $! || fail wait
trap 'echo bye > f5' EXIT
seq 1 20000 > big; same big "$(cat big | md5sum | cut -c1-8)" "$(md5sum < big | cut -c1-8)"
same lines "$(wc -l < big | tr -d ' ')" 20000
x=$(cat big); same large ${#x} 108893
tar cf t.tar f1 f2 && mkdir t && tar xf t.tar -C t && cmp t/f1 f1 || fail tar
gzip -c t.tar > t.tgz && mkdir t3 && tar xf t.tgz -C t3 && cmp t3/f2 f2 || fail "tar with gzip"
gzip -c big > big.gz && gunzip -c big.gz | cmp - big || fail gzip
ln -s d1/d2 link && same "a link" "$(readlink link)" d1/d2 && [ -L link ] && [ -d link ] && [ -f link/x ] || fail "ln -s"
same "ls -l" "$(ls -l link | sed 's/.* link/link/')" "link -> d1/d2"
same "cd to a link" "$( (cd link && pwd -P); cd link/.. && ls)" "/mem/d1/d2
d2"
ln -s nowhere broken && [ -L broken ] && [ ! -e broken ] || fail "a broken link"
ln -s :tools:/bin tools && same "to another disk" "$(ls tools/busybox)" tools/busybox
ln -sf f1 broken && cmp broken f1 || fail "ln -sf"
mkdir t2 && tar cf l.tar link broken && tar xf l.tar -C t2 && same "links in a tar" "$(readlink t2/link; readlink t2/broken)" "d1/d2
f1" || fail "tar with links"
cp -a link link2 && same "cp -a" "$(readlink link2)" d1/d2 && mv link2 link3 && same "mv" "$(readlink link3)" d1/d2 || fail "cp -a"
rm -r link link3 tools broken t2 && [ -f d1/d2/x ] && cmp f1 t/f1 || fail "rm of links"
rm -r d1 t && [ ! -e d1 ] || fail rm
mkdir many && for i in 1 2 3 4 5; do for j in 1 2 3 4 5 6 7 8 9; do echo > many/$i$j; done; done
rm -r many && [ ! -e many ] || fail "rm of many"
[ "$wrong" ] || echo "scripts: all right"
