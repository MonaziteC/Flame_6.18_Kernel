# Fix of the omitted SMEM board attributes after first direct-image test

The first real F18+Coral smoke test showed hw_platform=OEM but
platform_version, platform_subtype_id and platform_subtype unavailable.
The exact image's extracted probe.dtb has SHA-256
738ea66cf0687b6d394ef22e7ea2326b41284675d478a6df3059b03680e43397.
fdtget of the DT root returned:
    compatible: google,floral-sm8150 qcom,sm8150
    model: Google Pixel 4
    qcom,board-id (hex): 61e05 0

The original patch checked only 'google,flame', which is the DTS name,
not its actual compatible. Its board gate therefore never entered the
new helper. This is a confirmed omission in the first code review, not
a speculative change to firmware, permissions, or SMEM identity data.
The corrected gate matches the exact shipped model and compatible, puts
its OF node reference, and does not substitute a DT property for any
numeric SMEM field. Existing OEM/SMEM version/size gates remain intact.

## Apply strictly after the existing board ABI patch (02)
* Replay and verify historical F18 first, then the existing 02 SSC ABI
  patch previously recorded in SSC-ABI-EVIDENCE.md. Do not change
  historical R17/F18 manifests; do not put these into automatically
  applied patches/drivers. Camera and FastRPC changes do not change
  these two source files.
* Verify the two input files (these are the exact first candidate):
  drivers/soc/qcom/socinfo.c
  0f5d9eed422c7d880bba5fcd22521da3c57e1927ae2f1778e5d4ac854948f4b3
  drivers/soc/qcom/socinfo-flame-ssc.h
  d4678b8d8e5ce2d3f93ed35ff6e05cb3090b624a56c53195ac86469df4c63619
* Apply only socinfo-flame-ssc-gate-fix.patch after git apply --check.
  Patch sha256 ef3c48079921878018c851707ed454950e81fc0c63f0598b73774c6de3dca0f5.
* Post-check two output files:
  drivers/soc/qcom/socinfo.c
  5dff08ea7492ed844592d72f416ae56a9e1050c6bfb22988d83882bfb31b7884
  drivers/soc/qcom/socinfo-flame-ssc.h
  03a6f93b6c314517e1b89ac928c8d7627b5e9aa52d3af6f79598e34722d9f135

## Independent validation
git apply --check passed against true F18+Coral candidate; replay in
the isolated two-file fixture matched both output hashes. Actual
ARM64 f18+Coral Kbuild clang command from out/drivers/soc/qcom/.socinfo.o.cmd
compiled successfully into a separate object (SHA 3b9ccf9246aa44f83a2fcd0ba8a8a6c0dec77ce220340823bcb1055245cfde68).
No write to shared source or build output was made.

Compile test-ssc-r2.c against the post-patch header. Obtain the model
and compatible strings from the exact image's DTB with fdtget and pass
them as arguments to the test. The executable is asserted to accept
the real DTB values and reject a Coral XL model, unrelated compatible,
missing model and missing root. Node references are balanced.
The test also passed 29,917 original boundary cases for v0.4/v0.6,
unknown/truncated/OEM/OOM/no write and preserved prior attributes.
The older R17 socinfo host test passed all 8,329 prior cases.
Test source sha256 529ffb5f180a7f9ca5693509b60848a230eb6f23fccf9fdd3770ed272c95b3c0.

This fixes the observed gate bug. It does not establish that the
particular hardware's SMEM version and subtype actually meet the
required v0.4/v0.6 bounds until the next integrated device test.
It does not establish sensors or Soli function. No additional device
reboot is justified solely for this check: test as part of next bundle.
