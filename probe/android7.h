// SPDX-License-Identifier: GPL-2.0-only
#include <sched.h>
#include <linux/loop.h>
#include <linux/android/binder.h>
#include <linux/android/binderfs.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <poll.h>
#include <grp.h>
#include <zlib.h>
static const char *targets[]={"/sys7","/android/system_ext","/android/vendor","/android/product"};
static unsigned ready;
static int setup7(void){
    if(unshare(CLONE_NEWNS)||mount(NULL,"/",NULL,MS_REC|MS_PRIVATE,NULL))return 0;
    mkdir("/android",0755);
    if(mount("tmpfs","/android","tmpfs",MS_NODEV,"mode=755,size=128m"))return 0;
    for(int i=0;i<4;i++)mkdir(targets[i],0755);
    const char *dirs[]={"system","proc","dev","dev/binderfs","data","apex","linkerconfig","sys","tmp",NULL};
    for(int i=0;dirs[i];i++){char s[100];snprintf(s,sizeof s,"/android/%s",dirs[i]);mkdir(s,0755);}
    return 1;
}
static unsigned word(const byte *p){return p[0]+256u*p[1];}
static int payload(int fd,const char *dst,int nested){
    struct stat st;
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<22||st.st_size>192*1024*1024)return -EINVAL;
    size_t n=st.st_size;
    byte *p=mmap(NULL,n,PROT_READ,MAP_PRIVATE,fd,0);
    if(p==MAP_FAILED)return -errno;
    int rc=-ENOEXEC;
    size_t e=n-22;
    while(e&&n-e<=65557&&u32(p+e)!=0x06054b50)e--;
    if(!e||u32(p+e)!=0x06054b50)goto out;
    for(size_t i=u32(p+e+16);i+46<=e&&u32(p+i)==0x02014b50;){
        size_t j=i;i+=46+word(p+j+28)+word(p+j+30)+word(p+j+32);
        if(i>e)break;
        const char *name=nested?"original_apex":"apex_payload.img";
        if(word(p+j+28)!=strlen(name)||memcmp(p+j+46,name,strlen(name)))continue;
        size_t off=u32(p+j+42),len=u32(p+j+20),size=u32(p+j+24);
        if(off+30>n||u32(p+off)!=0x04034b50)break;
        off+=30+word(p+off+26)+word(p+off+28);
        unsigned method=word(p+j+10);
        if(off+len>n||!len||!size||size>192*1024*1024)break;
        if(nested){
            int f=memfd_create("art",MFD_CLOEXEC);
            if(f<0)break;
            if(!ftruncate(f,size)){
                byte *b=mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_SHARED,f,0);
                if(b!=MAP_FAILED){
                    int validzip=0;
                    if(!method&&len==size){memcpy(b,p+off,size);validzip=1;}
                    if(method==8){
                        z_stream z={.next_in=p+off,.avail_in=len,.next_out=b,.avail_out=size};
                        if(inflateInit2(&z,-15)==Z_OK){
                            validzip=inflate(&z,Z_FINISH)==Z_STREAM_END&&z.total_out==size;
                            inflateEnd(&z);
                        }
                    }
                    if(validzip&&crc32(0,b,size)==u32(p+j+16))rc=payload(f,dst,0);
                    munmap(b,size);
                }
            }
            close(f);break;
        }
        if(method||len!=size||off%512||size%512)break;
        int c=open("/dev/loop-control",O_RDWR);
        int id=ioctl(c,LOOP_CTL_GET_FREE);rc=-errno;close(c);
        if(id<0)break;
        char node[64];snprintf(node,sizeof node,"/dev/loop%d",id);
        int l=open(node,O_RDONLY);
        if(l<0){rc=-errno;break;}
        struct loop_config cfg={.fd=fd,.info={.lo_offset=off,.lo_sizelimit=size,.lo_flags=LO_FLAGS_READ_ONLY|LO_FLAGS_AUTOCLEAR}};
        unsigned flags=MS_RDONLY|MS_NODEV|MS_NOSUID;
        if(ioctl(l,LOOP_CONFIGURE,&cfg))rc=-errno;
        else if(!mount(node,dst,"ext4",flags,"noload")||!mount(node,dst,"erofs",flags,NULL))rc=0;
        else rc=-errno;
        close(l);break;
    }
out:
    munmap(p,n);return rc;
}
static void number7(const char *k,int n){char s[24];snprintf(s,sizeof s,"%d",n);add(k,s);}
static void apex7(int root,const char *name){
    char dst[128],path[256];int rc=-ENOENT;
    snprintf(dst,sizeof dst,"/android/apex/com.android.%s",name);mkdir(dst,0755);
    for(int i=0;i<4&&rc;i++){
        snprintf(path,sizeof path,"system/apex/com.%s.android.%s.%s",i&1?"google":"",name,i&2?"capex":"apex");
        if(!(i&1))snprintf(path,sizeof path,"system/apex/com.android.%s.%s",name,i&2?"capex":"apex");
        int fd=filein(root,path);
        if(fd>=0){rc=payload(fd,dst,i&2);close(fd);}
    }
    snprintf(path,sizeof path,"apex_%s",name);number7(path,rc);publish();
}
#include "gpu8.h"
#include "handoff9.h"
