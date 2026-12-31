# Flame R10 actual SLPI generation / sensor-HAL recovery candidate

**Status:** source, isolated ARM64 compile, host fixtures and static cross-review only. This is neither a hardware acceptance result nor an instruction to flash or force an SSR. Stock R7/R9 first sensor release and native transport library are retained. Android framework, physical persist, calibration, audio and camera are not modified by this component.

## Evidence and boundary

R9 real device log showed stock `libash` watchdog abort followed by stock `SensorService` abort on a changed handle set. The watchdog implementation requests a QMI ASH crash, waits and aborts; the log establishes the watchdog/abort, not whether SLPI actually reset. A later guarded test observed listener registration absent. The original AP listener was authorized only during initial HAL release, yet the stock multihal could auto-restart after watchdog death. Consequently a genuine new SLPI generation could be served by stale AP state or an incomplete catalog. This candidate fixes that **demonstrated recovery gap**, not every possible cause of the watchdog. R10 includes independent QRTR behavior and stock catalog work that require separate review.

1. `0001` adds only the actual core crash count at `/sys/devices/platform/soc/5c00000.remoteproc/flame_slpi_crash_count`: a read-only 0444 kernel show attribute on exactly the supported Google Pixel 4, floral SM8150 physical SLPI PAS resource. It does not initiate recovery, write hardware, change recovery settings or create a counter. The remoteproc core already increments `crash_cnt`. Existing manual boot settings remain unchanged. Exact existing SELinux read-state type is reused by one new `genfscon`; no AV permission is added. The existing type also has historical vendor-init permissions, but this new kernel attribute has **no store**.
2. `0002` adds a cold listener epoch snapshot, optional on normal boot, and one exact next-generation AP attach. Original native DSP invocation, method-0 registration and actual eventfd check are retained. An init-only latch plus gate-authorized epoch/phase prevents stale/extra attachment. The attempt latch precedes opening the native handle. The actual listener epoch is published before its existing registered ACK. Old same-epoch running listeners are not restarted.
3. `0003` preserves the original R7 cold gate/wait/deadline path; cold epoch is optional and cannot withhold its genuine first release. The initial snapshot does not itself arm runtime recovery: the original successful waiter must verify actual registration and genuine SUIDs, then confirm that the same physical epoch still matches both recorded values. A crash during initial registration or a waiter failure therefore cannot mis-tag a potentially current listener. The separate runtime gate starts only after `sys.boot_completed=1`, initial HAL release/running observed, actual HAL stopped and init attempt latched. It verifies SLPI running, exact native device metadata, unique real SSC QRTR endpoint and actual crash count before and after lookups. For the immediate next physical epoch only, retire the known-stale AP listener if alive and wait until stopped; authorize a single real native registration and real eventfd. Same generation with an unregistered/stopped listener, unknown baseline, nonconsecutive epochs or wrap is refused. Runtime proof then requires the independent read-only actual RAM mandatory DB + SSC SUID + VSC transport inventory, same physical epoch/endpoint/live listener rechecked. Total deadline 70 s and process alarm 73 s. No fabricated sensor data and no writes to persist or remoteproc.
4. `0004` makes the stock multihal oneshot while preserving normal `first_hal_released=1` enable. A single late boot-completed recovery attempt is possible if the previously running service is stopped (even if the death happened before boot completion). Init latches before actions and starts one stock multihal only when a fresh gate `ready` was published and the recovery gate is stopped; the stopped property does **not** report its exit code. No retry loop, no forced hardware reset, no second HAL auto-restart. If any proof fails or times out, HAL is deliberately left stopped; do not regard this as healthy. The recovery gate logs phase and failure stage. All new properties are nonpersist and use existing exact authority types; no global service changes.

The matching independent inventory module must use real stock-created dedicated tmpfs catalog `/mnt/vendor/flame-sensor-db/sensors_list.txt`; absent permission/file/actual VSC response is failure. Its transport inventory check is **not** equivalent to Android's full 37-sensor descriptor and handle equality; stock Android's own reconnect guard is retained. No synthetic DB, aliases, fake sensor values or deliberate disabling to make the test pass.

## Source-only integration

Apply patches against exact pinned independent bases (not an already modified tree). `0001` against the R9 ACK `drivers/remoteproc/qcom_q6v5_pas.c`; `0002` against the R6/R9 native AP listener source named `listener.c`; `0003` against the R7 gate source named `flame_ssc_gate.c`; `0004` against the exact R9 vendor RC tree. Place `flame_ssc_recovery_contract.h` on both C compile include paths, `recovery_gate.inc` on the gate include path. Append `recovery-property_contexts.add` and `recovery-epoch.cil` exactly once to respective R9 vendor contexts/CIL, together with the independently reviewed A3 catalog fragments (dedicated RAM catalog and typed narrow access). Keep existing inode metadata/EA for all five vendor replacement paths and merged CIL/context paths; no new image paths from this component. Source pins below, SHA256SUMS covers this directory's portable source files only.

Pinned base listener C SHA256 `d6dfc7ac1c37e7a849d1cb9b7704d9d059ffe63f482909a6bd2dd078def2339b`; base R7 gate C `468b2c5cfbf6a740c1ac8fafc3f87152cfe438abf533cf52a42859f8932887e4`; final independent inventory probe C `aab600e570a91bc591eef4aefa1ee48b05b5d309e9a3c7d649cec3e78ac60f92`, header `6543ff359841d225c9ca9adba661c4a946c034506f6dc18cda8165eeec39e2a1`. Base start.S, sensor gate headers and existing transport ABI remain original. Obtain all vendor objects from the authorized project tree, not this source archive.

Example isolated builds, with explicit environment variables and caller-provided original source/dependency directories:

```sh
# $NDK, $R7_GATE, $INVENTORY_SRC, $LISTENER_ORIGINAL, $TRANSPORT_LIBDIR, $OUT
# $OUT is a fresh caller-owned empty directory; patches are in the working directory.
CC="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang"
cp "$LISTENER_ORIGINAL/listener.c" "$OUT/listener.c"
cp "$R7_GATE/flame_ssc_gate.c" "$OUT/flame_ssc_gate.c"
patch -d "$OUT" -p1 < 0002-flame-listener-recovery-guard.patch
patch -d "$OUT" -p1 < 0003-flame-gate-runtime-recovery.patch
# Use the independent inventory module's own verified compile instructions to create $OUT/inventory_probe.o.
"$CC" -Oz -fPIE -pie -nostdlib -ffreestanding -Wall -Werror \
  -fstack-protector-strong -mbranch-protection=standard -I. \
  "$LISTENER_ORIGINAL/start.S" "$OUT/listener.c" -L"$TRANSPORT_LIBDIR" \
  -lflame_chre_sdsp -llog -lc -Wl,-s,-z,now,-z,relro,-z,noexecstack,--build-id=sha1 \
  -o "$OUT/flame_sscrpcd"
"$CC" -std=gnu11 -Oz -Wall -Werror -fPIE -pie \
  -Wl,-z,relro,-z,now,-z,max-page-size=4096 -Wl,--build-id=sha1 -s \
  -I. -I"$R7_GATE" -I"$INVENTORY_SRC" "$OUT/flame_ssc_gate.c" \
  "$OUT/inventory_probe.o" -llog -o "$OUT/flame_ssc_gate"
```

Kernel patch compile in matching ACK configuration/toolchain; the complete independently built boot image and actual postboot verification are required. Avoid mixing kernel modules from other builds.

## Verification

- Matching R9 clang19 kernel target object compiled with warnings fatal; AArch64 relocatable object. Source scope is one driver file. Static read-only epoch and actual board/physical-resource scope independently reviewed.
- NDK r28c Android34 listener and gate compile with `-Wall -Werror`. Both ARM64 ELF PIE, native dependencies only. Gate BIND_NOW/RELRO, original transport library unchanged. Independent A3 inventory object pinned and linked; no simulation called on phone.
- Host test compiles actual runtime include with mocks; model success cases are not hardware evidence. All fourteen route/terminal/race cases plus canonical epoch, optional cold snapshot and postregistration current-epoch confirmation (including startup crash and missing-ACK refusal) pass. Original R7 cold gate fixture suite also passes.

```sh
# Source test only; exact A3 inventory header needed.
cc -std=gnu11 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I. -I"$INVENTORY_SRC" test_recovery.c -o "$OUT/test_recovery"
ASAN_OPTIONS=detect_leaks=0 "$OUT/test_recovery"
# R7 original cold fixture, against the patched source.
cc -std=gnu11 -O2 -Wall -Wextra -Werror -DHOST_TEST \
  -I. -I"$R7_GATE" "$OUT/flame_ssc_gate.c" -o "$OUT/cold_gate_host"
"$OUT/cold_gate_host"
```

All phase/epoch properties are evidence, not success alone. Device acceptance needs the actual new kernel epoch read, remoteproc state, fresh same-generation listener/process, SSC registry/mandatory discovery plus VSC descriptors, unchanged actual Android complete sensor fingerprint and valid repeated physical samples (including light/proximity), no watchdog/zygote loop and existing audio/camera safety checks. A live unchanged kernel boot must not require deliberate SSR to pass. If a natural crash happens and any physical/protocol proof or stable Android membership fails, report failure without bypassing and revert to the independently verified stable baseline using its original authorized release process. Do not modify system, calibration or physical persist to attempt recovery. Do not publish device logs or binaries with this source-only set.
