/* Copyright 2026. SPDX-License-Identifier: MIT
 * Private entry points for exact R5 libdrm call sites.
 * x28 is a private per-call flag, not an externally exposed ABI: both
 * callers preserve their original x28 and never otherwise use it.
 */
.text
.p2align 2
.global flame_open
.type flame_open,%function
flame_open:
    stp x29,x30,[sp,#-32]!
    mov x29,sp
    mov x28,xzr
    bl orig_opendir
    cbnz x0,.Lreturn
    bl orig_errno
    ldr w8,[x0]
    cmp w8,#13              /* EACCES */
    b.eq .Lmaybe_app
    cmp w8,#1               /* EPERM */
    b.ne .Lnull
.Lmaybe_app:
    /* Android regular appId 10000..19999. MULTI_USER_RANGE = 100000.
     * Never probe a second index in root/system/HAL or isolated UID ranges.
     * Preserve original errno if this UID is outside the intended scope. */
    stp x0,x8,[sp,#16]
    bl orig_geteuid
    movz w8,#0x86a0
    movk w8,#1,lsl #16
    udiv w9,w0,w8
    msub w0,w9,w8,w0
    mov w8,#10000
    sub w0,w0,w8
    cmp w0,w8
    b.hs .Lrestore
    adr x0,.Lclass_path
    bl orig_opendir
    cmp x0,#0
    cset x28,ne
    b .Lreturn
.Lrestore:
    ldp x0,x8,[sp,#16]
    str w8,[x0]
.Lnull:
    mov x0,xzr
.Lreturn:
    ldp x29,x30,[sp],#32
    ret
.size flame_open, .-flame_open

.global flame_device
.type flame_device,%function
flame_device:
    /* In the ordinary successful path, execute the exact original
     * process_device with all argument registers untouched. */
    cbz x28,.Lforward
    mov x9,x1
    ldrb w8,[x9],#1
    cmp w8,#'c'
    b.eq .Lcard
    cmp w8,#'r'
    b.ne .Lreject
    adr x10,.Lrender_suffix
    b .Lprefix
.Lcard:
    adr x10,.Lcard_suffix
.Lprefix:
    ldrb w8,[x10],#1
    cbz w8,.Lfirst_digit
    ldrb w11,[x9],#1
    cmp w8,w11
    b.ne .Lreject
    b .Lprefix
.Lfirst_digit:
    ldrb w8,[x9],#1
    sub w8,w8,#'0'
    cmp w8,#9
    b.hi .Lreject
.Lmore_digits:
    ldrb w8,[x9],#1
    cbz w8,.Lforward
    sub w8,w8,#'0'
    cmp w8,#9
    b.hi .Lreject
    b .Lmore_digits
.Lforward:
    b orig_process_device
.Lreject:
    mov w0,#-1
    ret
.size flame_device, .-flame_device

.Lclass_path:
    .asciz "/sys/class/drm"
.Lrender_suffix:
    .asciz "enderD"
.Lcard_suffix:
    .asciz "ard"
.p2align 2
.global flame_end
flame_end:
.section .note.GNU-stack,"",%progbits
