# F15 socket permissions: source-only strict repair evidence

Use the actual F15 exact vendor CIL digest 5caaf89425af5d550d19e1f1b7f40f70923b5f15f60afdac20c6ad8d018f7cdc.
The immutable F6 image contains both unchanged executables (subsequent F7/F15
replay only modifies other exact ranges). No binary or proprietary contents
are included in this review. The analysis is local and read-only.

* Bluetooth ELF sha256
  2fc39f2afbd1d5b3a6f706042d9c268ac1a39816a40949d665a05859c8247024.
  One imported ioctl call site (PC 0x355c): request 0x400448ca, fd opened
  at PC 0x3538 by socket(AF_BLUETOOTH=31, SOCK_RAW|SOCK_CLOEXEC, HCI=1).
  ACK include/net/bluetooth/hci_sock.h defines HCIDEVDOWN _IOW('H',202,int).
  Only xperm lower-16 0x48ca, preserving existing ioctl base and
  getopt/setopt/shutdown permissions. No need for generic socket ioctl.
* rmt_storage static ELF sha256
  2c661470e2fc207d507ad9184da546d5fb6a1a2d143f331a0e97c3a98c867619.
  The main path invokes open QRTR socket: 0x4007a8->0x400b44->0x400b60.
  Args AF_QIPCRTR=42, SOCK_DGRAM=2, protocol 0. Static direct ioctl
  syscall locations are libc TCGETS 0x5401 and generic ioctl wrapper
  whose five direct callers pass SIOCGIFNETMASK 0x891b, SIOCGIFINDEX
  0x8933, SIOCGIFNAME 0x8910, SIOCGIFCONF 0x8912 (twice). These are
  ordinary libc helper paths far beyond the application text and are
  not proven QRTR calls. Do not grant these commands/classes. This is
  not a proof of all indirect libc path reachability.
* Actual platform CIL contains policycap extended_socket_class. ACK
  security/selinux/hooks.c selects BLUETOOTH_SOCKET/QIPCRTR_SOCKET for
  these two families with that capability. Preserve original
  qipcrtr_socket base ioctl rights and stock xperm range c300-c305.
  Delete only generic socket ioctl for the two processes. Keep other
  existing rules, and restrict Bluetooth class as above. This narrows
  permissions relative to the existing broad legacy rules.

Strict independent compile of all exact split CIL inputs using
secilc35 -m -M true -c 35; no neverallow checking disabled.
Baseline 14 checks failed, of which 4 were socket neverallowx (6
offending allow diagnostics). The isolated three-line edit removed
exactly those 4 checks. Remaining 10 inherited ordinary violations
still failed; exit 255; no output binary policy. Do not ship policy
or vendor image from this experiment.

Runtime gate after all strict issues independently corrected: preserve
existing BT start/reconnect/adapter operation and QRTR/RMTFS modem
service. Do not extrapolate a working radio solely from static binary
and policy checks.
