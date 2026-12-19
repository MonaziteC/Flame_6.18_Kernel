# V18 read-only HIDL observation

The authorized USB capture adds three independent status fields to `V18LIVE`:

| Field | `1` | `0` | `unknown` |
|---|---|---|---|
| `listeners` | `vendor.sys.listeners.registered` read as `true` or `1` | Explicitly `false` or `0` | Empty, denied, or unrecognized |
| `km40_default` | `android.hardware.keymaster@4.0::IKeymasterDevice/default` in the hardware service manager's registration snapshot | The valid snapshot lacks that exact instance | No valid snapshot |
| `km41_strongbox` | `android.hardware.keymaster@4.1::IKeymasterDevice/strongbox` in the same snapshot | The valid snapshot lacks that exact instance | No valid snapshot |

A valid snapshot includes the manager's own `android.hidl.manager@1.0::IServiceManager/default` registration. An empty list can mean SELinux denied enumeration, not that either Keymaster service is absent. These fields record visibility, not whether a cryptographic operation would succeed. VINTF declarations and init process states are not registration evidence. They do not affect boot or the desktop acceptance criteria.

The unchanged PixelOS image has no verified built-in list-only shell command for this. The V18 host collector does not install, copy, or run a tool from writable storage. It can observe the two instances if a compatible engineering Android build already includes the optional `/system/bin/flame-v18-hidl-list` from this directory (Soong target `m flame-v18-hidl-list` with this directory in the corresponding platform source tree). This target is not included in the V18 boot kit. With no such binary, no access, no manager readiness, or timeout, these two fields remain `unknown`. Do not change permissions to obtain the values.

[`IServiceManager::list()`](https://android.googlesource.com/platform/system/hwservicemanager/+/cd8480e8c6bb073b55ee4b42bb1bca4f9be28d52/ServiceManager.cpp#478) enumerates registered services without invoking the HALs. Android's [`lshal list`](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/cmds/lshal/ListCommand.cpp#644) instead obtains each enumerated HAL reference. In a race with an unregistering service, that [`get()` can request a lazy start](https://android.googlesource.com/platform/system/hwservicemanager/+/cd8480e8c6bb073b55ee4b42bb1bca4f9be28d52/ServiceManager.cpp#250), so it is not a substitute. No raw property value, registry dump, identifier, HAL debug metadata, or key material is sent to Windows.

Host regression from repository root: `python3 probe/test_usb_capture.py` and
`c++ -std=c++17 -Wall -Wextra -Werror probe/hidl-observe/test_snapshot.cpp -o /tmp/flame-snapshot-test && /tmp/flame-snapshot-test`.
