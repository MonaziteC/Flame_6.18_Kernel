// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <linux/dma-heap.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/mman.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#define CHECK(x) do { if (!(x)) {dprintf(log,"<3>window test line %d failed errno=%d\n",__LINE__,errno); goto end;} } while(0)
int main(void)
{
    if (getpid()!=1) return 2;
    if (mount("devtmpfs","/dev","devtmpfs",MS_NOSUID,NULL))return 3;
    int log=open("/dev/kmsg",O_WRONLY);
    long page=sysconf(_SC_PAGESIZE);
    int heap=open("/dev/dma_heap/system",O_RDWR);
    CHECK(heap>=0 && page>0);
    struct dma_heap_allocation_data a={.len=2*page,.fd_flags=O_RDWR|O_CLOEXEC};
    CHECK(!ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a));
    unsigned char *p=mmap(NULL,a.len,PROT_READ|PROT_WRITE,MAP_SHARED,a.fd,0);
    CHECK(p!=MAP_FAILED);
    struct dma_buf_sync start={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_RW};
    struct dma_buf_sync stop={.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_RW};
    CHECK(!ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&start));
    memset(p,0x31,a.len);
    CHECK(!ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&stop));
    int module=open("/window.ko",O_RDONLY);
    char args[48];
    snprintf(args,sizeof args,"fd=%u",a.fd);
    CHECK(module>=0 && !syscall(SYS_finit_module,module,args,0));
    CHECK(!ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&start));
    for(long i=0;i<2*page;i++)
        CHECK(p[i]==((i>=page-7&&i<page+13)?0x56:0x31));
    CHECK(!ioctl(a.fd,DMA_BUF_IOCTL_SYNC,&stop));
    CHECK(!munmap(p,a.len));
    close(a.fd);
    dprintf(log,"<4>FLAME ARM64 DMABUF WINDOW PASS page=%ld\n",page);
end:
    reboot(RB_AUTOBOOT);
    return 1;
}
