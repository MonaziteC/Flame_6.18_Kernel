# R16 guarded late joint qualification — source checkpoint only

This directory records the independently reviewed offline qualification host implementation. It is not a runnable phone release. No device measurements, boot IDs, serial numbers, private lock files, logs, proprietary binaries, or generated commands are included.

The public templates intentionally lack final release, candidate, and host-pin digests. A normal attempt to use them must fail before device activity. A separate reviewed integrator must supply exact matched release bundle and hash its inputs; never remove the pin checks. Technical source build identity (R16 kernel release, expected notes, signed firmware and matching module/probe hashes) is preserved as qualification constraints, not a statement that hardware ran.

Stage semantics:
- Default: actual 420-second awake stability window; no newly activated hardware and no suspend/resume claim.
- Explicit Airbrush first: require live same-epoch SSC guard and observed cold-restored PMIC ID, destroy transient client. Any refusal, uncertainty, or quarantine stops before Venus. Use separately checked-in v4 source in research/flame-airbrush/r16-late-host/ with its exact reviewed DT reference material supplied separately.
- Explicit native decoder: strict GREADY/IOMMU/HFI, actual native AVC24 pixels/PTS and one later firmware END.
- Optional native encoder: actual firmware mask determines zero/four/subset tuple admissions; root-only, fresh SSC per stage, independent stream verification required. No public encoder advertised.
- Optional public decoder last: ordinary untrusted-app hardware AVC proof and a second actual END only after native qualification. Static narrow service metadata is historical; no default selection or auto-activation.
- Retain original camera/IPA pipeline; no GCam/RAW/Neural Core acceleration or physical sleep is declared.
- Permanent markers; no automatic retry, reboot, unload, reset, root or flash by qualification runner. Temporary awake settings restored where identity/readback allows. Separate explicit flash tool scoped to vendor_b and the existing rollback image.

Offline tests from this directory (PowerShell):

    pwsh -NoProfile -File tests/test_sensor_plan.ps1 -Root ./R16Awake
    pwsh -NoProfile -File tests/test_native_decoder.ps1 -Helper ./R16Awake/NativeDecoder-R16.ps1
    pwsh -NoProfile -File tests/test_joint_kernel_proof.ps1 -Source ./Test-R16-Joint.ps1
    pwsh -NoProfile -File tests/test_joint_order.ps1 -Source ./Test-R16-Joint.ps1
    pwsh -NoProfile -File tests/test_common_delta.ps1 -Common ./Common.ps1
    pwsh -NoProfile -File tests/test_encoder_strict.ps1

The last command writes two synthetic generated shell commands under tests/; they are not delivered as source files. Optional isolated shell regression: python tests/test_encoder_shell.py --kit <matched local kit> --vmlinux <matched linked ELF>. It verifies actual local binary digests but replaces physical dispatch with synthetic mocked transport. An optional private prior gate/native replay argument is supported by the tests, but no replay is included.

Offline results: exact candidate PowerShell AST, synthetic stage/nonce/mask ordering, canonical current gate/END with ring rotation, synthetic vendor delta forward and reject cases, strict native decoder and encoder parser and shell tests all passed. This does not establish R16 physical function, encoding bitstream, public MediaCodec output or stability on the phone.

Do not use placeholders, modify markers to retry, or mix R15 vendor/runtime KOs with R16 RAM. Do not infer hardware qualification from these source files.
