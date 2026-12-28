# R16 original calibration container compatibility

Only the original, verified regular factory `persist/audio/audio.cal` storage container compatibility changes: actual observed 32-byte original storage and the native 24-byte form are accepted. Stock ARM32 OEM libcirrusspkrprot (Build ID `855af5a437d570750eee90134fc4dc02`) uses one 24-byte item at offset zero and forwards that same item via native ioctl222; no trailing bytes are consumed. The real file identity/physical readonly original partition, exact extent pin, normal HAL credentials, byte-for-byte native prefix comparison and all existing protection/feedback gates remain mandatory. No user calibration file, original vendor binary or device logs are included here.

R15+AOD is the exact base (including already validated charging and AOD). No DTB/config/vendor changes. R16 is RAM-only. `apply.sh ACK` checks the complete previous 98-file manifest, applies the reviewed delta, and verifies all final source hashes. The matching Windows scripts check the immutable kernel ABI capability and require actual live logging before the one-shot normal HAL initialization. See `R16-NORMAL-WINDOWS.md`.

Offline gates: actual ARM64 target and complete Image/DTB linked successfully; exact unchanged config and DTB; matched prior QEMU fixture passed, 8 original ramdisk modules/420 CRC imports matched; both images passed probe layout, kit contract, SHA checks. Production native-container host extraction tests cover 156 scenarios; Windows fixtures cover 41 scenarios. These are not a claim of real audible output.

```sh
python3 test-native-container.py /path/to/integrated/ACK
python3 test-windows.py
```
