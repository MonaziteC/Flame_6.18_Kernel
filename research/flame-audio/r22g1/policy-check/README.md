# R22g1 speaker policy audit

The R22g1 preflight and the attempted media cycle measured different levels across a HAL restart. The APK exited before AudioTrack creation. The later manual ringtone attempt was outside the capture window. Standby routes do not establish playback.

Run python3 check.py audio_policy_configuration.xml audio_hw.c audio-hal-enums.h with the matched R21 vendor policy, native HAL source and matching system media header. Use --candidate with a fresh output filename for an offline candidate. Never use Python -O for these assertion tests.

Both source variants (audio_hw.c and audio_hw_rebuild.c) yielded 4/14 passes for the native flags and haptic mask check. On both Speaker and Speaker Safe, primary output and deep_buffer pass. Raw, compressed_offload, mmap_no_irq_out, voip_rx and haptic fail. The two-route change yields 4/4 for this guard only. It preserves separate sink identities. This does not prove Android chose a rejected path, or that safe ABI, route negotiation, PCM, DSP, VI or amplifier state succeeded. Verify framework fallback and haptic behavior before considering deployment. No device change. Existing vendor verification intentionally rejects changed XML.

Run python3 open_filter.py Test-Auto.ps1 with the R22g1 host file. An optional second path writes a new copy. Synthetic threadtime input reproduced dropped open results and checked success, rejection, zero flags, existing standby records and exclusion of unrelated data. This only changes filtering while the observer is alive.
