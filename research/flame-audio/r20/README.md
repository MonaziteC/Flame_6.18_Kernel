# Flame R20: actual stock Stage5 DMA aperture and normal USB2 session

R19 device evidence established genuine native HAL, OEM assets/SMEM, real
original read-only calibration metadata, actual MVM CVD, original loader,
registered type39, dedicated local DMA ownership and ADSP ready. The first
CORE MAP returned -EREMOTEIO at step50 with no accepted map handle or
REGISTER/UNMAP. The remote attempt was consumed and retained unknown.
The firmware's exact pool3 top-page rejection and the real ACK top-down
IOVA allocator establish a strong potential cause; the actual R19 IOVA
and raw DSP status were not exported and are not claimed known.

Only the original dedicated calibration supplier narrows its normal DMA
API streaming/coherent mask to 29 bits and pre-attach per-device bus cap
(no widening of an existing cap). The exact stock 4.14 whole-page IOVA
window is [0x10000000,0x1ffff000), last inclusive 0x1fffefff, not the
nominal entire 29-bit range. Actual attached SG must be one aligned page
wholly within that original window and current retained cap. No SPI/SID,
manual map, physical-address construction, global IOMMU change, or
security bypass. Immutable marker identifies code only; bounded extent
category, exact send, and actual matched BASIC scalar status are logged,
never addresses/handles/tokens/calibration data.

## Stage5 original protocol conformity

Same proven OEM request/reply contract: exact MAP40 (pool3/1/property0,
actual dedicated IOVA exact OEM tag, whole 4096 allocation), actual nonzero
matching MAP handle, REGISTER36 (same mapped region/handle, genuine original
V3 payload 4060), UNMAP24 (same exact handle), real matched terminal ACK,
local attachment release, then genuine normal HAL type39 tagged ticket.
Only this actual current owner, provider/generation and all three tokens
can authorize future normal calibration. Existing OEM v1 precise reply
framing is retained unchanged. The original stock driver's earlier
DEREG_ALL is a *global* custom-topology operation; actual firmware can make
other active custom topologies inactive, not just entries for this owner.
Original caller does not verify that return and no MAP or REGISTER parser
requires it. The fresh one-shot normal registration must not arbitrarily
clear all other possible owners. Real rejection/duplicate/ambiguous result
stops and retains resources; no second attempt or invented readiness.

Additional exact stock compatibility: topology-only AFE23 and ADM9 allow
the original loader's zero (unspecified) sample-rate metadata, while
actual AFE common, ADM mapped data and PCM still must prove 48000. Explicit
unavailable echo endpoint 0xffff only on protected exclusive normal RX
ADM OPEN_V5. R19 normal clean standby protection retained entirely.

USB: actual read-only PM8150B PRESENT provider feeds the fixed USB2 peripheral
wrapper's standard QSCRATCH session-valid/UDC handling through the new
board phandle. No charger parameter/state/IRQ writes, host role or forced
synthetic PRESENT; real supplier lifetime and normal hardware notification.
Charging/AOD/haptic configuration, R17 vendor and original RAM loader/ramdisk
remain; only the proven USB board-node DTB difference and reviewed code
changes are permitted. Kernel config unchanged.

Reproduce on exact R19 ACK source (plus two explicit existing USB driver /
binding source baseline entries in the 106-file manifest):

    sh apply.sh /path/to/ACK
    sh tests/run.sh /path/to/ACK

Offline source tests use hardware-neutral mocks, actual ARM64 builds and
QEMU fixture. They do not prove a physical speaker, DSP memory reachability,
real USB reconnect or two actual successive playback cycles. No raw private
firmware/calibration/user logs included.
