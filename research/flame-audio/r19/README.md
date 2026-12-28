# Flame R19: exact OEM DSP reply framing and clean normal standby

Coordinated R18-to-R19 update, retaining the verified R17 matched native
HAL vendor, R18 genuine CVD, R15 charging and AOD, exact R18 DTB/config.
No loader, ramdisk, SID/domain, SELinux or DSP firmware changes.

Verified original firmware producer-specific APR v1 eight-word responses,
beside the previously supported base-header shapes:

* CORE MAP 0x12925 / 0x0181 / 36 total / 4 body; CORE REGISTER and
  UNMAP BASIC result 0x110e8 / 0x0181 / 40 / 8.
* ADM dedicated OPEN_V5 and BASIC result: 0x0181 / 40 / 8.
* AFE BASIC 0x0181 / 40 / 8; exact existing GET_TEMP V2 response
  0x0181 / 444 / 412, final 12 bytes must be zero, before the existing
  strict 400-byte status/parameter/physical-feedback parser.
* ASM BASIC 0x0181 / 40 / 8, MAP 0x0181 / 36 / 4, WRITE_DONE_V2
  event 0x0081 / 48 / 16.

Peer, ports, private tokens, command, payload, status, queue, stale/unknown
and retention checks remain. These are not generic APR extension
permissions. MAP still requires a nonzero dedicated handle; BASIC success
cannot replace a dedicated reply. Unknown state stops and retains
resources. Immutable `reply_wire_abi` is a kernel identifier, not an ACK.

Normal clean standby permits subsequent real playback generation in the
same authentic HAL session only following actual complete old FE/ASM/ADM
and MAP retirement, callback drain, both AFE ports/groups quiescent, and
verified physical pair closure. All fresh source, calibration, physical
feedback and protection checks recommence; no repeat CORE registration,
no reuse of invalid physical proof, no fault recovery shortcut, no fake
ACK and no unconditional unmute.

Reproduction:

    sh apply.sh /path/to/ACK
    sh tests/run.sh /path/to/ACK

See firmware proof notes and production-source test results. Offline
host/ARM64/QEMU checks do not prove real DSP, physical sound or repeated
playback. A separate actual normal protected playback test is required.
No raw firmware, calibration bytes, or private user logs included.
