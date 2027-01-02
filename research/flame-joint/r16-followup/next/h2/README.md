# R16C2 H2 FBD dispatch

The H1 device run completed 24 matching AVC decoder frames with matching timestamps and one END. The first 640x480 AVC encode returned eight inputs but zero frames. The log contained eight HFI 0x221008 completions of 76 bytes rejected against the 100-byte decoded-frame minimum. An encoder release END was recorded separately. No encoded stream, ordinary app decode or HEVC success is inferred.

Apply fbd.patch to the R16 source overlay at the ACK root. Preserve the matched R16 .config, 6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint, Clang 19.1.7 and vmlinux build ID f2b9c2f2d64466e5e330bae604c53c0f95af6f3e. Build drivers/media/platform/qcom/venus/venus-core.ko as an in-tree module. Keep the existing decoder, encoder and gate. The new early size check uses the compressed prefix only for FBD. After live session lookup the guard requires at least 72 bytes for encoder, 100 for decoder, aligned size and known direction.

Run python3 test_dispatch.py PATH_TO_PREPARED_VENUS_DIRECTORY [PRIVATE_KERNEL_LOG]. This compiles guard fragments and actual HFI layouts for 257 sizes including the observed lengths. No hardware payloads are replayed. The reviewed core matches H1 BTF, modinfo, all 187 imported symbol versions and 65 exported CRCs. Only hfi_process_msg_packet changed size among 271 text symbols.

Run python3 build_overlay.py H1_DIRECTORY BUILT_CORE NEW_OVERLAY_DIRECTORY to validate the private inputs and update the host pins. The builder intentionally accepts only the exact reviewed artifact. Run the existing offline review on the merged tree. Do not reuse an active H1 hardware session. H2 has no physical encoder result or public encoder admission.
