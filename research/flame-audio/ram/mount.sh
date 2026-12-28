#!/usr/bin/env bash
set -euo pipefail
curl -fsSL --retry 3 https://raw.githubusercontent.com/B-Con/crypto-algorithms/master/sha256.c -o sha256.c
curl -fsSL --retry 3 https://raw.githubusercontent.com/B-Con/crypto-algorithms/master/sha256.h -o sha256.h
echo '4cbc93d30c28cee2a056d6f52cbce6e66ff9450f1d712ee4f59761b9b4486fad  sha256.c
a946e621775fd8251624e77d19f25407c4b6074ab780027e5797b77c7acf79b5  sha256.h' | sha256sum -c -
for url in https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.gz https://zlib.net/fossils/zlib-1.3.1.tar.gz https://sources.buildroot.net/zlib/zlib-1.3.1.tar.gz; do
  if curl -fsSL --retry 2 "$url" -o z.tgz && echo '9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23  z.tgz' | sha256sum -c -; then break; fi
done
echo '9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23  z.tgz' | sha256sum -c -
mkdir ziplib
tar -xzf z.tgz --strip-components=1 -C ziplib
(cd ziplib && CC="aarch64-linux-gnu-gcc --sysroot=$D/.." AR=aarch64-linux-gnu-ar ./configure --static && make -j4 libz.a)
aarch64-linux-gnu-gcc --sysroot="$D/.." -I. -Os -Wall -Wextra -Werror -static -s probe/lp.c sha256.c -Iziplib ziplib/libz.a -o ../mount-android
