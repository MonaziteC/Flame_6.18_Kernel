/* SPDX-License-Identifier: Apache-2.0
 * Verifiable instruction source; addresses relative to exact R10 DSO.
 * Existing frame, stack and LSDA retained. No external code cave.
 * Only restore-path actual ambient_light/proximity objects get a single
 * subscription; all other objects execute original count/timeout.
 */
.text
/* Generate word stream for changed block at 0x59014. */
.globl flame_reset_path_words
flame_reset_path_words:
    ldr x8, [x19]
    adr x9, . + (0x98430 - 0x59018)
    cmp x8, x9
    adr x9, . + (0x99a18 - 0x59020)
    ccmp x8, x9, #4, ne        /* if first matched then Z=1; else second */
    csel w21, w26, w21, eq     /* target one subscription; stock sixty otherwise */
    movk w28, #0xee6, lsl #16 /* stock 250000000 ns low16 already set */
    b.ne . + (0x589f8 - 0x59030)
    mov w28, #0x80000000      /* target 2147483648 ns actual callback wait */
    b . + (0x589f8 - 0x59038)
/* Branch here instead of original reset flag clear, after real destruction. */
    ldrb w9, [sp, #0x2c]      /* actual matching SUID callback flag */
    cbnz w9, . + (0x5905c - 0x59040)
    tbz w28, #31, . + (0x5905c - 0x59044) /* unrelated original path */
    stlrb w26, [x8]           /* actual object reset byte remains true */
    mov w0, #110              /* ETIMEDOUT on no matching actual UID */
    adr x1, . + (0x2296c - 0x59050)
    bl . + (0x95920 - 0x59054) /* existing __throw_system_error@plt, real unwind */
    brk #0                    /* noreturn, never enter resumed success */
    stlrb wzr, [x8]           /* existing reset clear on matching callback */
    b . + (0x58bac - 0x59060)
/* Individual patch words placed at their original entry addresses. */
.globl flame_reset_path_redirects
flame_reset_path_redirects:
    b . + (0x59014 - 0x589f4)
    b . + (0x5903c - 0x58ba8)
    nop                      /* skip only duplicate stderr success log */
/* Second small block at 0x58fec, formerly duplicate initial stderr log.
 * Accurate reset-success summary: target 1 - remaining, others 60 - remaining.
 * Main Android and ASH logs are not skipped.
 */
.globl flame_reset_count_words
flame_reset_count_words:
    mov w9, #60
    tst w28, #0x80000000
    csel w9, w26, w9, ne
    b . + (0x58bd8 - 0x58ff8)
.globl flame_reset_count_redirects
flame_reset_count_redirects:
    b . + (0x58fec - 0x58bd4)
    nop /* skip duplicate initial stderr log at 0x589a8 */
