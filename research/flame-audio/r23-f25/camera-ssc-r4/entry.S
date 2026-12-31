// No C++ constructors, fini handlers or TLS. Pass zeroed Bionic structors.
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
 sub sp,sp,#64
 stp xzr,xzr,[sp]
 stp xzr,xzr,[sp,#16]
 stp xzr,xzr,[sp,#32]
 stp xzr,xzr,[sp,#48]
 mov x3,sp
 bl __libc_init
 brk #0

