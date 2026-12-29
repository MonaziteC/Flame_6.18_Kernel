# Flame V29r8 R23 / F5: cold-start audio policy recovery

**Source-only freeze, not a release or proof of sound. F4 real ringtone playback remained silent; this F5 candidate has not booted on the phone.** The latest preserved F4 baseline is commit `78aeb63855d856e5bb74b4e4ab3e4af406bbc01b`. F5 addresses the first demonstrated blocker before any physical playback: the live F4 audio policy manager was null after initial service creation. The actual card can appear only after the original boot-completed remoteproc sequence; F4's 40-second mixer scan can finish earlier. A missing policy manager is observed, while the exact early-scan cause remains a hypothesis until F5's real missing-card evidence is available. No raw device logs are distributed.

## Exact bases and source replay

- Preserve the exact [R23 F4](../r23-f4/README.md) kernel/RAM, ACK `3dd93d5f1d922d5aa97103f2322c46b724c62e17`, DTB, modules, all four remoteproc boot actions and the last ADSP recovery-disabled sequence. **No kernel patch, kernel build or ordinary build pipeline change.** Do not mark V30.
- Reconstruct the R21 native CAF using the F4 instructions, then replay the five HAL F4 patches to the exact F4 tree. The F5 incremental patch applies only to that tree, not bare CAF, `develop`'s default build or another earlier candidate. The private link inputs remain local. The unchanged Cirrus companion is the exact paired F4 build.
- The F5 boot patch takes two exact authored files from F4 and the owner's locally authorized original `android.hardware.audio.service.rc` from the F4 vendor. The patch's six output paths, its three input hashes and all five HAL input/output hashes are pinned in `source-manifest.json`. The original vendor RC itself is not published.

From this archive, supply independent input paths and new destinations:

```sh
python3 replay.py hal /path/to/exact-f4-native-caf /path/to/new-f5-caf
python3 replay.py boot /path/to/extracted-f4/android.hardware.audio.service.rc /path/to/new-f5-boot
bash verify-host.sh /path/to/exact-f4-native-caf /path/to/new-f5-caf /path/to/new-f5-boot
```

The HAL replay also supports `--minimal-audit` (only the five touched source files; not a complete build tree). Neither replay command invokes a device or modifies the source. The real build used the same local ARM32 NDK r28c toolchain and local licensed link inputs described by F4; the matching fingerprints are in the manifest. Do not manufacture missing OEM dependencies.

## Integration contract

An absence-only terminal failure of the original primary HAL mixer probe publishes the failing PID. The normal later primary route reports a current PID only after the actual framework output and speaker patch have been committed; retirement invalidates the local admission. No primary-output report is treated as actual sound. The restricted verifier holds the original calibration-ready notification until the four existing suppliers, physical read-only persist metadata, true stage7/errno0 and unarmed owner, same ALSA control/PCM42/device-node metadata, and real current HAL evidence pass. The kernel's irreversible normal claim is not written by this verifier. No added ALSA device open/ioctl privilege. If the cold absence-only failure is proven, one lifecycle recovery through fixed init actions is permitted for this boot; old/new PID identity is fenced by the root-init-created PID file and pidfds. The standard audioserver stop hook may cycle its HAL. Unknown, retired or conflicting evidence blocks; no repeat/rearm, no DSP or PAS recovery, no amp-gate bypass. Only a stable live normal output/route can let the existing HAL receive `ready` and use its original identity-bound calibration path. Existing hardware and same-generation safety checks are unchanged.

The original vendor image must be exact F4 `c89409cee7fa7f6fbf5cf4fce41d762321b7704ff4254d12f1ac4296136e705a`. No vendor image/delta or component binaries are in this archive. Locally integrate only these seven paths:

- `/lib/hw/audio.primary.msmnile.so`
- `/bin/flame_audio_persist_check`
- `/etc/init/android.hardware.audio.service.rc`
- `/etc/init/init.flame-audio-persist.rc`
- `/etc/selinux/vendor_file_contexts`
- `/etc/selinux/vendor_property_contexts`
- `/etc/selinux/vendor_sepolicy.cil`

Paths above are relative to the mounted vendor image. Reuse the existing F4 modes and labels. The **authored** final policy fragment `source/vendor.cil` is the F4 authored fragment plus `source/vendor-policy-extension.cil`. When starting from an already paired F4 vendor CIL, append only the extension, never the full replacement fragment a second time. The final `source/{file_contexts,property_contexts}` are incremental author-owned declarations; append the differences relative to F4, not duplicates. Use the exact matching full locally available Android17 split policy to compile using API policy version 35 (`secilc35 -m -M true -G -c 35 -o out -f /dev/null` plus the original ordered system, system_ext, product, vendor pub-versioned, merged vendor, ODM CIL inputs). The actual Android split loader `-N` build succeeded. Strict F4/F5 diagnostics were identical after path normalization: existing upstream neverallow diagnostics remain; this is not a claim that the entire original Android vendor policy passed strict neverallow. The authored policy binary check in `tests/check-labels.c` uses libsepol v35 and verifies the exact PID file filename transition and all eight new sysfs labels, not hardware behavior.

## What has and has not been tested

The five HAL and six boot replay output files matched the exact frozen hashes from independent replay. The host tests passed 25 actual production C lifecycle transitions, PIDfile metadata and real Linux child pidfd liveness guards, 34 mount/inventory/supplier fixtures, 14 local metadata-gate fixtures, 9 absence-only scans, 47 boot/PID cases, 12 retained-stream groups, and 6 real committed speaker patch/close-race cases. These tests mock or observe host-only data (no physical Android device operations). The local build and image integration evidence in `BUILD-EVIDENCE.json` binds the exact component fingerprints, seven-file-only change, 3,328 inode comparison, filesystem verification and independent delta replay. It is not an assertion of target runtime success.

**Still unverified:** actual target sysfs paths/metadata and live policy creation, one-time lifecycle recovery, framework speaker patch, correct HAL native claim and ACDB result, AFE/ADM/ASM RUN and genuine first/subsequent WRITE_DONE, protected paired amplifier/VI feedback and **audible sound**. Keep SELinux Enforcing, all original remoteproc ordering/recovery settings and the original hardware volume/current/voltage/mute/protection limits. Do not package or recommend this as a successful audio fix without new physical validation.
