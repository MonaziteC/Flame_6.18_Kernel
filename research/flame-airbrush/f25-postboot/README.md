# Airbrush after-desktop STATUS ONLY (F25 / merged-r2)

This is not an accelerator bring-up. The shipped host tool performs no
physical operation: no PON toggle, no GPIO write, no I2C probe or reset, no
device or module bind/load, no PCIe enumeration, no DDR or DMA activation.
The prior experimental physical-ID option is deliberately removed.

## Why a disabled controller may have a driver attribute

The combined kernel registers `flame_abc` unconditionally at subsys_initcall
level via `pci_register_driver(&ab_driver)`. The earlier PCI postcore initcall
registers the PCI bus. In exact ACK 3dd93d5f1d92, drivers/pci/pci-driver.c
copies `drv->groups` to `drv->driver.groups`, and drivers/base/driver.c
registers the driver and creates its attribute groups even if it has no
claimed PCI device. Therefore the driver-level
`/sys/bus/pci/drivers/flame_abc/{identify,pmic_result}` can exist without
enumeration or endpoint probe. Exact release-config ARM64 Kbuild object
SHA256 `198291871049fe2a9300042b3f18beeb899a711201dd6c7e7b9672f834aeacd3`
contains `.initcall4.init`, both attributes and the registration function.
The matching DT **must** keep host, PHY and profile disabled. Actual sysfs
availability remains a device observation, not a compiled guarantee.

The manual kernel experiment checks GPIO descriptors and attempts rollback;
however, default-disabled host pinctrl is not automatically applied and its
electrical settings and rollback quarantine are not fully established.
A root-capable script, a valid lock, or a visible sysfs attribute alone
does not authorize writing that attribute. Debugfs register observations
cannot establish all live PMIC electrical fields. Physical ID work belongs
to a later separately reviewed experimental kernel path, not this package.
Do not enable PCIe to try to make this status tool work.

## Maintainer: build and exact status lock

Use the exact reviewed merged-r2 Airbrush source and final integrated Flame
DT. Preserve the matched existing external GENI I2C driver from the working
R11/R12 baseline. The test-only ACK object configuration enabled GENI for
compile coverage; do not install a competing built-in beside that module.
Keep the standard candidate and release lock schema unchanged.

Only after a real final kernel link (not a partial relocatable object) and
packaging of the matching Image and reviewed exact DT, generate an independent
status lock. This helper supports the relocatable Kbuild ARM64 ET_DYN image
and verifies the Linux ARM64 header/entry, driver functions, notes section,
and version banner against the actual raw or GZIP Image bytes. It rejects
ordinary shared objects. The full release manifest still must pin the actual
kernel/Image/DT/vendor/loader and all artifacts independently.

```sh
python3 Check-Airbrush-AfterBoot.py --make-id-pin /exact/vmlinux /exact/Image.gz /exact/sm8150-google-flame.dtb 6.18.39-EXACT-RELEASE
```

Save the JSON as separate `airbrush-lock.json`; provide its independently
computed SHA-256 and pin the file in the existing release manifest. Full
board DT fingerprints exclude only /chosen and top-level memory, preserving
all other node properties and ownership. If this final kernel does not
contain the driver or the actual Image/DT cannot be proven, do not generate
a lock. Never use fixture ELF/digests in any shipped lock.

## Windows (Python 3)

After the integrated runtime has reached a stable Android desktop:
```powershell
.\Check-Airbrush-AfterBoot.cmd
```
The tool requires one authorized Pixel 4 flame. It does not root the device,
change SELinux, mount debugfs, or restart Android. It reports status,
not functional Airbrush acceptance. `unavailable`/ `absent` means no
accessible attribute/adapter or no such interface in the running kernel.
A previously cached identity is explicitly not a fresh test.
An independently verified status lock can be checked with optional
`--airbrush-lock-sha <independent lock SHA256>`; mismatch is reported and
returns failure without altering anything. An old physical-action flag is
rejected as an unknown argument before opening ADB.

Boot UUID and system_server PID/start time are checked at start and end to
avoid mixing records across soft restarts. Nothing here proves DDR training,
bus mastering, Neural Core, face unlock, HDR+ or DMA.

## Offline tests

```sh
python3 -u test-afterboot.py --dtb /exact/compiled-safe.dtb
bash test-pin.sh /path/to/clang /path/to/ld.lld /path/to/llvm-objcopy /exact/compiled-safe.dtb
```
The first uses the actual status CLI with a disposable mock ADB and verifies
zero device writes across valid and negative cases, including removal of the
previous physical flag. The second uses artificial ARM64 ET_EXEC and ET_DYN
kernel-shaped fixtures solely to exercise Image/ELF binding and rejects
objects, ordinary DSOs, non-function labels, corrupted boot Image, or wrong
release. These fixtures are not real device readiness evidence and must
never populate a production lock.
