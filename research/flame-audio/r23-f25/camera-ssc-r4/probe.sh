set -eu
. ../env.sh
SYS=$(echo ../rebuild/android-ndk*/toolchains/llvm/prebuilt/linux-*/sysroot)
clang --target=aarch64-linux-android35 --sysroot="$SYS" -O2 -Wall -Werror -fPIE -c probe.c -o probe.o
for lib in android c; do
 if [ "$lib" = android ]; then filter='^A'; else filter='^[a-z_]'; fi
 llvm-nm -u probe.o entry.o|awk '$1=="U"{print $2}'|grep -E "$filter"|sort -u |awk '{print ".text\n.global "$1"\n.type "$1",%function\n"$1": ret"}' >p.S
 clang --target=aarch64-linux-android35 -c p.S -o p.o
 ld.lld -shared -soname lib$lib.so p.o -o link-$lib.so
done
ld.lld -pie -s -z relro -z now -z noexecstack -z max-page-size=16384 --dynamic-linker=/system/bin/linker64 --hash-style=both --build-id=sha1 entry.o probe.o link-android.so link-c.so -o motion
llvm-nm -D motion
