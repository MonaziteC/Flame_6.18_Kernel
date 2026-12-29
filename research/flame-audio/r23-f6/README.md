# Flame V29r8 R23 / F6: native card discovery and exact lifecycle observations

**Source-only development freeze. No released image and no assertion of physical sound.** F4 ordinary ringtone playback failed; F5 and F6 have not booted on the target. F6 retains the exact F4 kernel and RAM kit, the F5 recovery policy and all four remoteproc boot actions. No changes to the default build pipeline, handoff9.h or prepare.py.

F6 fixes a native mixer discovery assumption in F5: the presence of a different registered sound card, unknown inventory or a reused card index must not be mistaken for proven absence of the required physical GooglePixel4 card. Exact registered ID/name/driver parsing, a second bounded inventory sample and actual mixer identity are used. Unknown, malformed, inconsistent or existing-but-unavailable target state cannot trigger absence-only lifecycle recovery. The HAL retains original output readiness and all protection controls. Bounded logging from the existing HAL and restricted verifier gives a concrete reason for a held/blocked state without reading PCM data, changing DSP protocol or relaxing policy. The logger uses existing Android liblog and does not add privileges.

## Exact bases and replay

Use [F5](../r23-f5/README.md) to reproduce independent F5 HAL and boot source trees from the exact F4 bases. The incremental source patches in this archive only apply to those F5 outputs. For a fresh destination:

```sh
python3 replay.py hal /path/to/exact-f5-native-caf /path/to/new-f6-caf
python3 replay.py boot /path/to/exact-f5-boot-source /path/to/new-f6-boot
bash verify-host.sh /path/to/new-f6-caf /path/to/new-f6-boot
```

Hashes for all changed inputs and outputs are pinned. Both replay modes support `--minimal-audit` for only the patch's touched source paths; use the default to retain all sources for build/testing. Neither mode invokes a phone or changes its input. The production ARM32 HAL uses the same locally authorized NDK r28c toolchain, F4/F5 link inputs and unchanged Cirrus library as earlier. The observer ARM64 verifier uses NDK API 35 and links to the existing Android liblog. The exact pair of ELF hashes is recorded in the build evidence; no ELF is included. The F5 vendor is the unchanged policy/RC basis. Integrate only `/lib/hw/audio.primary.msmnile.so` and `/bin/flame_audio_persist_check` relative to the mounted F5 vendor filesystem; retain modes, labels, the earlier seven-file scope relative to F4 and SELinux Enforcing.

The source test scripts compile the actual replayed production code helpers. They use synthetic host metadata and lifecycle transitions, not actual Android services or DSP. Asset testing for the unchanged downstream software is separately documented in [DSP-COVERAGE.md](DSP-COVERAGE.md). Hardware acceptance still requires ordinary application route, real claim/calibration, protected DAPM/AFE/ASM/ADM progression, genuine RUN/WRITE_DONE and actual listening. A held/failed safety gate must not be bypassed merely because earlier host checks passed.
