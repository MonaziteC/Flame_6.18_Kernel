# R18 exact OEM MVM wire compatibility

R17 real native HAL reached the real matched OEM CVD response but rejected
it with EPROTO before invoking the ACDB loader. The actual original
ADSP producer and send path independently established the 0x0181 APR
command response, protocol v1 with eight 32-bit header words, real
four-byte NUL-terminated version, and exact packet total 36 bytes. The
old receiver incorrectly rejected every header except v0/5 words.
See OEM-MVM-CVD-wire-proof.md for bounded protocol evidence. No raw
firmware, private user logs or calibration data are included.

This exact CVD-only kernel increment accepts the original v0 contract and
the proven OEM 0x0181/36/4 tuple, plus exact basic response 40/8, with
unchanged peer/token/ports/opcode, real printable nonempty NUL and
lifetime validation. Generic OK never completes a dedicated version
query. No fallback version, arbitrary extended headers, payload export,
global APR change, calibration behavior or speaker permission change.
A read-only immutable ABI marker lets the new host script reject R17
before mounting or arming; it is not a readiness/ACK claim.

The R17 vendor and R17 DTB/config are unchanged. Apply against exactly
the complete integrated R17 source:

    sh apply.sh /path/to/ACK
    sh tests/run.sh /path/to/ACK

Real production-source ARM64 object and eleven groups of host fault
injection passed. Host mock tests are not real ADSP execution or audible
output. The real normal HAL must now obtain the genuine CVD ACK, run
stock ACDB, prove actual current HAL CORE V3, validate original per-unit
calibration, real physical feedback and protection before normal audio.
No duplicate CORE registration or bypass is implemented. Normal
repeat-playback retirement/generation is a separate ongoing bounded
fix; R18 is for the first complete normal playback path and must not
be presented as proven repeat-playback support.
