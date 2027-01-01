# F25 Venus: reproducible private Codec2 AVC probe

Purpose: integrate the paced/split patch from `experiment/f25-venus-raphael` (`bdcf68cd32c02c84356c6b2c170e9cdbec7f9c90`) with the original R12 first-access-unit implementation, without modifying the R11 native reference or registering an Android codec. This is an offline binary builder, not a phone test launcher.

## What changed

* Do not dequeue OUTPUT before its STREAMON. The prior loose mock hid the EINVAL permitted by the real kernel.
* Start immediately after four queued access units as before, or on a tick after at least 50 ms with one, two or three complete access units. The timeout is experimental, not a measured device latency.
* Accept the original combined AVC config or bounded Annex B SPS then PPS. Both wait for the relevant hardware dequeue before returning their C2 work. No support claimed for arbitrary avcC, stream reconfiguration, protected video or HEVC.
* The native 24/24 R11 result is a separate API layer. It does not prove this C2 ELF, Android MediaCodec, GCam or application decode.

## Reproduce on Linux x86-64 (network only for pinned public prerequisites)

Requires Python 3.10+, git, GNU patch, curl, readelf/nm, Android NDK r28c Linux x86-64, and the original pinned lib64 set from the user's R11 vendor plus the pinned Android build 17174557 SYSTEM/lib64/liblog.so. These Android binaries are not distributed in this source bundle. The AOSP platform libc++ namespace must be __1; using an NDK libc++ or an unversioned NDK liblog stub is not equivalent.

Set `VENUS` to the research/flame-venus directory at the exact commit above, `WORK` to an existing scratch directory, `LLVM` to android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64, `VLIB` to the directory of the 11 pinned original vendor libraries, `SYSLOG` to the pinned original system liblog.so. From this directory:

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 hydrate-deps.py "$VENUS" "$WORK/deps"
python3 assemble.py "$VENUS" "$WORK/deps/v4l2_codec2" "$WORK/sources"
python3 build-target.py "$WORK/sources" "$WORK/deps" "$LLVM" "$WORK/objects"
python3 build-archives.py "$VENUS" "$WORK/deps" "$LLVM" "$WORK/archives"
python3 link-local.py "$WORK/sources" "$WORK/objects" "$WORK/archives" "$VLIB" "$SYSLOG" "$LLVM" "$WORK/flame_c2_probe"
```

Source hydration verifies Git-tree identities for 41 public source directories, SHA-256 for official compiler/generators, and the pinned AIDL/HIDL interfaces. The compile step builds 23 real target objects; the archive step builds 279 underlying target sources (254 Chromium, 24 libevent, 1 base64). Linking checks every object/library hash and the final AArch64 PIE. Both source-build identities are pinned in `target-lock.json`. The default build uses neutral, constant diagnostic filenames, independent of the workspace. To byte-match the first offline candidate instead, add `--match-existing /path/to/reviewed/flame_c2_probe` to the archive command. The option only reads an original, hash-checked ELF to recover its Chromium diagnostic filename prefix; it never takes compiled code from it.  The first candidate is 994680 bytes, SHA-256 `ea328f004ce60a9a8b036c2987bdf2e86a9833a7e28075e38b526bf564d1ad21`. Both profiles use identical decoder code and require their own exact ELF hash.

For host tests, use ffmpeg with libx264 producing the exact pinned fixture and a C++20 host compiler with ASan/UBSan:

```sh
(cd "$WORK/sources/joint" && python3 harness/gen_fixture.py && FLAME_C2_BASE_ROOT="$WORK/sources/upstream" bash run-host-portable.sh)
```

The separately exercised host suite used the actual newly patched decoder, mocked driver/C2 boundaries, and an independently checked original 16,389-byte fixture: 21 first-AU scenarios, two 24-frame sequence replays and 22 regression scenarios. Those are not device pixels.

## Deployment boundary

The original local gate pins kernel release `6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus` and a reviewed per-boot native proof. Do not run this as an R11 binary or edit a marker, uname, gate, registration, service or manifest to force success. Package numbering does not change its kernel identity. The last real native result was 24/24; the new local C2 has not produced a device frame receipt. Preserve the original combined-CSD 26-work acceptance case; the separate-SPS/PPS case is a distinct 27-work regression. To promote, first obtain exact local 24/24 mapped, content-checked frame outputs with timestamps, EOS, and clean END, then cold-boot local evidence and separate explicit hardware MediaCodec proof. No phone is touched by these commands.

Run `python3 test_recipe.py` for independent Git tree ordering/mode checks, lock coverage, and negative build-prefix tests, and confinement after dependency-tree relocation.

## R13 joint boot (a different identity, not the R12 binary)

Use the default neutral build above. The sole target source difference for this joint identity is the exact native-proof filename in FlameC2LocalGate.cpp and its strict kernel-release compiler definition. The remaining 22 objects and all 279 archive inputs remain unchanged. The original R12 candidate is intentionally rejected on the new joint boot.

```sh
python3 build-joint.py "$VENUS" "$WORK/sources" "$WORK/deps" "$LLVM" "$WORK/objects" "$WORK/joint-objects"
python3 test_joint_gate.py "$WORK/sources"
python3 link-local.py "$WORK/sources" "$WORK/joint-objects" "$WORK/archives" "$VLIB" "$SYSLOG" "$LLVM" "$WORK/flame_c2_probe.r13-joint" --joint
```

R13 kernel release: `6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint`. Native proof: `/data/local/tmp/flame-r13-native-c2.proof`. R13 ELF: 994552 bytes, `87a203dfd812917eeccc592ff3f4ab5b1af9c8eb5b944f7a92689815afaaf995`. The generated `joint-objects/LocalCodec2.ps1` is a jointly called helper, not a standalone test or instructions to bypass waiting; its SHA-256 is `74300056a05b96f6be9f18a2c33e6cdd76530471cfe05fabc492e87b8d5cda8b`. Maintain the independent outer script/manifest pin, native 24/24+END first and the same acceptance boundaries specified above. Installing this file alone never registers a public Android codec. Unit-host negatives must reject the old argument, old receipt location and prior-release receipt content. No physical R13 decode is claimed.
