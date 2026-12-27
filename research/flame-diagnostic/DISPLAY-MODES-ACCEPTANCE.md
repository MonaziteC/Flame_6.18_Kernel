# Flame native DSI mode-enumeration gate

## Observed vs. not yet established

On the bootable eda2fbe integration, the connected native DSI connector has
two entries in its sysfs modes attribute, both named `1080x2280`, and the
Android framework exposes one physical refresh rate near 90 Hz. Sysfs mode
names do not include the refresh rate. The 45, 30 and 22.5 Hz render rates are
divisors of 90 Hz, not proof of a 60 Hz panel scanout. The 60 Hz render category
in Android is also not a physical mode.

The unchanged kernel timings in 0012 are 1140 x 2328 total, with clocks
238852 and 159235 kHz, respectively. 0012a preserves native 90 Hz and uses
the committed host rate when the panel prepares. Do not change clocks, DCS
commands, flags, or preferred mode on the assumption that equal names cause
deduplication. The current physical mode and physical switching must remain
separate from the enumeration test.

## Read-only ioctl snapshot (replaces missing modetest)

The new helper uses Linux DRM UAPI `DRM_IOCTL_VERSION`,
`DRM_IOCTL_MODE_GETRESOURCES`, and `DRM_IOCTL_MODE_GETCONNECTOR` only, opening
the MSM primary device read-only. It never requests DRM master, enables client
caps, forces connector reprobe (nonzero count_modes), accesses a framebuffer
or EDID, or makes a commit. It works alongside SurfaceFlinger if the normal
device permissions allow it. Do not change SELinux or device permissions to
make the test pass.

Build with Android NDK r28c (or compatible UAPI headers):

```sh
"$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang" \
  -std=c11 -O2 -static -Wall -Wextra -Werror \
  research/flame-diagnostic/drm_modes_readonly.c -o drm-modes-readonly
```

Host self-test (needs DRM UAPI headers):

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror \
  research/flame-diagnostic/drm_modes_readonly.c -o drm-modes-host
./drm-modes-host --self-test
```

The self-test mocks two native modes with the same name and different
clocks; it is not a physical display test. The device binary is a separate
diagnostic file, not a reason to rebuild or flash the boot kit or vendor.

From Windows PowerShell, after the user has authorized ADB root, copy the
standalone binary to a temporary location. Confirm the native primary node
from `/sys/class/drm`; it may not always be card1.

```powershell
adb root; adb wait-for-device
adb push .\drm-modes-readonly /data/local/tmp/drm-modes-readonly
adb shell chmod 700 /data/local/tmp/drm-modes-readonly
adb shell /data/local/tmp/drm-modes-readonly /dev/dri/card1
adb shell 'dumpsys SurfaceFlinger | grep -A8 -E "displayModes="'
adb shell 'dumpsys display | grep -E "mSupportedModes=|supportedModes \[|mAmbientLuxValid=|mLightSensor=null"'
```

Measure both ioctl-returned modes independently: expected pixel clocks
238852 and 159235 kHz, 89.9997 Hz and 59.9999 Hz, normal non-3D flags, and
90 Hz alone preferred. The helper's output must contain two modes on the
connected DSI connector before blaming HWC. If device permission denies
access, record that outcome; do not stop or replace the live composer.

Also identify the **actual** installed composer and version before drawing
conclusions from upstream. Read-only checks:

```powershell
adb shell 'service list | grep -Ei "graphics.composer|SurfaceFlinger"'
adb shell 'dumpsys SurfaceFlinger | grep -A8 -E "displayModes="'
adb shell 'logcat -d -s drmhwc:I hwcomposer-drm:I | grep -Ei "Disabling display mode|Failed.*mode|config group|hotplug" | tail -n 40'
```

The AOSP composer service's own `dumpsys` output may contain only
composition statistics, not the config list. Do not create a second Composer
client or restart the existing client while diagnosing live display state.

## Source audit and next decision

Reference implementation: Android 17 r1 drm_hwcomposer:

* [DrmMode.cpp](https://android.googlesource.com/platform/external/drm_hwcomposer/+/refs/tags/android-17.0.0_r1/drm/DrmMode.cpp):
  equality compares fields including clock and refresh, not name.
* [DrmConnector.cpp](https://android.googlesource.com/platform/external/drm_hwcomposer/+/refs/tags/android-17.0.0_r1/drm/DrmConnector.cpp)
  `UpdateModes` queries KMS and deduplicates equal modes.
* [HwcDisplayConfigs.cpp](https://android.googlesource.com/platform/external/drm_hwcomposer/+/refs/tags/android-17.0.0_r1/hwc/HwcDisplayConfigs.cpp)
  assigns mode configs, filters unsupported 3D, and removes sub-1 Hz
  duplicates in the same group.
* [HwcDisplay.cpp](https://android.googlesource.com/platform/external/drm_hwcomposer/+/refs/tags/android-17.0.0_r1/hwc/HwcDisplay.cpp)
  `SetConfigGroupsForActiveConfig` establishes seamless groups with an
  atomic TEST_ONLY. Modes failing the seamless test stay in separate groups,
  rather than becoming disabled solely for that reason.
* [SurfaceFlinger.cpp](https://android.googlesource.com/platform/frameworks/native/+/refs/tags/android-17.0.0_r1/services/surfaceflinger/SurfaceFlinger.cpp)
  `loadDisplayModes` creates mode entries from all returned HWC modes.
* [LocalDisplayAdapter.java](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-17.0.0_r1/services/core/java/com/android/server/display/LocalDisplayAdapter.java)
  imports SF modes and does not discard different physical refresh rates
  merely because their groups differ.

ACK's GETCONNECTOR also matches clocks when removing equivalent modes.
The 60 and 90 Hz clocks are sufficiently different that none of these
deduplication rules should collapse them. The actual prebuilt composer may
differ from the reference tag; inspect the real mode list instead of treating
the tagged sources as evidence of the installed binary.

Decision table:

* Only one mode in ioctl snapshot: investigate kernel mode validation
  before altering HWC.
* Two distinct modes in ioctl, one in SF: investigate actual HWC
  enumeration/config filtering or stale config caching. Do not advertise
  unsupported capability, force a hotplug, or rename modes as a workaround.
* Both modes in SF and framework, separate groups: enumeration passes, but
  seamless switching is not established. Do not force a common group:
  0012a still initializes the panel through the ordinary full modeset.
* Ambient EQ requires a real ALS and color temperature sensor delivered
  through the functioning sensor HAL; no successful mode-enumeration result
  establishes Ambient EQ.
