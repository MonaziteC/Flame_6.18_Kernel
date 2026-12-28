# R18: exact original Flame ADSP response producer audit

Read-only static analysis of the existing authorized local original vendor firmware. No firmware execution, no live DSP commands, no raw private binary or calibrated content retained here. Same original input identity as `OEM-MVM-CVD-wire-proof.md`: adsp.mdt SHA-256 de1845023fd1cfeb89798557faba70f168b820175b0004cdbe85c2718faf4c66; original executable adsp.b10 SHA-256 f43c2de5f0994d1a7e289351625a8e976ebc6f54f82d8c6eadc8dfd8aa055b80 (mapped at 0xb0000000).

## APR dispatch and allocator
- `0xb0019a20` decodes internal opcodes; the actual jump table at `0xb05b08f8` has index = opcode low byte - 0xd5. Internal 0x110db index6 -> `0xb0019acc` -> `0xb001a48c` allocate packet; 0x110dc index7 -> `0xb0019ad8` -> `0xb001a53c` allocate/copy/send; 0x110dd index8 -> `0xb0019ae4` -> `0xb001a660` END_COMMAND. Internal 0x110d7 index2 -> `0xb0019a64` calls `0xb0019fe8` direct packet send.
- As independently proven for CVD, `0xb001a1b4` writes header version=1, words=8 (0x81) and total=body+32; `0xb001a48c` changes only message type bits, writes actual routing/token/opcode. `0xb0019fe8` updates extension metadata but does not recode header extent before transport.

## CORE normal three-step terminal replies
`0xb0510ca0` dispatches real APR packet opcode; `0xb0510cf0` selects high byte 0x129; `0xb0510d8c` reads actual table at `0xb0719de8` indexed by low byte minus five. Exact entries `0xb0719e60=0xb0511590` (REGISTER 0x12923), `0xb0719e64=0xb05115cc` (MAP 0x12924), `0xb0719e6c=0xb0511674` (UNMAP 0x12926).

**MAP dedicated response 0x12925:** `0xb05115cc` loads 0x12925 and invokes `0xb0043814`. Its instructions `0xb0043860..0xb0043898` set response type1, reverse exact original request address/ports, preserve token, set body length4, allocate via `0xb0044528` -> 0x110db -> same allocator. `0xb0043994..0xb004399c` writes actual map handle word to the allocated packet's payload. `0xb0043a5c..0xb0043a68` send via `0xb0044500` -> 0x110d7 -> direct transport. Thus exact CMD_RSP header 0x0181, packet36, payload4, dedicated nonzero handle still required. No generic success can attest map.

**UNMAP:** dispatch `0xb0511674` uses r3 preloaded at `0xb0510dd8` with real function `0xb0043b18`. `0xb0043b74..0xb0043b7c` stores original request and actual release result; `0xb004453c` -> 0x110dd -> `0xb001a660` END_COMMAND.

**REGISTER:** mapped branch `0xb0511590..0xb0511f30` resolves original requested calibration mapping; `0xb0512438..0xb051268c` obtains actual mapping pointer and joins validation at `0xb0511b3c`. `0xb05121d4..0xb05123e0` validates records. `0xb0512770..0xb05127b4` performs actual topology add, then successful final record at `0xb051274c..0xb051275c` reaches `0xb05129c0` setting status zero. Error paths preserve actual returned error. The shared terminal flow `0xb051296c..0xb0512470..0xb0512900` stores original request/status; `0xb051290c` calls `0xb0512b0c` -> 0x110dd -> same END_COMMAND.

**Exact generic BASIC:** `0xb001a660..0xb001a6f8` checks original command type, sets dedicated opcode 0x110e8 (`0xb001a684`), type1 (`0xb001a6ac`), reverses original request routing and ports, copies request token, places untouched command opcode and genuine status as 2 u32 (`0xb001a6c8..0xb001a6d0`), sets body8 and invokes `0xb001a53c` (`0xb001a6d4`). Therefore REGISTER and UNMAP terminals exact 0x0181, pkt40, body8; match actual echo and nonzero status handling. Do not interpret UNKNOWN/malformed as release; retain all existing owner/epoch/token/peer gates and no speaker permission.

## ASM shared helpers
- ASM MAP specialized opcode 0x10d93 at `0xb04f3cbc` calls identical actual `0xb0043814` MAP helper, so exact 0x0181/36/4 actual nonzero handle. Adjacent ASM UNMAP at `0xb04f3cd0..0xb04f3ce4` calls `0xb0043b18` -> exact END_COMMAND BASIC 0x0181/40/8.
- Both ASM WRITE_DONE V2 producers confirmed event type0 with payload16: `0xb04e71b4` literal 0x10d99, `0xb04e71c8..0xb04e7220` builds reverse original request routing/token and exact four-word response, `0xb04e73d0` calls `0xb04e7490` -> 0x110dc -> allocator. Second path `0xb0515f88` same response literal, `0xb0515f9c..0xb0516008` creates exact type0/body16 and directly uses 0x110dc. Thus exact `0x0081`, pkt48, payload16, preserve existing actual echo/one-time token and buffer-lifetime validation.

## Scope
Only these opcode-specific additional wire envelopes are established. Do not enable arbitrary APR extension size/type or infer ACK from transport success. Preserve original accepted v0 path and every other current safety check. Actual on-device frames not yet captured; this is exact OEM producer evidence, no live audio test or fabricated status/handle.
