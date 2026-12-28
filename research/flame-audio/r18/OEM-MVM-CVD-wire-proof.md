# R17 CVD -EPROTO: exact OEM ADSP response wire proof

Static examination of the user's existing original read-only vendor ADSP firmware. No firmware execution, modification or publication of raw binary/calibration content. No hard-coded version is proposed in the driver.

## Input identity
- adsp.mdt, 7820 bytes, SHA-256 de1845023fd1cfeb89798557faba70f168b820175b0004cdbe85c2718faf4c66
- adsp.b10, 7949192 bytes, SHA-256 f43c2de5f0994d1a7e289351625a8e976ebc6f54f82d8c6eadc8dfd8aa055b80
- adsp.b11, 695328 bytes, SHA-256 f226f95ae0928a1cd6b4a9c648acbd931af9ce895a2fe7eed7a875f4167eb67b

MDT is ELF32 Hexagon (e_machine 164, e_flags 0x66). Program header 10 maps code at virtual 0xb0000000; header 11 maps initialized data at virtual 0xb0795000. Existing code disassembled using local LLVM Hexagon decoder.

## Producer proof
The dispatch table at VA 0xb06494d4 selects the 0x78 command handler at 0xb02cb67c. There is one literal 0x11379 response opcode in the disassembled executable firmware segments.
- 0xb02cb67c–0xb02cb694 derives remote routing and copies request token.
- 0xb02cb698–0xb02cb6a4 sets dedicated response opcode 0x00011379 and response message type 1.
- 0xb02cb6a8–0xb02cb6b4 sets actual service address, source port zero, reversed destination routing.
- 0xb02cb6b8–0xb02cb6c8 writes response opcode, genuine initialized data pointer at VA 0xb07af747, and payload byte count 4. At that exact address in original b11, the four bytes are a nonempty printable ASCII version with an actual NUL terminator (no invented value).
- 0xb02cb6c4 calls internal APR alloc-send wrapper 0xb02c755c, dispatch command 0x000110dc. Its jump table at 0xb05b08f8 selects 0xb0019ad8 -> 0xb001a53c.

## Actual header construction
0xb001a53c creates allocation descriptor; 0xb001a598 calls 0xb001a48c, which calls 0xb001a1b4 with payload size.
- 0xb001a22c computes total byte size = payload size + 0x20.
- 0xb001a254 computes header word = (total byte size << 16) OR 0x81; 0xb001a25c stores it into packet.
- 0x81 means APR protocol version 1, header size 8 words = 32 bytes, no reserved bits.
- 0xb001a4e4–0xb001a4fc changes only message type bits 8..9 to actual descriptor type. For CVD type 1, final header field is 0x0181.
- 0xb001a500–0xb001a52c writes service addresses and ports, original token, and dedicated opcode.
- 0xb001a5b0–0xb001a5c4 obtains header length from actual header and copies only payload bytes at its end.

Thus actual producer generates 0x0181, 36-byte packet, 32-byte header, 4-byte payload.

Send path 0xb001a434 -> 0xb0019fe8 checks (header & 0x8f) == 0x81 at 0xb001a008–0xb001a010; updates genuine extension metadata (sequence at header+0x14 and timestamp at +0x18) at 0xb001a01c–0xb001a028; and does not change header field before dispatch. 0xb001a0d0 -> 0xb001a944 passes same packet pointer and pkt_size read at offset+2 to domain transport callback. There is no fake padding or guessed extension in consumer. We did not capture actual live frame bytes; R17 immediate matching-response EPROTO corroborates the static producer evidence.

## Relation to real failure
R17 real logs show -EPROTO twice, not timeout. Current code reaches -EPROTO after matched peer/token and expected opcode when envelope/string invalid. Firmware proves a genuine NUL-terminated 4-byte version. R17 required APR v0/5 dwords, rejecting OEM extended APR v1/8-dword response.

## Precise correction, accepted by root
Keep old v0/5-word behavior and add only proven exact v1/8-word command-response header (0x0181).
- Dedicated VSS_IVERSION_RSP_GET (0x00011379): header 0x0181, total36, payload4, actual nonempty printable NUL within payload.
- BASIC_RSP_RESULT: same 32-byte allocator header, total40 and exact8-byte command/status, command must be VSS_IVERSION_CMD_GET; zero status is never dedicated response or authorization. A nonzero genuine status remains error.
- Continue matching MVM/ADSP source, APPS destination, zero ports, untouched unique transaction token, valid epoch; late/unrelated/control messages ignored; no fallback or hardcoded version. No voice session, DMA, calibration or speaker actions. No accepting arbitrary version/extension/payload sizes.
- ACK router already validates total packet size, strips exact header words and passes only payload to MVM callback. Do not alter global APR transport or its parsing rules.
- Record bounded matched response metadata and reason only, never version strings or raw payload. Keep normal HAL, vendor, AOD, storage and SELinux unchanged.

Official host ABI corroboration:
- https://android.googlesource.com/kernel/msm-extra/+/98d37a6d54976cde696ffe97ddcc0b7a73f4daf2/include/dsp/q6voice.h (GET/RSP IDs, 31-byte NUL version)
- https://android.googlesource.com/kernel/msm-extra/+/refs/tags/android-r-preview-1_r0.7/ipc/apr.c (stock APR receives v0 or v1 and processes header size)
