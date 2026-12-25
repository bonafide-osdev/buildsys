#!/bin/sh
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
cp f1 f3 && mv f3 f4 && cmp f1 f4 || fail cp
mkdir -p d1/d2 && touch d1/d2/x && same find "$(find d1 -type f)" d1/d2/x
same awk "$(awk '{ n += NF } END { print n }' f1)" 4
same glob "$(echo f*)" "f1 f2 f4"
echo 'read a b; echo "$b"' > s1 && same read "$(echo 1 2 3 | sh s1)" "2 3"
sleep 1 & wait $! || fail wait
trap 'echo bye > f5' EXIT
seq 1 20000 > big; same big "$(cat big | md5sum | cut -c1-8)" "$(md5sum < big | cut -c1-8)"
same lines "$(wc -l < big | tr -d ' ')" 20000
x=$(cat big); same large ${#x} 108893
tar cf t.tar f1 f2 && mkdir t && tar xf t.tar -C t && cmp t/f1 f1 || fail tar
gzip -c big > big.gz && gunzip -c big.gz | cmp - big || fail gzip
rm -r d1 t && [ ! -e d1 ] || fail rm
[ "$wrong" ] || echo "scripts: all right"
