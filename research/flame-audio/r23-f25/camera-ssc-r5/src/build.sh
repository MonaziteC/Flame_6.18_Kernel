#!/bin/bash
set -eu
cc(){ clang --target=aarch64-linux-android31 -nostdlib -ffreestanding -Oz -fPIE -mbranch-protection=standard -fstack-protector-strong "$@"; }
stub(){ local soname=$1; shift; for sym in "$@";do echo "void $sym(void){}";done|cc -fno-builtin -shared -Wl,-soname,$soname -x c - -o "$soname"; }
stub libc.so __libc_init __stack_chk_fail __system_property_get __system_property_set __errno strcmp snprintf getuid geteuid getgid getegid alarm readlink fcntl eventfd_read poll sigprocmask signal printf clock_gettime memset
stub liblog.so __android_log_print
cc -Wall -Werror -pie -Wl,-z,now,-z,relro,-z,max-page-size=4096,--dynamic-linker=/system/bin/linker64,-s src/start.S src/listener.c ./sdsp ./liblog.so ./libc.so -o listener
stub libandroid.so ALooper_prepare ASensorManager_getInstanceForPackage ASensorManager_createEventQueue ASensorManager_getDefaultSensor ALooper_pollOnce ASensorEventQueue_enableSensor ASensorEventQueue_disableSensor ASensorEventQueue_setEventRate ASensorManager_destroyEventQueue ASensor_getMinDelay ASensorEventQueue_getEvents
cc -Wall -Werror -pie -Wl,-z,now,-z,relro,-z,max-page-size=4096,--dynamic-linker=/system/bin/linker64,-s src/start.S src/motion.c ./libandroid.so ./libc.so -o motion
