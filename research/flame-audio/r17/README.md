# R17 native non-XL Flame audio kernel prerequisites

R17 is an exact increment of R16. Stock HAL rejected the actual
mainline ALSA native card and lacked a matching initialization path.
The matched native HAL/vendor is a separate R17 engineering component;
do not boot an incompatible or mixed vendor expecting audio acceptance.

The kernel changes are narrowly scoped:
* The genuine ADSP MVM, declared as the sole new normal APR service@9,
  answers the original header-only VSS_IVERSION GET (0x11378) with
  response 0x11379, a bounded printable NUL-terminated string. The
  read-only 31-byte CVD Version mixer supplies only that live matched
  response, not an invented version or default. This service creates no
  voice session, mapping, calibration or speaker authorization.
* Standard hw_platform reads the actual eligible Qualcomm SMEM board
  class; no DT/card-name identity substitution. Unknown/missing real
  SMEM remains unknown, and the native HAL must fail closed.
* Flame Native CORE V3 Ready is read-only for the genuine current
  normal HAL producer and its exact actual type39 V3 lease/peer ticket;
  factory/stale/unknown/foreign state is never success. No send or amp
  action in the control.
* R16 native 24/32 original-only calibration storage, read-only persist
  provenance, exact one-shot normal postboot calibration, speaker
  feedback/health, SELinux, charge and AOD remain unchanged.

Original public protocol evidence: Google kernel/msm-extra
[voice protocol header](https://android.googlesource.com/kernel/msm-extra/+/48696dd1a1e9bf42b32045253819137717020aa2/include/dsp/q6voice.h)
and [voice query/terminal callback](https://android.googlesource.com/kernel/msm-extra/+/48696dd1a1e9bf42b32045253819137717020aa2/dsp/q6voice.c).
The old fallback is intentionally not carried over. Real target MVM
response and actual hardware identity still require device validation.

Apply only after the complete previous R16 source stack:

    sh apply.sh /path/to/ACK
    sh tests/run.sh /path/to/ACK

Enable the exact R17 config fragment on top of R16; only CVD research
is newly enabled. Verify DTB with verify-cvd-dtb.py R16.dtb R17.dtb:
all 1015 original nodes and properties and memory reservations are
unchanged. The only added node is normal MVM service@9.
YAML binding syntax and focused checks succeeded; full dt-schema was
not installed on this builder.

The actual integrated ARM64 Kbuild targets and complete Image/DTB
build succeeded. Host production-function fault fixtures are mock
checks, not physical audio or real speaker proof. No vendor binary,
private original calibration file or user logs are included.
