# Historical first candidate

Use [canonical r2](../ssc-canonical-r2/README.md) for subsequent vendor builds. The compiled Flame kernel names the platform SoC bus `soc`, not `soc@0`; the first candidate's worker, gate and policy used the wrong path. The existing first-candidate manifests remain historical, and the corrected overlay has its own source manifest. Actual paired manual-boot kernel marker was observed as 1; the first phone log still mounted the old vendor. No Android sensor events or Camera2 preview/capture are claimed.
