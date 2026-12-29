# Ordinary MM5 speaker playback: evidence coverage, not a successful output claim

F4's real failure left a missing AudioPolicyManager and no playback thread. F5/F6 correct an earlier service lifecycle/identity and observation problem; neither has been tested on the target. No raw owner logs or proprietary assets are distributed here.

| Layer | Real historical evidence | Recheck of unchanged F4/F5/F6 production audio path | Still unproved on target |
|---|---|---|---|
| Framework / normal HAL | R22g1 real APM output threads and speaker route where explicitly recovered; F4 cold run no APM or playback thread | F5 route-PID recovery, F6 exact card scanner and bounded log; host transition/recovery tests | Current fresh APM successfully routes ordinary ringtone |
| Real card and owner | R22g1 card and native MM5/MM1 profile present; F4 card arrives eventually | Exact card/character endpoint and stage7/unarmed gate; no ALSA write or early irreversible claim | Current boot's owner claim after valid framework route, real source identity |
| CORE calibration | R21 real CVD and map/register/unmap ACK, type39 accepted; R22g1 real CVD/CORE terminal success, group12 DMA calibration owner | Actual asset hash and original read-only calibration ownership retained | Current fresh CORE sequence, independent of PCM map |
| OEM media, PP and routes | R21 real MM1 app69940 RX/AFE receipt, type12 zero-byte accepted, ten observed length -22 and 123 denied writes -129; historical run not normal MM5 proof | 4 actual OEM speaker profile keys (MM5/69936 and MM1/69940 × device 513/514), each ADM/ASM encoding passed; 9 exact vendor ACDB × 4 keys = 36 no-volume-table proofs; OEM loader reinspection shows repeated RX emits new type12 zero-size receipt even with existing allocated buffer | Actual new generation 513/514/69936 type12 and all expected cal receipts, physical calibration |
| AFE/VI and protection | R22e archived real result (secondary repository record) reported real AFE/VI/paired amplifier readback gates passing | OEM TERT RX/TX port 0x9020/0x9021, RX group 0x9020/0x9022, 6.144 MHz, 4×32 slots at 48 kHz, VI PCM42 and both original CS35L36 routes; unchanged safety limits | Same-generation live feedback and dual amp protection; actual sound |
| DSP PCM route | R22e archived record 21/22 gates incl normal ASM OPEN/FORMAT/PP but ADM route failed -71 | R22f exact OEM event 0x0081/0x0181 and ignored reserved halfword corrected, still rejects invalid handles/routes. MM5 FE4 → PCM13, MM1 PCM0. R22g1 real q6asm group29 DMA SID0x1801 distinct from CORE DMA | New actual ASM PCM map, ADM open/matrix/PP/route ACK |
| RUN and data | No verified genuine completion from the current ordinary MM5 physical path | Original 4.14 and OEM message formats checked against production MAP/RUN/WRITE_DONE address, handle, status, token and opcode handling; actual host AFE/ASM 327,799 cases, ADM 312 UBSan cases, period-copy/STOP tests passed | Real ASM RUN ACK, first and sustained WRITE_DONE, audible physical waves |

R22e result is referenced in the existing [R22 README](../r22/README.md) and build evidence; its raw device log was not independently available for this recheck. R21 length errors were observed, but the old logs do not prove which exact ioctl size failed. R22h fixes the original 248-byte AFE delay shape. The R22g1 collector did not complete the live playback request because the volume state changed; it is not a positive or negative data-transfer test for the later DSP path.

The static and host execution results constrain software failures, but do not substitute for a hardware ACK. In particular, CORE map success is not evidence of the independent PCM DMA map. The actual current candidate has never supplied this whole sequence; it must not be represented as an end-to-end speaker fix. A valid downstream failure still fails closed, and no unproven protocol alteration or amplifier safety bypass is justified.

## Reproduce without a phone

Use the exact F4 ACK source replay in the [F4 archive](../r23-f4/README.md). Its original nine ACDB assets must come from the owner's locally authorized vendor image, not from this repository.

```sh
python3 tests/verify-vendor-cases.py /path/to/exact-f4-ack /path/to/exact-f4-or-f5.img
python3 ../r19/tests/test-oem-afe-asm.py /path/to/exact-f4-ack
python3 ../r22/tests/test-q6adm-callback.py /path/to/exact-f4-ack
python3 ../r23-f4/tests/test-period-wait.py /path/to/exact-f4-ack/sound/soc/qcom/qdsp6/q6asm-dai.c
```

No vendor bytes, firmware, calibration files, logs or executables are emitted or included. The private test only streams exact file buffers to production C functions and reports their return codes.
