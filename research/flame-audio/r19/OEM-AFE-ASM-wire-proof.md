# Flame OEM ADSP AFE and ASM exact private reply framing

Source-only independent review of the authorized original read-only vendor firmware.
No binaries, calibration values, raw firmware bytes, device operations or DSP sends
are included. The matching original ELF32 Hexagon firmware identity was verified
against the previously authorized MVM proof (MDT SHA256
de1845023fd1cfeb89798557faba70f168b820175b0004cdbe85c2718faf4c66;
code segment b10 SHA256 f43c2de5f0994d1a7e289351625a8e976ebc6f54f82d8c6eadc8dfd8aa055b80).

## Actual OEM allocator and BASIC response

The OEM APR allocator at b001a1b4 sets the transport packet extent to its
actual payload length + 0x20 and creates version 1, 8-word (32-byte) header.
The wrapper b001a48c sets the real descriptor message-type bits and peer,
port, original token, opcode. Its send counterpart retains the actual
allocated packet size. Its generic command-close BASIC response producer
b001a660..b001a6f8 sets 0x110e8, CMD_RSP type 1, original command/status
(8 bytes), reverses the actual request route and passes the original token.
Exact response: field 0x0181, packet size 40, payload size 8.

The patch accepts this exact OEM form only in existing private strict
AFE and ASM BASIC response paths, with their preexisting exact opcode,
token, domain/services, reversed ports, status and real transaction rules.

## ASM dedicated response and event

* ASM shared-memory MAP response 0x10d93: b04f3cbc calls b0043814,
  the same original MAP response helper used by CORE. b0043878 specifies
  message type 1; b0043890 length 4; b0044528 calls the OEM APR allocation
  wrapper. b0043994..399c writes the actual mapping handle, and
  b0043a68/b0044500 sends that same allocated packet. Exact 0x0181 / 36 / 4.
  The actual existing private MAP/UNMAP parser still demands a nonzero
  dedicated mapping handle, and BASIC success is not a dedicated MAP reply.
* ASM WRITE_DONE_V2 0x10d99: both b04e71c8..b04e7220 and
  b0515f9c..b0516008 create a type 0 (EVENT), 16-byte descriptor with
  original token, peer reversed, original address/handle fields and
  status. The first calls the OEM alloc-send wrapper b04e7490 and the
  second calls that same APR service command directly.
  Exact 0x0081 / 48 / 16.
  The real current private WRITE parser still requires successful queue
  proof, exact original address/handle, zero terminal status and only
  one matching completion. RUN still uses the exact BASIC response only.

## AFE dedicated GET_TEMP V2 response

The public matching original kernel stock q6afe.c q6afe_get_params_v2()
sets payload_size to sizeof(param_hdr_v1) + param_size, and the original
apr_audio-v2.h describes status plus the parameter header and data. Our
existing exact GET_TEMP request has data length 384 and a 12-byte
parameter header, hence payload_size 396. The firmware's normal in-band
V2 producer b00251e4..b0025448 receives that very field, and b0025480 sets
the parameter header reserve to 12. At b00254dc..b00254e0 it allocates
12 + requested payload_size(396) + status(4) = 412 bytes. The descriptor
b002550c..b0025524 supplies exact response opcode 0x10106 and type 1 to
the same OEM allocator. The initialization b0025558..b002557c explicitly
zeros all 408 bytes immediately after status before module output.
At b00252e8 the actual module data starts after the parameter header;
b0025414 sets the actual returned parameter header size. The final sender
b002566c..b0025690 updates only the status and sends the same allocation
via the direct APR send command; no resize or change to header extent.
Thus the exact OEM response for this request has 0x0181, wire size 444,
payload size 412. The accepted 400-byte status/header/data ABI remains
unchanged: only the first 400 bytes are copied, and only if the exact
trailing 12 bytes remain zero. A nonzero tail is rejected, never treated
as another module or evidence of health. The existing actual per-unit
calibration status/size/module/parameter/R/Z/flags parser still checks
the real first 400 bytes, and physical feedback/amp guard remains
independent. Existing v0 400-byte behavior remains unchanged.

These exact forms were statically established in the original firmware;
no claim of successful live CORE/AFE/ASM/PCM or audible sound is made.

## Tests

* Exact R18 source git apply --check on only q6afe.c and q6asm.c.
* Actual ACK 6.18 ARM64 flags compile both changed q6afe.o and q6asm.o
  with zero warning/error output.
* 327,799 extracted production-function UBSan host checks:
  all 65,536 header words for each of 5 response shapes, plus actual
  callback behavior for valid and invalid OEM/v0 replies, exact 12-byte
  zero tail handling, wrong body extent, wrong token/peer/ports/opcode,
  nonterminal MAP/GET Basic status, zero mapping handle, real RUN queue
  state, exact WRITE address/handle/status and duplicate completion.
  Test fixtures contain no device/user calibration data.
