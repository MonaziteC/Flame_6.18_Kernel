# Sensors / GNSS bring-up acceptance (internal engineering)

Baseline: d3a2606143a78fd0adade39747da7fc7f22304b2, ACK
3dd93d5f1d922d5aa97103f2322c46b724c62e17, existing verified vendor.
Additional source audit: develop 12b38d6 (v29r8).
This is an observation-only runbook, not a claim that a HAL has been fixed.

## Why isolate this path

The baseline requests CONFIG_QCOM_FASTRPC, CONFIG_QCOM_SMP2P,
CONFIG_RPMSG_QCOM_GLINK_SMEM, CONFIG_QCOM_Q6V5_PAS, and CONFIG_QRTR;
the SLPI DTS override names slpi.mdt. ACK's SDSP GLINK child already names the
FastRPC channel and defines the normal compute-context devices. Merely
enabling another Kconfig symbol or observing remoteproc running cannot
establish that Android's sensor or GNSS HAL is working.

Develop 12b38d6 retains 0017 and its SLPI/FastRPC device-tree changes.
Compared with r7, it removes the experimental Venus patch, disables Venus
and removes the global SMMU experiment. That does not demonstrate the
retained 0017 is safe or works: it changes DMA and secure memory-sharing
boundaries. This audit does not add, extend, endorse, or test those
changes; no new permission grants or memory access changes are proposed.
The MMIO correction alone is not a sensor fix: ACK's PAS driver maps its
existing firmware carveout rather than that register resource at probe.
The legacy pack.sh SLPI assertions also differ from the board DTS
enablement. Inspect actual booted DTB and state, without weakening gates
or guessing addresses.

## Public Pixel 4 references (not the installed vendor)

The [PixelOS local manifest](https://github.com/its-hecker/Pixelos-localmanifest/blob/main/floral.xml)
pins the shared Coral/Flame device tree to 86de5f048b6f1a3ba3ef723aee2b9446dd872601.
Its [Flame product](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f048b6f1a3ba3ef723aee2b9446dd872601/flame/device.mk)
sets the CHRE transport to the Flame SDSP IPC library. The
[common device makefile](https://github.com/its-hecker/pixelos_android_device_google_coral/blob/86de5f048b6f1a3ba3ef723aee2b9446dd872601/device-common.mk#L156-L171)
selects the CHRE MSM daemon, loads it into the sensor process, and
includes the generic Context Hub service. It also specifies Sensors
HIDL 2.0 Multi-HAL and QTI GNSS HIDL 2.1 plus location, batching and
geofencing libraries. Older official
[AOSP Coral device configuration](https://android.googlesource.com/device/google/coral/+/refs/tags/android-platform-15.0.0_r22/device.mk)
independently corroborates these HAL choices. Take the actual service
versions from the installed vendor, not the shared reference alone.

| Layer | Public text reference identifies | Read-only comparison |
|---|---|---|
| Sensors | Multi-HAL 2.0 service, sensor sub-HAL list in vendor/etc/sensors/hals.conf, vendor sensor configuration files | HIDL instance, real enumeration, loader/service errors |
| GNSS | QTI 2.1 implementation + service, vendor/etc/gps.conf, location libraries | HIDL IGnss/default, gnss_service state and live GNSS fix |
| CHRE / Context Hub | chre_daemon_msm + generic Context Hub HAL, libsdsprpc transport for Flame | daemon state, AIDL IContextHub/default where present, real client function |
| SDSP | sscrpcd, sensors.qti, libssc, sensor sub-HAL, SDSP IPC library, installed slpi.mdt and companion files | process status, normal linker/probe errors and firmware-version property |

The official [SM8150 GNSS service declaration and manifest](https://android.googlesource.com/platform/hardware/qcom/sm8150/gps/+/refs/heads/main/android/2.1/)
identify the executable under vendor/bin/hw and init service gnss_service,
with HIDL 1.1 and 2.1 interfaces. The public
[AOSP generic Context Hub implementation](https://android.googlesource.com/platform/system/chre/+/refs/heads/main/host/hal_generic/aidl/)
uses an AIDL manifest and a vendor.contexthub-default init service;
its current interface version is a reference, not proof that the user's
ROM supplies that version. A service manifest can be installed as a
fragment, so absence from the top-level XML is not absence of the HAL.

A useful init naming distinction from [AOSP Coral init](https://android.googlesource.com/device/google/coral/+/refs/tags/android-platform-15.0.0_r22/init.hardware.rc):
the sscrpcd executable is registered as vendor.lowi; filtering only the
process name in init properties misses it. The init-sensors-sh one-shot
reports firmware-version metadata; an exited service is expected after
successful completion. The
[script](https://android.googlesource.com/device/google/coral/+/refs/tags/android-platform-15.0.0_r22/init.sensors.sh)
reads the existing firmware version and publishes
vendor.sys.slpi.firmware.version. Do not run the script manually or
modify that property. The public device init also expects sensor
calibration/registry resources under persist, whereas the engineering
boot protects physical persist. Missing calibration/registry material
is an independent hypothesis; do not mount, copy, alter, fabricate or
relax protection of calibration/persist data to test it.

The public [Flame vendor build metadata](https://github.com/Nahida-Prjkt/proprietary_vendor_google_flame/blob/lineage-24.0/Android.bp)
contains build-declared architectures/dependencies, not verified ELF
headers from the user's installed image:

- sscrpcd and sensors.qti are ARM64 prebuilts.
- libsdsprpc is declared for ARM and ARM64; its dependencies include
  the QTI DSP interface, HIDL and legacy ION libraries.
- sensors.ssc is declared for both architectures and includes SSC,
  Protobuf, sensor RPC and Android Sensors interface dependencies.
- libssc includes QMI client dependencies; libssc_default_listener
  includes the SDSP IPC library. Therefore ordinary QRTR/QMI/SSC
  enumeration and HAL loading need to be checked alongside FastRPC.
- The [Flame vendor file list](https://github.com/Nahida-Prjkt/proprietary_vendor_google_flame/blob/lineage-24.0/flame-vendor.mk)
  confirms hals.conf, sensor configuration files and the SLPI firmware
  filename family. File presence in the reference does not prove
  presence, integrity, or compatibility in vendor_618_v29r5.img.

The vendor reference is a branch-level snapshot, not an exact image
match. No vendor image, proprietary executable, or firmware was
downloaded or extracted; no DT_NEEDED or runtime ABI results from the
user's installed image are asserted. A missing library or ABI error
should be diagnosed as a vendor compatibility issue, not worked around
by changing permissions or synthesizing hardware interfaces.

## Capture normal-boot evidence

After booting the ordinary RAM kit on the owner's test Pixel 4, use the
existing, authorized ADB connection. Do not run privileged ADB, change
permissions or security policy, issue raw device I/O, or write sysfs.
If an observation is denied, record it as unavailable. Do not create
device-node aliases to work around a denial.

Windows PowerShell from platform-tools (select the test-device serial):

    .\adb.exe devices
    $serial = Read-Host 'Test Pixel 4 serial'
    .\adb.exe -s $serial shell getprop sys.boot_completed
    .\adb.exe -s $serial shell getenforce
    .\adb.exe -s $serial shell 'for r in /sys/class/remoteproc/remoteproc*; do echo $r; cat $r/name $r/state; done'
    .\adb.exe -s $serial shell 'ls -l /dev/fastrpc-*'
    .\adb.exe -s $serial shell getprop init.svc.vendor.lowi
    .\adb.exe -s $serial shell getprop vendor.sys.slpi.firmware.version
    .\adb.exe -s $serial shell getprop | Select-String 'init\.svc\..*(sscrpc|sensor|gnss|chre|contexthub|lowi|qrtr)'
    .\adb.exe -s $serial shell lshal | Select-String 'sensor|gnss|contexthub'
    .\adb.exe -s $serial shell service list | Select-String 'sensor|gnss|contexthub|location'
    .\adb.exe -s $serial shell dumpsys sensorservice

Record the output locally. A listed process/service or node is an
enumeration milestone, not a working data path. HIDL services may not
appear in the AIDL service list; absence alone is inconclusive. If needed,
inspect the existing local logcat buffer for startup errors:

    .\adb.exe -s $serial logcat -b all -d -t 4000 -v threadtime |
      Select-String 'sscrpcd|fastrpc|sensorservice|sensors HAL|gnss|contexthub|remoteproc|chre'

Keep the full output on your computer. Share only relevant, redacted
service names and failure excerpts; remove device identifiers, package
names unrelated to this test, and location coordinates.

## Separate the acceptance results

1. Confirm Android reaches desktop and remains responsive, Enforcing is
   unchanged, and expected remoteprocessors remain running. Repeat
   after one normal suspend/resume. A failed or unobservable stage
   is not a pass.
2. **Sensors:** in a normal Android sensor test app already available
   on the device, confirm accelerometer and gyroscope are enumerated
   and their samples change when the phone is moved; stop and restart
   the app and check continuity. Test other exposed sensors separately.
   A service name, zero-valued samples, or SLPI running is insufficient.
3. **GNSS:** with normal app location consent and the owner's device
   outdoors, use an existing GPS test app to confirm a live GNSS fix
   with satellites used and updated timestamps. Do not treat a cached
   or network location as GNSS success. Report only fix/no fix,
   time-to-fix and satellite count, not coordinates.
4. **Context Hub/Active Edge prerequisite:** CHRE daemon and Context Hub
   enumeration are independent prerequisites for the vendor gesture
   stack. Record them alongside sensors; neither proves a squeeze gesture
   works. Actual Active Edge is separately accepted by its feature owner.
5. Retest the established desktop/display, touch, Wi-Fi, NFC, Bluetooth,
   charging, modem and security behavior without weakening any protection.
   A compile check or QEMU boot is not real HAL or GNSS validation.

## Interpret the first failing stage

- SLPI not running: isolate the normal signed firmware probe/boot failure.
- SLPI running, FastRPC not enumerated: investigate ordinary GLINK/rpmsg
  matching and normal driver probe logs first.
- FastRPC enumerated but HAL not present/running: compare the existing
  stock vendor ABI and service declarations, including the actual
  device node the service expects. Retain its authorized permission
  and SELinux domain; a denied call is not grounds to weaken either.
- HAL present but samples invalid: investigate protocol/firmware
  compatibility and the first normal failing request; do not infer
  the cause from DMA address size.
- Sensors work but GNSS does not: treat GNSS as an independent
  prerequisite investigation of the existing modem/location service
  chain and report it separately.

Current result: public references and local source audit only; no
on-device trace or live fix was available. Neither r5 nor r8 actual
HAL registration, loader ABI, sensor samples or GNSS fix are verified. No kernel, security, deployment, or partition changes were
made by this acceptance runbook.
