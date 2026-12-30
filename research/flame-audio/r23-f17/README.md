# R23 F17, audio-only RAM candidate

Apply f17.patch after F16 on the integrated ACK tree. Kbuild Image and original F15 vendor, DSI, USB, DTB, RAM disk and bootloader are unchanged in configuration. The repacker checks the base and output boot v2 IDs. Do not flash boot.

F16 reported 50 observations of gen=2 machine=2 fe=0 retired=0 active=0 bound=0 fault=0 attempted=1/0 cirrus=0. The recovery refusal was EBUSY. This does not prove RX reached the DSP or identify its terminal status. CORE V3 success proves global setup only. The earliest SET result was not in the captured interval. Independent 56-byte requests remain rejected as before. No silent widening of the accepted calibration ABI.

F17 tracks actual handoff boundaries. An unsent failure cancels only the provisional port attempt. An accepted pair may retire only after quiescence and closed hardware evidence. Partial or uncertain attempts remain quarantined. Strict matched EBUSY/ENOTREADY replies allow two bounded retries of the rejected SET, each with fresh token, CORE validation and port check. No resend on timeout, handoff error, EALREADY or invalid response. No fabricated speaker protection or forced HAL restart.

Read-only first_set_error records the first failed pair for the boot, independent of printk overflow. Stage 0 local checks, 1 topology, 2 common, 3 proof revalidation. Sent marks entry into APR transport, not delivery. Nack zero alone does not mean success. The F17 collector also captures current attempted and acked flags.

Run the three test-*.py scripts with the patched common directory argument. These use driver function bodies with stubbed dependencies. QEMU tests boot handoff and xHCI only. Cold first playback, standby to second playback, repeated ringtone changes and actual speaker output require the phone.
