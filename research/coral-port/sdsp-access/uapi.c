/* Compare the exact pinned user and kernel interfaces on the arm64 target.
 * This object is never run and performs no ioctl.
 */
#include <stddef.h>
#include <stdint.h>
#include <sys/ioctl.h>
#ifdef SDK
#include "fastrpc_ioctl.h"
#define INVOKE fastrpc_ioctl_invoke
#define MAP fastrpc_ioctl_mem_map
#define UNMAP fastrpc_ioctl_mem_unmap
#else
#include ACK_FASTRPC_HEADER
#define INVOKE fastrpc_invoke
#define MAP fastrpc_mem_map
#define UNMAP fastrpc_mem_unmap
#endif
_Static_assert(sizeof(void *) == 8, "target must be AArch64");
_Static_assert(sizeof(struct fastrpc_invoke_args) == 24, "invoke args");
_Static_assert(offsetof(struct fastrpc_invoke_args, ptr) == 0, "ptr");
_Static_assert(offsetof(struct fastrpc_invoke_args, length) == 8, "length");
_Static_assert(offsetof(struct fastrpc_invoke_args, fd) == 16, "fd");
_Static_assert(offsetof(struct fastrpc_invoke_args, attr) == 20, "attr");
_Static_assert(sizeof(struct INVOKE) == 16, "invoke");
_Static_assert(offsetof(struct INVOKE, args) == 8, "invoke args pointer");
_Static_assert(sizeof(struct MAP) == 64, "map");
_Static_assert(offsetof(struct MAP, vaddrin) == 16, "vaddrin");
_Static_assert(offsetof(struct MAP, length) == 24, "length");
_Static_assert(offsetof(struct MAP, vaddrout) == 32, "vaddrout");
_Static_assert(sizeof(struct UNMAP) == 48, "unmap");
_Static_assert(offsetof(struct UNMAP, vaddr) == 8, "unmap vaddr");
_Static_assert(sizeof(struct fastrpc_ioctl_capability) == 28, "cap");
_Static_assert(FASTRPC_IOCTL_INVOKE == 0xc0105203UL, "INVOKE");
_Static_assert(FASTRPC_IOCTL_INIT_ATTACH_SNS == 0x5208UL, "SENSORS attach");
_Static_assert(FASTRPC_IOCTL_MEM_MAP == 0xc040520aUL, "MEM_MAP");
_Static_assert(FASTRPC_IOCTL_MEM_UNMAP == 0xc030520bUL, "MEM_UNMAP");
_Static_assert(FASTRPC_IOCTL_GET_DSP_INFO == 0xc01c520dUL, "DSP_INFO");
