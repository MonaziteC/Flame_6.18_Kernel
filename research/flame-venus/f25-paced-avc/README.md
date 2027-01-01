# Venus AVC paced-input experiment

Apply 0001-paced-split.patch with patch -p1 in a disposable copy of
f25-r12-c2-first-au. Preserve all original R12 object and image pins. This
changes the decoder layout, so rebuild all consumers before any target work.
No registration or changes to the original local acceptance script.

The previous mock returned an empty dequeue while the input queue was off.
ACK videobuf2-core.c __vb2_wait_for_done_vb can return EINVAL in that state.
Under a strict mock a tick after one queued AU triggered dqbuf_output errno 22.
The precise R11 device ioctl remains unknown. The new decoder defers dequeue
until STREAMON. Four queued AUs still start immediately. A tick at least
50 ms after the first complete AU starts a partially filled queue. This
threshold is experimental, not a latency guarantee. EOS still starts early.
The original R12 local proof must continue to demonstrate four prequeued AUs.

Accept either the original combined configuration or two separate single
Annex-B SPS then PPS buffers, capped at 64 KiB total. Like the original work,
both callbacks wait for matching hardware input dequeue. No support claimed
for arbitrary avcC, midstream parameter changes, secure video or HEVC.

Host reproduction uses the original fixture generator, common headers from
f25-codec2-mmap/0001 and run-host-portable.sh (final run used -O0).
The tests use real decoder code with mock device and C2 interfaces.

ASan/UBSan passed 21 first-AU cases, two 24-frame input replays with
original per-AU bytes and callback order, and 22 legacy cases. Slow-start
tests observed 1, 2 and 3 queued AUs. The immediate path kept 4. The original
public cold-boot model passed its 9 host cases. No target ELF produced.
R11 replay passed the pinned R12 audit-base, including inode 3295 and
the full directory inventory. All seven pinned vendor library digests match.
