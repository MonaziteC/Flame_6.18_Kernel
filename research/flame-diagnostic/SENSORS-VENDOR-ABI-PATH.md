# Sensors and GNSS: vendor ABI decision before any integration

Engineering research baseline eda2fbeb48e0b25a10488ad10010caa8db62f167.
This document reports ordinary interface compatibility, not a functional
kernel or vendor repair.

## Present boundary

The owner's normal boot reached Android with all four remoteprocessors
running, mainline FastRPC devices created, the sensor Multi-HAL and GNSS
HIDL instances registered, but no sensors enumerated. Context Hub
registered without backend hub/nanoapp enumeration. GNSS reception is
not established by registration. This locates the first observed sensor
failure after HAL registration, not the boot of SLPI. The current runtime
error log is incomplete. Historical device-open failures do not
establish the exact current failing call.

Do not add legacy kernel ioctls, alternate device names, permissive
fallbacks, policy changes, memory-sharing changes, guessed firmware
properties, or placeholder vendor scripts. In particular, no further
SCM/SMMU/DMA change is justified by the current data.

## Verified dependencies in public source

A. The local project's `research/flame-integration/vendor_abi.py` names
a pinned upstream Flame vendor reference, commit
8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4. Its
[public build metadata](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/Android.bp)
identifies these relevant edges:

- sensors.ssc: sensor HAL 2.0, SSC protocol/QMI client libraries,
  Protobuf compatibility and private QTI graphics mapper interfaces.
- libssc: QMI client support and SSC protocol.
- libssc_default_listener: libsdsprpc.
- sscrpcd and sensors.qti are ARM64, while sensors.ssc and libsdsprpc
  have 32/64-bit variants.
- libsns_fastRPC_util and sscrpcd do not list an explicit FastRPC
  library in their build-declared direct dependencies. The complete
  dynamic-load graph therefore cannot be determined from that list.

The [public hals.conf](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/proprietary/vendor/etc/sensors/hals.conf)
names the SSC sub-HAL. The reference
[sensor service declarations](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/proprietary/vendor/etc/init/vendor.sensors.sscrpcd.rc)
also explain why a second sensor listener appears alongside the
existing vendor.lowi process. Both must operate within their supported
service identities.

The reference
[sensors.qti service file](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/proprietary/vendor/etc/init/vendor.sensors.qti.rc)
includes an invocation of init.qcom.sensors.sh, but that script is not
listed in its [vendor product manifest](https://github.com/its-hecker/pixelos-flame-vendor/blob/8f1ff4f6b80441f8b4da2b3747d262ce5d82fbf4/flame-vendor.mk)
or Android.bp. An absent script is thus also consistent with an
inherited packaging gap, not proven to be an ACK 6.18 regression or a
required hardware dependency. Do not fabricate its contents.

B. The local 6.18 graphics product profile deliberately replaced the
old graphics HAL and removed the QTI mapper declaration. The existing
vendor ABI audit explicitly records the SSC sub-HAL's graphics-mapper
library dependency. A native-link failure is a separate plausible
cause of an empty sensor list. A DT_NEEDED declaration alone does not
prove that a mapper service or implementation is required at the moment
of failure. No graphics rollback or dummy interface is recommended.
Actual vendor file presence and normal Android linker diagnostics are
required.

C. Qualcomm's [FastRPC v1.0.10 source](https://github.com/qualcomm/fastrpc/tree/v1.0.10)
offers an established userspace implementation. Its
[build definition](https://github.com/qualcomm/fastrpc/blob/v1.0.10/src/Makefile.am)
provides Android support with the upstream Linux interface and libraries
for ADSP, CDSP and SDSP. Its
[daemon architecture](https://github.com/qualcomm/fastrpc/blob/v1.0.10/Docs/daemons.md)
explains why a native node or an init process state is insufficient:
static protection-domain services require a functioning, authorized
listener. This is a possible *userspace* compatibility route after
review, not permission to replace the installed listeners or alter
device security.

There is no published validation here of this library with the actual
2021-generation Flame DSP firmware, existing Android vendor libraries,
and the selected ACK 6.18 ABI. The supported first step is to establish
compatibility offline: verify the actual consumers, architecture,
dynamic dependency/SONAME and public symbol contracts, including
dynamic loading. Kernel-side operations and protection-domain
semantics must be supported by the existing driver and security policy.
If the supported API cannot satisfy the consumer, stop and report the
missing contract rather than emulating it or granting access. A static
ELF match does not prove RPC compatibility or justify deployment.

This FastRPC dependency may also affect audio's ADSP path; audio is
being investigated independently. No audio or CHRE changes are proposed
in this sensor audit.

## Verified upstream Android build and static ABI gate

The published Qualcomm [v1.0.10](https://github.com/qualcomm/fastrpc/tree/v1.0.10)
source tag resolves to commit
`84e3eff90ab902b39ec07eb1b4a87d796b507fcc`. The official source archive
used locally has SHA-256
`57665400288c65ca012c689e7b74e23194919dbd4f703440b493385ad66751fc`.
No changes were made to its 122 `inc/` and `src/` C sources, headers,
and Makefile definitions: all were byte-compared against the archive.

Built in isolated temporary directories using the official Autotools
Android configuration and the installed Android NDK r28c
(28.2.13676358), targeting API 34, as in the upstream
[Android CI](https://github.com/qualcomm/fastrpc/blob/v1.0.10/.github/workflows/build_linux_android.yml).
Autoconf 2.72, Automake 1.17 and Libtool 2.5.4 (separately extracted
Debian tools, package hashes verified) generated the original build
system. Used NDK AArch64 and ARMv7 compilers, the Android configure
host for each architecture, the source's `--enable-stricter` option,
and only the standard SDSP library and default listener targets. No
DSP binaries or device-side programs were executed. The ARMv7
configuration was an additional static ABI exercise, not a claim of
upstream CI coverage.

| Local verification-only output | ELF | Bytes | SHA-256 |
|---|---|---:|---|
| libsdsprpc.so | ELF64 AArch64 | 535984 | `7d0f873c7076648c7c454b8a38187ff4f956e656fdaa577afe9c2df44ee63856` |
| libsdsp_default_listener.so | ELF64 AArch64 | 27480 | `589ebf632274844bb05fdee2a301737a2ecd39aec65040d48eb3869eef62cbb5` |
| libsdsprpc.so | ELF32 ARM | 536052 | `c2ad54257ca3b507b998ec561040dcdb1ba136692ac1ed9ef3e50f605fadb3f3` |
| libsdsp_default_listener.so | ELF32 ARM | 21760 | `b94fbd0b43d7fd5228726d36e39c51da5ebef43b8738a28a51fb1fafa1b7e8ad` |

Both builds exited 0. AArch64 produced four upstream source warnings:
two bitwise operations on booleans and two unused variables. ARMv7
produced 54 warnings: the same four source warnings, 48 occurrences
of an unsupported stack-clash compiler flag, and two format warnings
in `adspmsgd.c` (lines 130 and 185, a 64-bit handle passed to an
unsigned-long format). These warnings were retained, not suppressed
or fixed speculatively. Neither output is release-ready.

Read-only ELF validation confirmed shared-object type, correct
architecture and unversioned SONAMEs, RELRO, non-executable stack and
BIND_NOW for both AArch64 outputs. Each `libsdsprpc.so` provides 455
defined dynamic symbols, including ordinary public remote-handle and
rpcmem APIs; each listener provides nine. Used NDK API-34 system stub
libraries plus the corresponding built `libsdsprpc.so` to compare
versioned dynamic symbol names and resolve dependencies offline.

| Output | Strong undefined (imports) | Missing strong | Missing weak |
|---|---:|---:|---:|
| AArch64 libsdsprpc.so | 141 | 0 | 0 |
| AArch64 listener | 44 | 0 | 0 |
| ARMv7 libsdsprpc.so | 141 | 0 | 0 |
| ARMv7 listener | 43 | 0 | 0 |

The upstream runtime library depends only on libc, libdl, libm and
liblog. In contrast, the pinned public Flame `Android.bp` (libsdsprpc
entry) declares additional native Android and QTI DSP dependencies,
including libhidlbase, libhardware, libutils, the QTI DSP interface,
libcutils, libion and libc++. Its OEM listener is named
`libssc_default_listener.so`, not `libsdsp_default_listener.so`.
Its `sscrpcd` declaration includes libdl; the actual dynamically
loaded components still need confirmation from the test device.
The upstream listener's temporary-build RUNPATH also contains the
build tree and `/usr/local/lib`, which is an integration issue rather
than a shipping configuration. No aliases or renamed replacements
were created.

**Gate result:** upstream Android compilation and NDK link-level
closure are verified. This is not a vendor ABI equivalence result:
actual installed listener/consumer ELF symbol imports, their required
versions and dynamic loading behavior remain unknown, and the
firmware/driver/session contract and policy are unverified. Thus
neither built library has been packaged, installed or substituted
for any vendor component. Preserve the current protections and treat
Sensors, CHRE, GNSS and ADSP data delivery as unverified until normal
hardware evidence is collected. A successful static build is not a
functional sensor or GNSS fix.

## Discriminate the first failing stage

Android 17's official
[Multi-HAL implementation](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/android17-release/sensors/common/default/2.X/multihal/HalProxy.cpp)
loads configured sub-HAL libraries, then aggregates the sensor list
returned by those implementations. Even a registered binder service
can have no loaded sub-HAL. Read-only service diagnostics can distinguish
this from a loaded sub-HAL with no detected sensor hardware.

On the existing authorized test device, this normal HIDL diagnostic
prints the sub-HAL count and static/dynamic sensor count:

    adb shell lshal debug android.hardware.sensors@2.0::ISensors/default |
      Select-String 'SubHals|non-dynamic sensors across all subhals|dynamic sensors across all subhals'

Record denial or timeout as unknown. The relevant public source log
messages concern sub-HAL load, version/entry-point checks, and
getSensorsList failures. Capture them using bounded normal logcat,
not by restarting services, running custom RPC requests, or changing
their execution identities.

| Observation | Next safe investigation |
|---|---|
| No loaded sub-HAL | Installed hals.conf, ELF architecture, actual direct dependencies, and normal linker error; distinguish missing library from unavailable service. |
| A loaded SSC sub-HAL but no reported sensor | Existing authorized SSC/QMI and SDSP service logs, normal transport and initialization ordering; confirm the first failing call. |
| Sensors reported by the HAL but absent from the framework | Normal Sensors API and HAL/framework initialization, then real data delivery. |
| A dependency fails because access is denied | Keep existing policy; diagnose the supported compatibility contract and report the limitation. |

Actual dynamic-library inventory and the specific earliest runtime
failure are still missing. The upstream userspace libraries now have
a verified Android build and NDK link-level closure, but a match to
the installed vendor consumer ABI or real device behavior has not
been established; no functional patch is proposed until those gates
can be established.

## GNSS stays separate

The public Flame metadata for libloc_api_v02 includes QMI, location
core and GPS utility libraries. The actual GNSS HIDL 2.1 service is
already registered; that only demonstrates service availability.
Determine ordinary GNSS initialization/connection and satellite fix
independently of the SSC FastRPC path, using normal Android location
consent. Report only fix/no fix, satellite count and time-to-fix.
No coordinates, user identities, private calibration or firmware
data are needed for this study.

## Result

Public source audit, comparison to the registered interfaces, and an
isolated static Android SDSP userspace build. No protected firmware,
proprietary executables or private device memory were retrieved or
copied. No kernel, vendor, boot image or permission changes were made
and no hardware tests were executed.
