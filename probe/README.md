# Flame V18 handoff engineering build

Pixel 4 (flame), unlocked, original bootloader fastboot and active slot B only.
Temporary U-Boot and ACK 6.18 boot. The archive contains no replacement vendor image.
System partitions remain read-only. Data and metadata are temporary. Do not flash.

This path releases early CDC before Android init. With previously authorized Android USB debugging, Probe.ps1 accepts only the same boot ID under enforcing policy. LastBoot.ps1 can correlate retained records if the original OS makes them available. Missing evidence is unknown. This is separate from the develop CDC-only experiment.

The kernel includes the linear ABGR8888 simpledrm patch. The existing PixelOS vendor still needs a compatible graphics stack and functional QSEECom services. No desktop acceptance or on-device validation is implied.

The workflow checks the generated DT, SPI modules and synthetic ARM64 PID1 transition. Neither the dummy HCD nor a replacement Keymaster is installed.

Only the exact stock slot-selected read-only VFAT modem firmware rule is retained for Android mount_all. This does not start the modem remote processor or prove that firmware files or QSEECom are available.
