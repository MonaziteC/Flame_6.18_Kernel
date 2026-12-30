# Flame protected TDM group ordering experiment

Source overlay for the R23-F18 integrated audio tree. No phone acceptance, image or vendor update. Use the build sequence from ../r23-f18/README.md. This research directory is separate from the default image builder.

## Evidence and hypothesis

An Enforcing Pixel 4 boot with kernel build number 20 showed stage 1, RX, ACDB 513, packet size 64, zero SET acknowledgements, NACK 2 and EINVAL. The same boot had 322 TX group ON acknowledgements, 322 DSP error 2 responses and 322 TX group OFF acknowledgements across the capture. No RX group ON acknowledgement was recorded. F18 prints fewer first_set_error fields than that phone did. The exact phone source cannot be inferred from the ACK banner.

In F18, TX prepare claims TX, sends both ports' SETs, and starts TX. RX group configuration formerly ran only in the subsequent PCM trigger. Thus the first topology command addressed RX before its group existed. This is a testable ordering hypothesis. Earlier playback success with the old order means it cannot be assumed to explain all runs. No observed packet identifies the rejected field. The encoder agrees with the stock V3 layout for the selected IDs before APR routing. Do not infer DSP topology registration from a local byte match.

## Change

Reserve the RX group under the existing machine lock after physical mute verification. Require the current calibrated guard, no existing stream/borrow and genuine group CFG/ON acknowledgments before topology SET. Reuse its cookie at trigger. The service-level group control does not start a port. TX START, live VI checks, RX DEVICE_START, Cirrus health, calibration, media ownership and output gates keep their dependencies. An unstarted group releases through the existing revoke path without fabricated device STOP. An unknown group state retains the claim. A hard NACK is still fatal to this prepare.

## Reproduce offline

Use an isolated integrated ACK checkout at 3dd93d5f1d922d5aa97103f2322c46b724c62e17 with F18 audio changes, and point D to this research directory. Expected inputs by SHA-256 are

    e32698ae0ae2852fd2fe3923585ffa164ec771589a3cf569ac11d5f9d78d5e94  sound/soc/qcom/flame-vi-machine.c
    9b74030cdc067b28d25a9b30e298454844356626b415e36dd2925836903917c4  sound/soc/qcom/qdsp6/q6afe.c

    python3 "$D/test-order.py" . baseline
    git apply --check "$D/rx-before-set.patch"
    git apply "$D/rx-before-set.patch"
    python3 "$D/test-wire.py" .
    python3 "$D/test-order.py" .
    python3 "$D/test-set.py" .
    ASAN_OPTIONS=detect_leaks=0 python3 "$D/../r23-f18/test-f18.py" .

Local ARM64 Kbuild used clang 19.1.7, olddefconfig, BTF, sched_ext and EXT_GROUP_SCHED enabled. Replayed the audio portions of the patches on the local ACK tree. Built sound/soc/qcom/ and sound/soc/codecs/cs35l36.o and performed an ARM64 relocatable link with APR, GLINK and the system heap. This did not build a boot image. Tests compile selected real C functions with stubbed dependencies. The baseline test deliberately models an ungrouped SET rejection. The candidate passed 12 scenarios repeated 100 times, the AFE sender checks, pre-routing V3 byte checks for 513/514/512 and the two F18 host test sections. LeakSanitizer was disabled because of the host tracing environment.

## Decision on hardware

Require RX CFG/ON before RX SET and both topology/common ACKs. If a matched NACK 2 survives confirmed RX group setup, stop treating this order as the cause. Compare the exact running source, loaded DSP topology inventory, registration epoch and port-specific ABI with a successful trace. Do not force unmute, retry bad parameters, disable protection or use a failed write as success. Check actual playback, cold boot, stop/standby, repeated playback, full security and graphics gates separately.
