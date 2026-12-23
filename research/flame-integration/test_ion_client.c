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

int __wrap_ioctl(int fd, unsigned long cmd, ...) {
    assert(fd == 42);
    va_list args;
    va_start(args,cmd);
    void *data = va_arg(args,void *);
    va_end(args);
    switch ((unsigned int)cmd) {
    case ION_IOC_HEAP_QUERY:
        ((struct ion_heap_query *)data)->cnt = 2;
        return 0;
    case ION_IOC_NEW_ALLOC: {
        struct ion_new_allocation_data *r = data;
        if (!writable) {
            errno = EACCES;
            return -1;
        }
        if (!flame_request_ok(r->heap_id_mask,r->flags,r->len)) {
            errno = EINVAL;
            return -1;
        }
        r->fd = 43;
        return 0;
    }
    default:
        errno = ENOTTY;
        return -1;
    }
}

int main(void) {
    _Static_assert(sizeof(struct ion_new_allocation_data)==24,"allocation ABI");
    _Static_assert(sizeof(struct ion_heap_query)==24,"query ABI");
    for (deny_write=0; deny_write<2; deny_write++) {
        opens=0;
        int fd=ion_open(), count=0, out=-1;
        assert(fd==42 && ion_is_legacy(fd)==0);
        assert(ion_query_heap_cnt(fd,&count)==0 && count==2);
        int rc=ion_alloc_fd(fd,4096,0,1u<<27,0,&out);
#ifdef EXPECT_WRITABLE
        if (!deny_write) {
            assert(opens==1 && rc==0 && out==43);
            assert(ion_alloc_fd(fd,4096,0,1u<<19,1,&out)==0);
            assert(ion_alloc_fd(fd,4096,0,1u<<27,1,&out)==-EINVAL);
            continue;
        }
        assert(opens==2);
#else
        assert(opens==1);
#endif
        assert(rc==-EACCES && out==-1);
    }
}
