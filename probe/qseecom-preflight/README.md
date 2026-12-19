# QSEECom DMA-BUF import preflight (not in the boot path)

Implements one **ordinary-world** step of a future port: resolve a dma-buf FD
once, check a nonempty byte extent against the exported buffer's declared size
without overflowing, and keep the same reference until the caller releases it.
The caller serializes the zero-initialized state and may borrow its buffer only
during that lifetime. It is not a general mapping, DMA-pin, or privilege token.
Releasing an empty state is a no-op; an occupied state cannot be overwritten.

The actual V17 ACK `Module.symvers` exports GPL `dma_buf_get` and
`dma_buf_put` from namespace `DMA_BUF`. The helper intentionally contains
only those two imports. No component links this object into the boot image.
A future caller must bring the usual module namespace declaration when required.

In [Google's 5.15 QSEECom candidate][qseecom], the first step of
`qseecom_dmabuf_map()` acquires the descriptor before any attachment. The
future port should use the validated reference there, **instead of**
reopening the same FD through `qseecom_vaddr_map()` or another helper. Known
length-bearing call sites to review individually:

* `__qseecom_set_sb_memory()`, reached from `qseecom_register_listener()`:
  precheck the declared `sb_size` before attachment. Review the actual
  registered span separately, since the original uses the mapped SG length.
* `qseecom_set_client_mem_param()`: precheck `sb_len` before attachment;
  keep its user-pointer checking and retain the smaller mapped-span check.
* `qseecom_load_app()` / `qseecom_load_external_elf()`: precheck the image
  extent before attachment; keep MDT and image format/signature verification
  in the original path. No helper validation authenticates the input.

This does **not** replace `mem_buf_dma_buf_copy_vmperm`,
`mem_buf_dma_buf_exclusive_owner`, `mem_buf_dma_buf_set_destructor`,
(or any of the QTEE SHMBRIDGE/SCM backends). Exported size is not a promise
about the mapping's SG layout or which VM owns its pages. In particular
`dma_buf_put` is not a remote bridge-revocation callback. No secure DMA
address, auth outcome, or missing provider is inferred. Do not enable
a HAL, change its outward error mapping, or remove Keymaster's wait on
the strength of this check.

## Tests

```sh
python3 probe/qseecom-preflight/test-range.py
make -C /path/to/prepared/ack O=/path/to/prepared/out \
    ARCH=arm64 LLVM=1 M="$PWD/probe/qseecom-preflight" qsee-dmabuf-range.o
nm -u probe/qseecom-preflight/qsee-dmabuf-range.o
```

The host harness compiles the actual C source unchanged, under undefined-behavior
sanitization, with controlled `dma_buf_get/put` stubs. The kernel check only
builds an ARM64 object; it does not register a device, build a loadable module,
touch firmware, or establish desktop boot.

[qseecom]: https://android.googlesource.com/kernel/msm-modules/securemsm/+/dcea3cb53d2e4950ae7afe99afc8754077f7453f/qseecom/qseecom.c
