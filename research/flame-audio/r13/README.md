# Flame V29r8 Audio R13 — V3 calibration and dedicated local DMA owner

Experimental research increment on exact R12 (`00c9a9c`), original ACK `3dd93d5f1d922d5aa97103f2322c46b724c62e17`. This is not a release or verified speaker output. No default CI trigger. No vendor, loader, ramdisk, partition or SELinux policy changes.

## Actual changes

* Stock audio platform source identifies the dedicated calibration DMA device distinctly from ASM PCM. R13 adds a board-specific ordinary platform driver with an actual CORE supplier link, verifies its binding and exclusive normal DMA domain, and enables the one dedicated calibration DT node for this internal RAM test. No hand-written SMMU page tables, protection-domain override, bypass or guessed address. Existing effective DT properties stay intact, including the R11 `dai@39`.
* When Instance ID support is present, stock selects AVCS custom topology V3. The validated static property is 4060 bytes with 65 records and all four required topology IDs, not the prior 1304-byte legacy property. The real selector validates full asset/property digests and record structure. Only a private local DMA-BUF copy is prepared, attached, mapped and released with the actual supplier; no CORE/AFE mapped command, REGISTER or other DSP payload is sent. No DMA addresses exposed to user space. If the real owner can't bind, stop without fallback to ASM.
* Common V3 and independent legacy AFE type24 fallback are separate policies; do not require both acknowledgements or transmit duplicate topology. Guard existing AFE sends; no fabricated acknowledgement and no change to amplifier mute/protection. The optional legacy fallback source validates provenance but is not used by the present V3 isolation path.
* Battery: restore MAX1720x real STATUS classification from gauge readbacks, report changes through a deferrable/freezable status worker; no charge-voltage/current/thermal/protection or P9221 changes. Phone charging indication must be physically tested with cable connected/disconnected.
* Existing vibration, display and normal screen-off behavior preserved. AOD is not included: it requires complete panel low-power and matching HWC Doze support.

## Build and validation

Follow the R12 replay procedure, `bash apply.sh <R12-ACK-source>`, enable the single `R13.config-fragment` symbol with scripts/config, then olddefconfig and rebuild Image plus `qcom/sm8150-google-flame.dtb` using the same Clang/LLD 19.1.7 environment. `verify-r13-dtb.py` independently proves the only effective DT change is the dedicated calibration node, its actual CORE phandle and sound link. `r13-ram-gate.py` consumes the exact R12 zip, compiled Image/DTB, source manifest and QEMU log, verifies config, all 420 versioned imports of the eight unchanged ramdisk modules, exact old loader and ramdisk, and repacks. The actual new control performs only local DMA-BUF lifecycle validation, then deliberately stops at stage45/errno95, not speaker success. See WINDOWS.md for Windows entry point.

Full local build succeeded; 72 SHA-256 source checks, 9 changed ARM64 target checks, 23 actual media/binding, 41 AFE24, 23 provider, 32 lifecycle/factory-local, 31 battery, 24 prior owner, 32 peer, 18 readiness cases and 30 Windows script static/shell fixture tests passed. Complete QEMU PID1 handoff, 8 unchanged modules / 420 symbol CRCs, semantic DTB and kit contract passed. The 5974 selector and 4096 single-byte +21 malformed wire tests had separately been verified against the authorized real original asset; the portable host suite skips them if the original asset is not supplied. The actual physical R13 device and acoustic output have not been tested. Do not publicly upload user logs or original calibration assets.

| Artifact | SHA-256 |
|---|---|
| Image | 59839d31eaaad3a034b5417dc29723284bf11f7723f3b2305528cc4ab3d379cc |
| DTB | 4fb97d2d2ebaa0dfadf5ba54ecd049f6b40f17ac96aadc13f663a3830052031d |
| ramdisk | a443971b11c758ff10c6abff660d82165e8fbc74f3a3a223744b3f1e8cdaa0b1 |
| 1-loader.img | 0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc |
| 2-ram.img | 269553cce0f1d61b6c2c4f8db6ce5c84001d1e016119f413fcb3c4fb2024003d |
