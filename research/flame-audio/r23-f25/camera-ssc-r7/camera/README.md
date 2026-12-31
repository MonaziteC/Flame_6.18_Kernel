# Flame R7: genuine preview-size coverage and fixed video template

Target only the exact R6 vendor-only HAL, SHA256
2e6bee2167cb07daaaa15057702a57552f8736d9b8495a46e7d3cb7d34695ed4.
The proposed R7 HAL is SHA256
86aba4ede3ccce184eb601c09833f0f55f36484dd0a5507b0c9980648d814dca,
1,092,976 bytes. Keep the existing rear ISP, provider, Mapper5, libcamera,
audio, security and system images unchanged. Do not truncate the new file;
preserve original owner/mode and SELinux label on the new vendor.

## Diagnosis

The supplied Google Camera process exception occurs in viewfinder size selection
when its filtered list of already-enumerated preview sizes is empty. The exact
installed package was analyzed privately. No APK or reverse-engineering
artifact is included. Add genuine 1024×768 preview and other standard aspect
ratios so the same camera can satisfy app-specific size selection. Do not invent
front/RAW/AF/OIS/flash/higher FPS, hardware codec capability, or a private vendor
tag. The runtime app blacklist and hardware encoder response remain phone checks;
this candidate cannot guarantee that all filters accept a size.

The R5 HAL independently changed duplicate AE FPS pairs into one [18,18] pair,
but the video template still read the following two integers. In R6 ARM64 code
0x4c290 advances the metadata-data pointer 8 bytes. R7 instead takes the real
pair. Both paths were executed against identical test metadata with sentinels.

## Actual data path

The original CameraCapabilities size-vector constructor preserves all 6 old
entries plus 8 additional real downscaled outputs: 800×600, 960×720, 1024×768,
1440×1080, 1920×1440, 960×540, 1024×576 and 1600×900. Existing
initializeStreamConfigurations still inserts its actual 4024×3024 full output
and uses this same vector for private, YUV and JPEG configurations. All 45
format/dimension pairs go through the genuine supportsStream and existing
min-frame-duration/stall-duration generator. The 18fps timing model, no RAW
capability, R5 geometry, orientation and JPEG capacity stay unchanged.

The HAL captures full-resolution NV12. FlamePostProcessor crops and scales to
each requested even output with its actual plane addresses, strides and lengths.
All new sizes fit. 4:3 uses a 4024×3018 centered even-aligned crop; 16:9 uses
4024×2262. Both NV12 and NV21 and the existing real JPEG encoder work for these
dimensions in offline tests.

## Exact-binary reproduction

Run python3 patch_hal.py path/to/R6-camera.msmnile.so new-output.so.
The script hash-locks the input, checks the 12 original instruction words, adds
the read-only size table at the end of the original R segment by inserting
0x4000 file bytes, and adjusts affected ELF file offsets, never any loaded
virtual address. Reverse-normalizing the listed instruction words, table
insertion and ELF file-offset metadata recovers every R6 byte. Symbol values,
sizes, imports/exports, versions, relocations, SONAME and dependencies match
exactly. The initializer uses the existing allocation, memcpy and destructor
registration imports; records true begin/end/capacity. The static metadata
data capacity is increased to 4096 bytes to avoid its historical one-doubling
resize limit. No executable segment has been expanded or added, no new
dependency or symbol, no W+X segment.

The source-equivalent patch describes the size/timing changes against existing
v0.5.2 Flame Android 0001..0006 source. It also represents R5's already-issued
single-pair change in source and adds defensive guards for a full source rebuild.
It is not a claim that recompiling this source alone reproduces the exact ELF:
preserve R4/R5 geometry and all subsequent exact patches on source rebuild.

## Verification

* Install pinned unicorn==2.1.4 in py and run
  PYTHONPATH=py python3 verify_hal.py known-R6-camera.msmnile.so new-output.so.
  Actual extracted AArch64 constructor, VIDEO template, postprocessor configure
  and supportsStream machine code execute with allocation/copy/equality and empty
  format-map boundaries mocked. All 45 stream checks and invalid raw/odd/
  out-of-bounds/stride refusals pass. This is not a boot/full Android HAL emulator.
* Run bash test-media.sh /path/to/patched/libcamera-0.5.2 deps.
  This compiles prior real flame_nv12_scale.cpp and flame_nv12_jpeg.c with
  public host libyuv and libjpeg. Tests use nonuniform synthetic input, independent
  expected crop+scale, NV12 versus NV21, different padded Y/UV strides, data
  and tail canaries, invalid layouts, actual JPEG header/dimension/4:2:0 decode,
  out-of-space rejection and ASan/UBSan for all 15 sizes. No real photo is read.
* Mapper5 stays unmodified: genuine nonprotected CPU-write allocations only;
  real stable-C metadata checks validate actual dimensions, layout and release
  fences. The tests exercise mapper-shaped synthetic plane lengths and real
  scaling code. Actual Android buffer allocation/lock, Google Camera shutter
  and saved/decode JPEG remain handset acceptance requirements.

The included verify-hal.log and media-fixture.log record observed gates. No
logs from the user, private settings, original APK or decompiled app code are
included in this development source deliverable.
