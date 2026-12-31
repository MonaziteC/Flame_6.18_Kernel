.text
.global _start
.type _start,%function
_start:
 bti j
 mov x29,xzr
 mov x30,xzr
 mov x0,sp
 mov x1,xzr
 adr x2,main
 adr x3,arrays
 b __libc_init
.section .rodata
.balign 8
arrays: .zero 64
