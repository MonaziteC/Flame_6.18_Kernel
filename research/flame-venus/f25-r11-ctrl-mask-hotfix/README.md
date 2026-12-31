# R11 native Venus acceptance and host-only correction

The immutable released R11 kit is kept intact. Apply the adjacent patch to its Test-R11-Venus.ps1 only, or use the separately delivered replacement script. Original SHA256 65294b0864948a4111ff5153f487c08cef2ba9bb597145656466f25b8e243301; corrected SHA256 08e7bd0a4251b4476cceb869499f1d361fddbdb8313362e492314adbc0f20b6d. No candidate/vendor/kernel/module changes. The original acceptance incorrectly demanded literal CTRL_INIT=0x1; the correct kernel predicate accepts any UInt32 with error mask 0xfe clear and INIT bit set. Real status 0x40000001 and previous 0x1 pass; invalid/overflow/missing-init/error-bit statuses fail. Original one-shot and evidence gates retained.

## Actual R11 milestone (native only)
- Signed firmware, PAS, HFI initialization: passed.
- Actual native AVC hardware decode: 24 submitted, consumed, returned, content-matched and timestamp-matched frames. EOS/LAST and clean STREAMOFF; unique actual firmware END status=0. No software fallback. Enforcing retained. 
- Local Codec2: component create/config/start and queue of 26 works succeeded; callback C2_CORRUPTED (14), zero returned frames, session END status=0, process exit 134. Not accepted. Public Android MediaCodec integration is disabled/unproven, no encoder claim.
- SSC: 45-descriptor baseline matched and observed healthy 93 seconds in awake run, not a full stability or suspend pass. Separate suspend transition produced a real SLPI firmware exception and HAL watchdog; investigate interrupted FastRPC invoke and original SEE sleep state contract. Do not disable suspend or fake sensors as a fix.

Keep this native-working baseline stable; resolve C2 and sensor suspend before claiming whole Android feature working. No personal logs or identifiers are included.
