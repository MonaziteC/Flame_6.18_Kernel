#!/usr/bin/env bash
set -euo pipefail
test "$#" = 2 && test ! -e "$2" || exit 2
echo "c4cb403bc069c2045417745c258f04fff42b7db9281a4abae448f2a83ab774f0  $1" | sha256sum -c -
p=/soc@0/remoteproc@17300000/glink-edge/apr/service@4/dais
test "$(fdtget -tx "$1" "$p/dai@38" reg)" = 38
cp "$1" "$2"
fdtput -c "$2" "$p/dai@39"
fdtput -tx "$2" "$p/dai@39" reg 39
for k in sync-mode sync-src data-out invert-sync data-delay data-align; do
 v=$(fdtget -tx "$1" "$p/dai@38" "qcom,tdm-$k")
 fdtput -tx "$2" "$p/dai@39" "qcom,tdm-$k" "$v"
done
test "$(fdtget -tx "$2" "$p/dai@39" reg)" = 39
diff -u <(dtc -q -s -I dtb -O dts "$1") <(dtc -q -s -I dtb -O dts "$2" | sed '/dai@39 {/,/};/d' | sed '/^$/d') -B
