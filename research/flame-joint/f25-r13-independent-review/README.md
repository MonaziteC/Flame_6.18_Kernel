# R13: independent ABI and split-BTF source audit

These two read-only scripts are independent of the packaging implementation. Both run using local build inputs only; neither requires ADB, fastboot, or a physical device. They print JSON to stdout. The four-file whitelist is these two scripts, this README, and SOURCE-SHA256SUMS. No private input archive, actual build outputs, logs, device data or keys are part of this checkpoint.

Inputs:

- Original private R11 proof ZIP retained by the owner (its module ABI metadata is used as a historical comparison); no upload or repository copy is necessary.
- Actual complete R13 linked Kbuild output from the reviewed R13 source recipe. It must use the preserved configuration and exact R13 release, not an R11 module set with retagged versions.
- Actual R13 external output trees, eight early modules and one manual Venus gate. No modules are loaded.
- GNU readelf 2.44 and real libbpf 1.5.0 (with split and distilled BTF relocation APIs); Python 3.12 used in the cross-audits.

For the previously verified exact R13 build:

```sh
sha256sum -c SOURCE-SHA256SUMS
python3 independent-abi.py ORIGINAL_R11.zip R13_OUT --early R13_EARLY_OUT --late R13_LATE_OUT
python3 validate-split-btf.py R13_OUT R13_EARLY_OUT R13_LATE_OUT
```

The kernel-only stage can be reviewed with `independent-abi.py ORIGINAL_R11.zip R13_OUT --kernel-only`. An alternate local libbpf installation path can be passed to `validate-split-btf.py` using `--libbpf PATH`.

Expected offline result: 108 modules (99 in-tree plus 8 early and 1 manually loaded Venus gate), 5,829 module CRC records (5,361 + 427 + 41), no changed import counts against the R11 reference, unchanged complete Module.symvers hash, 108 split-BTF validations including 9 genuine relocations of distilled bases, and valid anonymous `kheaders.ko` zero-local-string BTF. For this exact R13 linked output, the BTF script pins the unstripped vmlinux whose SHA-256 was determined during the actual build. Recreating the build may produce different kernel bytes, e.g. due to a fresh signing key; do not edit provenance or silently substitute another ELF to make a check pass.

Passing these checks proves the corresponding static ABI and BTF evidence only. It does not prove actual module loading, suspend stability, public hardware MediaCodec, GCam, or Airbrush hardware activity.
