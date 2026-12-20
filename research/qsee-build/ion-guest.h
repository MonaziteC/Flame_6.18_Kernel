// SPDX-License-Identifier: GPL-2.0-only
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/dma-buf.h>
#include <stdint.h>
#include <string.h>
struct ion_alloc { uint64_t len; uint32_t mask, flags, fd, reserved; };
struct ion_query { uint32_t count, pad; uint64_t heaps; uint32_t pad1, pad2; };
#define ALLOCATE _IOWR('I',0,struct ion_alloc)
#define CHECK_ION(c) do { if (!(c)) {dprintf(log,"<3>FLAME_ION_FAIL line=%d errno=%d\n",__LINE__,errno);return -1;} } while(0)
static int test_ion(int log)
{
    int fd=open("/dev/ion",O_RDWR|O_CLOEXEC);
    CHECK_ION(fd>=0);
    struct ion_query q={0};
    CHECK_ION(!ioctl(fd,_IOWR('I',8,struct ion_query),&q) && q.count==2);
    struct ion_alloc a={4096,1u<<27,1u<<31,0,0};
    CHECK_ION(ioctl(fd,ALLOCATE,&a)==-1 && errno==EOPNOTSUPP);
    a.flags=0; a.mask=1u<<25;
    CHECK_ION(ioctl(fd,ALLOCATE,&a)==-1 && errno==EOPNOTSUPP);
    for(int i=0;i<4;i++){
        a.len=65536; a.mask=1u<<((i&1)?19:27); a.flags=i&1;
        CHECK_ION(!ioctl(fd,ALLOCATE,&a));
        CHECK_ION(fcntl(a.fd,F_GETFD)==FD_CLOEXEC);
        unsigned char *p=mmap(NULL,a.len,PROT_READ|PROT_WRITE,MAP_SHARED,a.fd,0);
        CHECK_ION(p!=MAP_FAILED);
        struct dma_buf_sync s={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_RW};
        CHECK_ION(ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&s)==0);
        for(size_t j=0;j<a.len;j++) CHECK_ION(p[j]==0);
        memset(p,i+1,a.len);
        CHECK_ION(p[a.len-1]==i+1);
        s.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_RW;
        CHECK_ION(ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&s)==0);
        CHECK_ION(munmap(p,a.len)==0 && close(a.fd)==0);
    }
    close(fd);
    dprintf(log,"<4>FLAME_ION_VM_PASS heaps=19,27\n");
    return 0;
}
