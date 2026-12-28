# R14: normal protected audio, USB charge reporting and NT37280 AOD

ACK base remains 3dd93d5f1d922d5aa97103f2322c46b724c62e17; apply after the exact R13 integrated sources. R13-to-R14.patch and R14-critical-final.patch are sequential. The latter fixes normal playback completion/control token validation, callback retirement, and paired amplifier fault handling. R14-final.sha256 records the exact 98-file final integrated sources. Enable the reviewed configuration fragment. No CI trigger, bootloader, handoff, prepare, IOMMU bypass, security-domain changes, or V30 designation.

Normal HAL PRIMARY/DEEP 48 kHz stereo path now connects the real OEM V3 topology, typed calibration, AFE/ASM/ADM, PCM42 feedback and paired CS35L36 protection. It requires actual OEM per-device calibration from a physically read-only persist mount and actual DSP/codec readiness; missing evidence leaves amplifiers safely muted. The one-shot separate factory registration/route controls are diagnostic, not normal playback. No hardware audio claim until actual listening and protection evidence.

PM8150B USBIN reports real USB PRESENT and ONLINE via read-only hardware state, without charger control changes. AOD adds NT37280 LP1 paired with the separately built matching Android 17 QPR2 composer3 V5 HWC; see AOD.md. Normal screen-off and DT display geometry retained. No device flashing performed.

The build and offline checks do not simulate physical audio, charging or panel operation. Use R14-NORMAL-WINDOWS.md and PERSIST.md for the owner-side read-only preparation and ordinary-player observation. Do not share the original calibration or proprietary vendor images.
