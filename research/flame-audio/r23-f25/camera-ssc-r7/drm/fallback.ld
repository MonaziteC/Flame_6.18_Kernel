/* Exact addresses in ec7c62f2... R5 vendor/lib64/libdrm.so */
ENTRY(flame_open)
SECTIONS {
  . = 0x19cf0;
  .text : { *(.text) }
  /DISCARD/ : { *(.comment) *(.note.*) *(.eh_frame) }
}
orig_errno = 0x198b0;
orig_opendir = 0x199e0;
orig_geteuid = 0x19a30;
orig_process_device = 0x11530;
