# Flame V29r8 R23 / F4: paired normal Android speaker playback candidate

**Source-only reproducibility freeze, not a released kernel and not proof of audible sound.** This directory is not automatically consumed by the ordinary `scripts/build.sh` / GitHub Actions pipeline. It records the exact independently integrated candidate built locally for the matching RAM and vendor experiment. Do not rename this V30, apply only a subset, or mix kernel and HAL generations. No CI run is requested.

## Exact source bases and replay

- Kernel: ACK 6.18.39 `3dd93d5f1d922d5aa97103f2322c46b724c62e17`, with the existing R22g **integrated** source and its 108-file digest list. Reconstruct it using [R22f](../r22/README.md), then [R22g](../r22g/README.md). The R22h delta, already preserved in the upstream history at `3e70a2d3d610a2bf96a783bd49acbcd9e0306ba0`, is included as a pinned replay input; **do not apply it twice**.
- HAL: the existing R21-Rebuild native CAF source, not bare upstream CAF. Its public CAF base is `3ac0f60c063abd720724c6ee2734eed8c0910faa`. Follow [R21-Rebuild](../r21-rebuild/README.md) for the original public native patches and locally authorized header/link inputs. See `HAL-SOURCE-REPLAY.json` for the exact before/after hashes of all ten paths touched by this freeze. Do not replace missing proprietary inputs with fabricated libraries.
- `source-manifest.json` (SHA-256 `e88cf2b44cda58cfff30b0769f4101ca0fd328572ba05f16561d174ad863bf4a`) pins the eleven kernel and five HAL patches in their required order and the six authored vendor integration source entries.

Run from this directory with independently reconstructed inputs. Only new destination directories are accepted; originals are never edited.

```sh
python3 verify-kernel.py --base /path/to/integrated-r22g-ack
python3 replay-joint.py /path/to/integrated-r22g-ack /path/to/new-f4-ack
python3 verify-kernel.py /path/to/new-f4-ack
python3 replay-hal.py /path/to/integrated-r21-native-caf /path/to/new-f4-caf
bash verify-host.sh /path/to/new-f4-ack /path/to/new-f4-caf
```

The two replay commands also offer `--minimal-audit` to verify ordered patch application and exact changed-file hashes without copying a full build tree; such a copy is **not buildable**. This replay and the full 108-source comparison passed on the frozen local source. The normal full local ACK build yielded `Image` / `Image.lz4`, the matching Flame DTB, and 97 modules; eight existing RAM boot modules matched all 420 stored symbol CRC records. The exact embedded kernel configuration and DTB are unchanged; see `BUILD.json` for the frozen build evidence. Use the existing local R21-Rebuild compiler/link workflow for the paired native HAL. `HAL-BUILD-EVIDENCE.json` records the matched output identities and ABI checks; no proprietary link inputs or ELF output are published.

## Vendor integration source

The paired vendor source is the user's legitimately available **R21-Rebuild** development image, pinned by `source-manifest.json`, not an arbitrary factory vendor or another experimental image. `install-plan.json` identifies the exact replacement files, modes, labels and hashes. The new metadata-only persist verifier/init fragment and additive SELinux declarations are in `source/`; originals remain user-owned input files. The verifier does not read or synthesize per-device calibration. The three existing audio policy variants are transformed by `source/prepare-single-primary.py` on a separate output directory, with source and result SHA pins, changing only the two real Speaker / Speaker Safe source routes to the single primary mixer. Other XML is preserved. This repository contains no vendor image, original full SELinux metadata, proprietary binaries, calibration data/values, raw logs, credentials, or prebuilt flash scripts for a mismatched image.

## Actual F4 changes

- Native normal boot waits for genuine post-bind persist metadata and supplier readiness; ordinary HAL obtains an authority-checked current CORE V3 receipt. No synthetic approvals, manually armed speaker path or fabricated calibration.
- Preserve the R22h paired physical gain and current media/volume proof, original PCM42 feedback and conservative amp safety gates. The actual standard speaker routes retain their respective normal stereo and safe right-only mappings.
- Publish real DSP write submission before a matching completion can be delivered; route callbacks through a sleepable independent worker; preserve owned DMA pages when close/unmap is uncertain. Stop/short pre-data cancellation and restart require the same generation's genuine DSP/AFE retirement evidence. Late tokens cannot advance PCM position.
- Normal ARM32 WRITEI reports exactly the accepted frame prefix. Read-only ALSA STATUS detects real state faults; the kernel waits for full real committed periods, binds the actual completed copy to its originating task and exact pointer advance, accepts only current authenticated RUN/WRITE_DONE, and updates the PCM pointer from genuine completions. No fake frame count, partial-period read of previously unsubmitted pages, or automatic replay of an uncertain suffix.
- Acquired speaker teardown must close actual PCM/AFE/VI ownership before a new route. Clean Standby GET observes the already closed double-amp state with same-generation identity and volatile physical readbacks; it cannot repair or rewrite hardware then claim success. A genuinely invalid CORE ticket remains conservatively locked UNKNOWN. Actual normal close and anti-fault protection remain unchanged.

## Evidence and limitation

The frozen source was cross-checked with the official Google `kernel/msm-extra` `0b448b2dd6284dd8817dd76eb25dfbf2dff64853` CORE/AFE/ASM/ADM and normal PCM driver protocol; original runtime behavior is adapted to ACK 6.18 rather than copied blindly. Prior verified OEM extended APR response framing is retained. Five independent cross-interface reviews and the exact-source local full build found no remaining demonstrated blocker for the narrow normal ringtone path. The reproducible host checks exercise production functions with synthetic fixtures, including real full-period copy/ownership and exact transaction shapes, and include original historical OEM response regression tests. **No host fixture, successful source build, calibration receipt, readback, or isolated DSP acknowledgement proves audible sound by itself.**

Target acceptance is a normal boot into Android followed by ordinary local settings/ringtone playback using this exact paired candidate, original per-unit calibration and Enforcing SELinux. No physical playback is claimed in this source-only publication. The scope does not include arbitrary raw ALSA partial-tail drain, all offload/telephony/recording/Bluetooth/USB paths, unverified system/ODM policy overrides, or seamless stream handoff under faults. Existing vibration, charging, USB and display behavior are not altered by this source delta. `probe/handoff9.h`, `research/flame-diagnostic/prepare.py` and ordinary ACK workflow definitions remain intact.
