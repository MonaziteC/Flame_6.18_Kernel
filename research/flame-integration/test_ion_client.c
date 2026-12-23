// SPDX-License-Identifier: Apache-2.0
// Link the real libion client against a host-only model of the Flame ioctls.
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdarg.h>
#include <string.h>
#include <sys/ioctl.h>
#include <ion/ion.h>
#include <linux/ion_4.19.h>
#include "flame-ion.h"

static int deny_write, writable, opens;
int __wrap_open(const char *path, int flags, ...) {
    assert(strcmp(path,"/dev/ion")==0 && (flags & O_CLOEXEC));
    ++opens;
    writable = (flags & O_ACCMODE) == O_RDWR;
    if (writable && deny_write) {
        errno = EACCES;
        return -1;
    }
    return 42;
}

// Use the driver's actual descriptors, request dispatcher and heap checks.
// Only kernel services and DMA backing are host substitutes.
#include "ion_layout.inc"
struct file { int f_mode; };
struct dma_buf { struct file *file; };
static struct file backing;
static struct dma_buf buffer = { &backing };
static int installs;
#define FMODE_WRITE 2
#define __user
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define min_t(type,a,b) ((a)<(b)?(a):(b))
#define u64_to_user_ptr(v) ((void *)(uintptr_t)(v))
#define copy_to_user(dst,src,n) (memcpy(dst,src,n),0)
#define copy_from_user copy_to_user
#define IS_ERR(b) ((b)==NULL)
#define PTR_ERR(b) (-EOPNOTSUPP)
#define get_unused_fd_flags(flags) ((flags)==O_CLOEXEC?43:-EINVAL)
#define dma_buf_put(b) assert(0)
#define put_unused_fd(fd) assert(0)
#define fd_install(fd,f) do {assert((fd)==43 && (f)==&backing); ++installs;} while(0)
static struct dma_buf *allocate(const struct flame_allocation *req) {
    return flame_request_ok(req->mask,req->flags,req->len) ? &buffer : NULL;
}
#include "ion_dispatch.inc"

int __wrap_ioctl(int fd, unsigned long cmd, ...) {
    assert(fd==42);
    va_list args;
    va_start(args,cmd);
    void *data = va_arg(args,void *);
    va_end(args);
    struct file file = { writable ? FMODE_WRITE : 0 };
    long result = ion_request(&file,(unsigned int)cmd,(unsigned long)data);
    if (result >= 0) return (int)result;
    errno = (int)-result;
    return -1;
}

int main(void) {
    _Static_assert(sizeof(struct ion_new_allocation_data)==24,"allocation ABI");
    _Static_assert(sizeof(struct ion_heap_query)==24,"query ABI");
    for (deny_write=0; deny_write<2; deny_write++) {
        opens=installs=0;
        int fd=ion_open(), count=0, out=-1;
        assert(fd==42 && ion_is_legacy(fd)==0);
        assert(ion_query_heap_cnt(fd,&count)==0 && count==2);
        struct ion_heap_data desc[2] = {0};
        assert(ion_query_get_heaps(fd,2,desc)==0);
        assert(desc[0].heap_id==27 && desc[1].heap_id==19);
        int rc=ion_alloc_fd(fd,4096,0,1u<<27,0,&out);
#ifdef EXPECT_WRITABLE
        if (!deny_write) {
            assert(opens==1 && rc==0 && out==43);
            assert(ion_alloc_fd(fd,4096,0,1u<<19,1,&out)==0);
            assert(ion_alloc_fd(fd,4096,0,1u<<27,1,&out)==-EOPNOTSUPP);
            assert(installs==2);
            continue;
        }
        assert(opens==2);
#else
        assert(opens==1);
#endif
        assert(rc==-EACCES && out==-1 && !installs);
    }
}
