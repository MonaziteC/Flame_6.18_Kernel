# Packed RAW10 frame integrity follow-up (source-only, OFF)

Apply the patch after libcamera v0.5.2 plus 0001..0003 in `../libcamera-experiment/`. Patch SHA-256 `604e1be8cdfb2814bf32c62ba140afbc0b7ce0a8fff34bdf973cc0148939df1a`.

A physical rear IMX363 stream has delivered four consecutive full-size optical packed pBAA RAW10 frames. The expected example is 4032x3024, row stride 5040, payload 15240960 bytes. This is not proof of Camera2.

The follow-up verifies input bytesused and complete RAW row/frame layout, preserves invalid/cancel metadata instead of converting a bad frame into successful NV12 output, and fails closed on DMA_BUF_SYNC start/end errors. Host tests using the actual production debayer passed six positive (full-size, cropped, padded, all Bayer orders and shared/separate FDs) and nine negative cases. Android ARM64 NDK r28c API35 incremental DMA allocator, DebayerCPU and simple pipeline objects compiled and the libcamera.so linked successfully. Experimental library SHA256 `06b9c641fb805ad8a04bc54b225950907cc369097c6395442f23c5cfccce802b`.

Only source and synthetic tests; NOT an Android Camera HAL/provider or a deployable vendor image. No user camera data/logs, no binary or firmware. The actual Mapper5 adapter/provider, native fences/strides and device APIs remain to be integrated and validated; no system or vendor image edits here.
