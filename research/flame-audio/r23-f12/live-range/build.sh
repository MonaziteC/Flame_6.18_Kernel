#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
mkdir -p stubs
target=(clang --target=aarch64-linux-android35 -fuse-ld=lld -nostdlib -fno-stack-protector -Wl,-z,max-page-size=16384)
echo 'void __libc_init(void){} int printf(const char *p,...){return 0;}' | "${target[@]}" -shared -fPIC -Wl,-soname,libc.so -x c - -o stubs/libc.so
echo 'void dlopen(void){} void dlsym(void){} void dlerror(void){}' | "${target[@]}" -shared -fPIC -Wl,-soname,libdl.so -x c - -o stubs/libdl.so
"${target[@]}" -Os -fPIE -pie -Wall -Werror -Wl,-z,now,-z,relro,--no-undefined -Wl,--dynamic-linker=/system/bin/linker64 range.c -Lstubs -lc -ldl -o flame-range
