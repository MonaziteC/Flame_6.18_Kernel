# Flame IMX363 powered CCI control programming receipts

Apply 0001-flame-imx363-program-receipts.patch only against the actual
R15 sensor source (drivers/media/i2c/imx363.c SHA256
092512e7f615be08e3e8cce24eb913caa67c8417418d132c08bf70f42d969a3a).
The tracepoints record actual pre/post ktime_get_ns, existing register
programming/control values, result, streaming phase and stream generation.
Cached/deferred controls produce no successful hardware trace receipt.
Digital gain records the aggregate result of the four existing writes.
No new I2C operation, readback, hardware state or physical exposure claim is
introduced. Disabled tracepoints do not expose these data automatically.
This is a diagnostic timing primitive necessary for later optical SOE/latch
matching, not proof of applied exposure or authentic calibration.

Real ARM64 kernel object compiled against the same pinned ACK R15 build
flags with -Werror, SHA256
98e5e6bac8bc7700e1685e01f1ef71a2b5ec21eaf9dc345d93b192b47902124d.
Both tracepoint symbols were present in the object. No kernel image,
firmware, physical trial, proprietary calibration or device data is included.
