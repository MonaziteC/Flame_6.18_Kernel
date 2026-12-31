# F25 R7: bounded Android sensor probe (public NDK)

This is only an ordinary-shell diagnostic, not a vendor service, APK, sensor
HAL, policy change or source of synthetic readings.

R6 supplied 37 hardware-facing sensor entries and genuine ordinary-shell
callbacks for all six standard physical types, but both R6 probe windows
terminated prematurely at a normal drained queue. AOSP
[frameworks/base native/android/sensor.cpp](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/native/android/sensor.cpp)
implements ASensorEventQueue_hasEvents with a zero-time poll, checks revents
before nfd==0, and reports -1 for a normally idle fd. Calling it between each
read in a live queue is wrong for this purpose. Also
[SensorEventQueue.cpp](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/main/libs/sensor/SensorEventQueue.cpp)
uses a private receive buffer independent of fd readiness.

R7 uses one public NDK looper per main thread, distinct identifiers for each
fresh queue, actual INPUT readiness and hard ERROR/HANGUP/INVALID detection.
A normal empty batch (0/EAGAIN/EWOULDBLOCK) ends only the drain, and EINTR
retries within a monotonic bound. Continue pending buffered events after
the fixed work-burst cap without waiting on another fd edge. The measurement
interval is at least five seconds after registrations in each window, with
30-second process alarm unchanged. Additional-info events if enabled are
drained but do not count as samples. Failure or early stop never passes the
window. New window_status lines distinguish completion and timing from data.

No change to which 14 public types are tried, public type/handle matching,
boottime freshness, numerical validity, monotonic event order or genuine
motion requirements. For this handset's TMD3702V proximity, a single FAR
event or small FAR jitter no longer passes: each window needs observed fresh
near <= 0.5 cm and far >= 4.0 cm with a value change. ALS needs real change.
This is an acceptance criterion, not an invented reading or calibration.
Constant valid pressure is allowed; report insufficient span or stimulus
independently. The old summary labels motion_core_both_passes and
physical6_both_passes and exit codes 0/4/2 are preserved. Do not call a
sensor physically calibrated, or a screen-off wake/gesture/radar validated,
just because these tests pass.

Build from this directory with the Android NDK r28c:
    ANDROID_NDK_HOME=/path/to/android-ndk-r28c sh build.sh

Host fixtures exercise the actual Linux socketpair poll semantics and the
same bounded window algorithm used by the arm64 executable, including
zero/EAGAIN, uninterrupted measurements, pending internal bursts, EINTR,
saturated streams, and real error/hangup/clock failure paths. Data fixtures
exercise strict matching, finite/timestamp/index criteria and proximity
jitter rejection. Tests are synthetic controls only; no generated values are
reported as device samples. The target ELF is linked only to public system
libandroid/libdl/libc. This version has not run on the handset yet.

The original R6 events remain genuine evidence; this fix changes future
diagnostics, not past measurements.
