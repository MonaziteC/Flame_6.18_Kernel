set -eu
. ../env.sh
SYS=$(echo ../rebuild/android-ndk*/toolchains/llvm/prebuilt/linux-*/sysroot)
# Link-only ABI surface from the verified R2 program. Never package the stub.
llvm-nm -D --undefined-only orig/seed |awk '/@LIBC$/{split($2,x,"@");print x[1]}' |sort -u >allowed
echo geteuid >>allowed
awk '$1!="stderr"{print ".text\n.global "$1"\n.type "$1",%function\n"$1": ret"}' allowed > imports.S
printf '.data\n.global stderr\n.type stderr,%%object\n.size stderr,8\nstderr: .quad 0\n' >>imports.S
echo 'LIBC { global: *; };' >map.ver
clang --target=aarch64-linux-android35 -c imports.S -o imports.o
ld.lld -shared -soname libc.so --version-script=map.ver imports.o -o stub.so
clang --target=aarch64-linux-android35 --sysroot="$SYS" -O2 -Wall -Werror -Wextra -fPIE  -fvisibility=hidden -c seed.c -o seed.o
clang --target=aarch64-linux-android35 -c entry.S -o entry.o
ld.lld -pie -s -z relro -z now -z noexecstack -z max-page-size=16384 --dynamic-linker=/system/bin/linker64 --hash-style=both --build-id=sha1 entry.o seed.o stub.so -o seed
llvm-readelf -d seed|grep NEEDED
ls -l seed

