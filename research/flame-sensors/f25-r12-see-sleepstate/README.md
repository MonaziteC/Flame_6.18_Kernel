# R12 independent SSC SEE sleepstate compatibility candidate (revised)

Source-only against exact R11 ACK. Restore downstream Pixel 4 SM8150 AP awake bit 12 in outbound sleepstate (clear before suspend, 10–10.5ms preparation, restore on post including abort), and inbound sleepstate_see rising bit 0 with 200ms wake event; explicit physical board opt-in. Other remote edges unchanged. No forced SSR, permanent wakelock, fake sensor or Android framework change.

Peer review identified an existing generic SMP2P cached-slot hazard across a remote SSR. This revision makes the new SEE wake observation rescan the bounded actual inbound SMEM allocation, accept only one current exact name, and recheck count/name/value before acting. Generic unrelated cached entries remain unchanged; no claim of validating all incoming SMP2P messages.

`patch -p1` against R11. For host fixture place patched source under work/drivers/soc/qcom/smp2p.c adjacent to fixture.py and fixture.c, then run python3 fixture.py. Actual extracted-code ASan/UBSan tests cover 100 PREPARE/POST pairs plus invalid scope, edge, stale, moved/duplicate, truncated and count17 cases; ordering checks pass. Actual ARM64 target compile passed; DTB unchanged from previous reviewed revision, decompiled board-only changes. Independent final source and object review passed.

Patch SHA256 9590048fd3272cd40be36f7544b7c522d0d8c4a9257e93e4073588aca4d1437b; actual ARM64 object 9e4385036b654d4612b11b744a602abb82f6577e7fe4eb29a93ca8c257565c9c; DTB a83215d75a1b865e1a81814544a32bef753b7adaec238f88e6bafde5644dbba3. No device or full integrated kernel proof yet. This is a stock compatibility companion, not a substitute for the separate FastRPC freezer fix.
