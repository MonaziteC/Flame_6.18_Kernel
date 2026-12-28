# Flame V29r8 R21 rebuild

Private engineering test for the existing slot b test system. Source and tooling only. No private vendor image, calibration data or binary delta is published. Use the exact private kit as a unit. The stock R21 source and RAM gate remain in ../r21. This variant has different binaries. It has no phone validation.

Start from 622a7c4 with the integrated R20 source. Apply ../r21/apply.sh and use its config, full build and r21-ram-gate.py as documented. The loader and ramdisk are unchanged. The test fixture reached PID1, not a running Android desktop. The kit Probe.ps1 has an updated console message.

For this local build, caf/ is the verified R17 public CAF tree plus profiles/ and all three R21 native patches. cc.sh and link.sh document the local Clang 19 + NDK r28c C build with Android headers (LineageOS 23.2, Pixel 4 downstream UAPI) and matching ARM32 vendor link inputs. They require those private/local inputs. The test build omits optional power hints and the inactive extension registration call. ARM32 HMI size, imports, protection companion and XML digests checked. No low latency or power measurements.

The offline image scripts require a separate clean work area, an exact user-owned R17 image, matching f17/ extracts, and payload/ containing built libraries, paired XML and exact R21 memfd policy from apply_policy_cap.py. Run image.py once then delta.py. Rebuilding may change hashes. Never use the pinned deployment scripts for another output. PowerShell byte replay, e2fsck, metadata, SELinux label comparison and offline policy compilation passed. testwindows.py uses mock interfaces. Flash and rollback paths were checked against a fake fastboot including slot rejection. Physical output is unverified.
