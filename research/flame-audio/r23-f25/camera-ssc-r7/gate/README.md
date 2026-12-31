# Flame R7 early SSC gate — preserve R6 discovery

R6 on-device evidence: the three observed registry/default accel/default gyro SUIDs are ready and finish_stop_service was published. The waiter starts at boot elapsed 50.707 s, genuine MultiHAL starts 51.631 s. The application-facing stock path returned timestamped samples for six raw physical sensor types in both independent windows. The additional experimental direct QMI sample probe failed both streams before accepting any sample (wire/0). Its failure is not an Android sensor failure. No need to repeat that diagnostic before every HAL initialization.

This directory contains the **only** change to the gate: remove raw_window() and its call; update only the log sentence explaining the new discovery-only behavior. The return value previously depended solely on SUID discovery and is unchanged. The boot, policy, QRTR uniqueness checks, three independent SUID observations (including true APSS/WAKEUP=0), callback/liveness gates, nonpersistent suid_observed/finish_stop_service, 18 s bound and independent 50 s deadline remain byte-for-byte identical in source. All headers compare byte-identically with the R6 source. No pre-HAL stream config, disable request, extra sockets, sample injection or writes to old ssc_accel/ssc_gyro keys are sent. Keep the property map and sensor SELinux/seeding/listener unchanged; absent old diagnostic properties are **not run**, not a failed actual sensor. No R6 firmware, vendor image, calibration, user data, or kernel file is modified.

## Build and verify offline

Use a Linux host with Android NDK r28c and GCC/Python3. Run from this directory:
    ANDROID_NDK_HOME=/path/to/android-ndk-r28c sh build.sh
    python3 verify.py
    cc -DHOST_TEST -Wall -Wextra -Werror -O1 flame_ssc_gate.c -o gate-host
    ./gate-host

R6-reference/ is the original source+wire fixture copy; run python3 r6-reference/verify.py and analogous HOST_TEST against it to verify the historical baseline, not the new binary. Both sets are purely offline mocked wire/control-flow tests. R7 fixture directly exercises the real gate watcher body and parser, requires exactly 3 independently encoded SUID requests, exactly 3 closes, no other request, and only suid_observed publication. Seven new discovery cases (multiple registry UIDs, identical duplicate default, optional discovery-complete, batched updates, wrong ACK transaction, wrong report SUID and wrong report client) replace the removed stream cases. Both gate and deadline orchestration source are unchanged. Unchanged original host checks are exercised for each generation.

## Integrate

R6 final vendor SHA256 4453e85cd399020db6395be6e7e5cbe4f3790299f0de2a72adcb16576b908cfa, gate 21080 bytes SHA e1f2d027e0fc6cb899c97fe21dda8adf73a35b880e8a0577d893512f42ccbbbe, inode 3279 root:shell 0755. Do not use the earlier 98bf25... candidate with a6b5... gate. New binary 19096 bytes SHA 7f2d23d2aeb1fb492e4f503d112a9e04af1ddaadf70015090db718f026a38880. If preserving R6 inode size, zero-padded to 21080 SHA d6cc1dfdb66fcc189a73767a13bc4e67d6ce36a85fb6c7558943f26daaf86f27; preserve original label and DAC.

Android ARM64 PIE, Bionic /system/bin/linker64, NEEDED liblog/libdl/libc, RELRO/NX. R6 headers, source reference and old fixture retained for reproducibility. Only top-level flame_ssc_gate is installable. Logs are offline test outputs, not R7 device evidence. No phone was accessed. No need to rerun the R6 hardware test.
