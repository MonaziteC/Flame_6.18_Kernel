Flame R8 Camera Hotfix (uses existing R7 kernel/boot kit)
R8 actual query confirmed the first hardware AVC/HEVC encoders have no profiles
and reject every real Camera2 preview size. The only changed vendor file is
/etc/media_codecs_c2.xml: disable the 3 unavailable QTI hardware AVC/HEVC
encoders. Software encoders, existing decoder/audio entries, services and
manifest, actual camera HAL, all sensors, SELinux and R7 kernel stay unchanged.
This is not a Venus hardware encode/decode implementation.

R7 original vendor SHA256:
be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53
R8 generated vendor SHA256:
22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24
Exact R7 boot image remains 4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8.
No new kernel: uname remains f25-r7. Keep existing Flame-R7 folder/kit intact.

1. Unzip all files to platform-tools\Flame-R8. Do not overwrite Flame-R7.
2. PowerShell in platform-tools:
   Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
   powershell -ExecutionPolicy Bypass -File .\Flame-R8\Flash.ps1 -BuildOnly
   It normally finds the R7 vendor in Flame-R7; if asked, supply exact R7 .img.
3. Connect only the phone. Run one command at a time and stop on error:
   .\adb.exe reboot bootloader
   .\fastboot.exe getvar product
   Confirm product: flame
   .\fastboot.exe set_active a
   .\fastboot.exe reboot fastboot
   .\fastboot.exe devices -l
   .\Flame-R8\01-Flash-R8.cmd
   Confirm FLASH-F25-CAMSSC-R8. Writes ONLY vendor_b and returns to bootloader.
   .\fastboot.exe set_active b
   .\Flame-R8\02-Boot-R8.cmd
   Boot uses exact existing R7 kit, no new RAM files.

4. On desktop check sound and auto rotation. Open Google Camera ONCE,
   attempt preview/photo. Do not run the full R7 capture again. Runtime
   capabilities can be confirmed with .\Flame-R8\Query-R8.cmd ;
   this is the same small read-only query, no root, no install, no camera open.
   Send its TXT and say whether the viewfinder/photo worked.
5. If needed, from A fastbootd run .\Flame-R8\Restore-R7.cmd (RESTORE-R7)
   then set_active b and use original R7 boot. No writes to A vendor, system,
   physical persist, or boot partition. R7/R8 have exactly the same RAM kit.

CHRE/Oslo and Venus are independent research. This hotfix is not a proven
fix for the previously observed userspace restart. The old massive crash
buffer/test loop is intentionally not used here.
