// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/dm-ioctl.h>
#include <linux/fs.h>
#include <linux/openat2.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include "sha256.h"

typedef unsigned char byte;
static uint32_t u32(const byte *p){uint32_t v;memcpy(&v,p,4);return v;}
static uint64_t u64(const byte *p){uint64_t v;memcpy(&v,p,8);return v;}
static int valid(const byte *p,size_t n,const byte *sum){
    SHA256_CTX c; byte digest[32];
    sha256_init(&c);sha256_update(&c,p,n);sha256_final(&c,digest);
    return !memcmp(sum,digest,32);
}
static int checked(byte *p,size_t n,int offset){
    byte old[32];memcpy(old,p+offset,32);memset(p+offset,0,32);
    int ok=valid(p,n,old);memcpy(p+offset,old,32);return ok;
}
static int ro(int fd){
    int x=0;
    return !ioctl(fd,BLKROGET,&x)&&x==1;
}
static int find_super(void){
    glob_t g={0}; int found=-1;
    if(glob("/sys/class/block/sd*/uevent",0,NULL,&g))return -1;
    for(size_t i=0;i<g.gl_pathc;i++){
        char line[256],dev[64]={0};int match=0;
        FILE *fp=fopen(g.gl_pathv[i],"r");if(!fp)continue;
        while(fgets(line,sizeof line,fp)){
            if(!strcmp(line,"PARTNAME=super\n"))match=1;
            if(!strncmp(line,"DEVNAME=",8)){
                size_t len=strcspn(line+8,"\n");
                if(len>2&&len<32&&!strncmp(line+8,"sd",2)&&strspn(line+8,"abcdefghijklmnopqrstuvwxyz0123456789")==len)
                    snprintf(dev,sizeof dev,"/dev/%.*s",(int)len,line+8);
            }
        }
        fclose(fp);
        if(!match||!*dev)continue;
        int fd=open(dev,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        if(fd>=0 && ro(fd)){found=fd;break;}
        if(fd>=0)close(fd);
    }
    globfree(&g);return found;
}
struct meta {byte *p,*e;uint32_t np,ne;uint64_t first,last;};
static int decode(byte *buf,uint32_t max,uint64_t size,uint64_t floor,struct meta *m){
    if(u32(buf)!=0x414c5030||u32(buf+4)%65536!=10||u32(buf+4)/65536>2)return 0;
    uint32_t h=u32(buf+8),t=u32(buf+44);
    if((h!=128&&h!=256)||t>max-h||!checked(buf,h,12)||!valid(buf+h,t,buf+48))return 0;
    const unsigned width[]={52,24,48,64};
    for(int i=0;i<4;i++){
        byte *d=buf+80+12*i;
        if(u32(d+8)!=width[i]||u32(d)+(uint64_t)u32(d+4)*width[i]>t)return 0;
    }
    if(u32(buf+120)!=1)return 0;
    byte *b=buf+h+u32(buf+116);
    if(strncmp((char*)b+24,"super",36)||u64(b+16)>size||u64(b)<floor)return 0;
    m->first=u64(b);m->last=u64(b+16)/512;
    m->p=buf+h+u32(buf+80);m->e=buf+h+u32(buf+92);
    m->np=u32(buf+84);m->ne=u32(buf+96);
    return m->np<=1024 && m->first<m->last;
}
static int filein(int dir,const char *path){
    struct open_how how={.flags=O_RDONLY|O_CLOEXEC|O_NONBLOCK,.resolve=RESOLVE_IN_ROOT|RESOLVE_NO_MAGICLINKS};
    return syscall(SYS_openat2,dir,path,&how,sizeof how);
}
static int inspect(int dir,const char *path,int elf){
    int fd=filein(dir,path);
    if(fd<0)return 0;
    struct stat st;
    int ok=!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_size>0;
    if(ok&&elf){
        Elf64_Ehdr h;
        ok=read(fd,&h,sizeof h)==sizeof h&&!memcmp(h.e_ident,ELFMAG,SELFMAG)&&
           h.e_ident[EI_CLASS]==ELFCLASS64&&h.e_machine==EM_AARCH64&&h.e_phnum>0;
    }
    close(fd);return ok;
}
static char report[2050]="lp=search";
static void add(const char *key,const char *value){
    size_t n=strlen(report);
    snprintf(report+n,sizeof report-n," %s=%s",key,value);
}
static void publish(void){
    FILE *f=fopen("/lp.next","w");
    if(f){fprintf(f,"%s\n",report);fclose(f);rename("/lp.next","/lp.result");}
}
static void files(int dir,int index,char slot){
    char k[48],v[12];
    if(index==0){
        const char *paths[]={"bin/init","bin/linker64","bin/app_process64","bin/servicemanager","bin/surfaceflinger","etc/init/hw/init.rc","apex/com.android.runtime.apex","apex/com.android.art.apex"};
        const char *names[]={"init","linker","app","sm","sf","rc","runtime","art"};
        int root=filein(dir,"system");
        if(root<0)root=dup(dir);
        for(int i=0;i<8;i++){
            int ok=inspect(root,paths[i],i<5);
            if(i==1&&!ok){
                struct stat st;
                if(!fstatat(root,paths[i],&st,AT_SYMLINK_NOFOLLOW)&&S_ISLNK(st.st_mode))ok=2;
            }
            snprintf(k,sizeof k,"%c_%s",slot,names[i]);
            add(k,ok==2?"symlink":ok?"1":"0");
        }
        close(root);
    } else if(index==2){
        const char *paths[]={"etc/vintf/manifest.xml","lib64/egl/libGLESv2_adreno.so","lib64/hw/vulkan.adreno.so"};
        for(int i=0;i<3;i++)v[i]='0'+inspect(dir,paths[i],i>0);
        v[3]=0;snprintf(k,sizeof k,"%c_hal",slot);add(k,v);
    }
}
#define BUFSZ (256*1024)
static byte request[BUFSZ] __attribute__((aligned(8)));
#include "android7.h"
static int enabled;
static char dmname[32];
static struct dm_ioctl *reset_dm(void){
    memset(request,0,sizeof request);
    struct dm_ioctl *d=(void*)request;
    d->version[0]=4; d->data_size=BUFSZ;d->data_start=sizeof *d;
    strcpy(d->name,dmname);return d;
}
static int map_one(int ctl,dev_t dev,struct meta *m,byte *p,int index,char slot){
    // Caller matched the exact LP name against the slot allowlist.
    snprintf(dmname,sizeof dmname,"%.31s",(char*)p);
    uint32_t first=u32(p+40),num=u32(p+44);
    if(!num)return -ENODATA;
    if(first>=m->ne||num>m->ne-first||num>2048||(u32(p+36)&8))return -EINVAL;
    struct dm_ioctl *d=reset_dm();
    if(ioctl(ctl,DM_DEV_CREATE,d))return -errno;
    dev_t mapped=d->dev;
    int result=-EINVAL,fd=-1;
    d=reset_dm();d->flags=DM_READONLY_FLAG;d->target_count=num;
    uint64_t pos=0;uint32_t cursor=d->data_start;
    for(uint32_t i=0;i<num;i++){
        byte *e=m->e+24*(first+i);
        uint64_t len=u64(e),start=u64(e+12);
        if(!len||u32(e+8)||u32(e+20)||start<m->first||start>=m->last||len>m->last-start||len>m->last-pos)goto done;
        if(cursor>BUFSZ-128)goto done;
        struct dm_target_spec *s=(void*)(request+cursor);
        strcpy(s->target_type,"linear");s->sector_start=pos;s->length=len;
        int n=snprintf((char*)(s+1),64,"%u:%u %llu",major(dev),minor(dev),(unsigned long long)start);
        s->next=(sizeof *s+n+8)&~7u;cursor+=s->next;pos+=len;
    }
    if(ioctl(ctl,DM_TABLE_LOAD,d)||ioctl(ctl,DM_DEV_SUSPEND,reset_dm())){result=-errno;goto done;}
    if(mknod("/lp.block",S_IFBLK|0400,mapped)){result=-errno;goto done;}
    fd=open("/lp.block",O_RDONLY|O_NOFOLLOW);
    if(fd<0||!ro(fd)){result=-EROFS;goto done;}
    byte sb[1024];
    if(pread(fd,sb,sizeof sb,1024)!=sizeof sb){result=-EIO;goto done;}
    int ext=sb[56]==0x53&&sb[57]==0xef;
    if(!ext&&u32(sb)!=0xe0f5e1e2){result=-ENODEV;goto done;}
    if(mount("/lp.block","/lp",ext?"ext4":"erofs",MS_RDONLY|MS_NODEV|((enabled&&slot=='b')?0:(MS_NOEXEC|MS_NOSUID)),ext?"noload":NULL)){
        result=-errno;goto done;
    }
    int dir=open("/lp",O_DIRECTORY|O_RDONLY);
    if(dir>=0){files(dir,index,slot);close(dir);}
    result=ext?1:2;
    if(enabled&&slot=='b'&&!mount("/lp",targets[index],NULL,MS_MOVE,NULL))ready|=1u<<index;
    else if(umount("/lp"))_exit(9);
done:
    if(fd>=0)close(fd);
    unlink("/lp.block");
    if(ready&(1u<<index))return result; // Android vold needs the active mapping.
    d=reset_dm();d->flags=DM_DEFERRED_REMOVE;
    if(ioctl(ctl,DM_DEV_REMOVE,d))_exit(10);
    return result;
}
static int prepare(void){
    enabled=setup7();
    int fd=find_super();
    if(fd<0){strcpy(report,"lp=no_ro_super");publish();return 1;}
    struct stat st;uint64_t bytes; byte g[4096];
    if(fstat(fd,&st)||ioctl(fd,BLKGETSIZE64,&bytes))return 1;
    int good=0;
    for(int i=1;i<3&&!good;i++)good=pread(fd,g,sizeof g,4096*i)==sizeof g&&u32(g)==0x616c4467&&u32(g+4)==52&&checked(g,52,8);
    if(!good){strcpy(report,"lp=bad_geometry");publish();return 2;}
    uint32_t max=u32(g+40),slots=u32(g+44);
    if(!slots||slots>8||max<512||max>4194304||max%512)return 3;
    int ctl=open("/dev/mapper/control",O_RDWR|O_CLOEXEC);
    if(ctl<0){strcpy(report,"lp=no_dm");publish();return 4;}
    mkdir("/lp",0700);
    strcpy(report,"lp=geometry_ok");publish();
    byte *buf=malloc(max);if(!buf)return 5;
    const char *names[]={"system","system_ext","vendor","product"};
    for(unsigned i=1;i<slots&&i<2;i++){
        struct meta m={0}; int ok=0;unsigned copy=0;
        char key[64],value[32],slot='a'+i;
        for(unsigned j=0;j<2&&!ok;j++){
            copy=j;off_t off=12288+(i+j*slots)*max;
            ok=pread(fd,buf,max,off)==max&&decode(buf,max,bytes,(12288+2*slots*max)/512,&m);
        }
        snprintf(key,sizeof key,"meta_%c",slot);add(key,ok?(copy?"backup":"primary"):"invalid");publish();
        if(!ok)continue;
        for(int k=0;k<4;k++){
            snprintf(key,sizeof key,"%s_%c",names[k],slot);
            strcpy(value,"missing");
            for(unsigned n=0;n<m.np;n++){
                byte *p=m.p+52*n;
                if(strncmp((char*)p,key,36))continue;
                int rc=map_one(ctl,st.st_rdev,&m,p,k,slot);
                if(rc<0)snprintf(value,sizeof value,"err%d",-rc);
                else strcpy(value,rc==1?"ext4":"erofs");
                break;
            }
            add(key,value);publish();
        }
    }
    add("scan","done");publish();handoff9();
}

int main(void){
    if(getpid()!=1)return 1;
    int rc=prepare();
    dprintf(open("/dev/kmsg",O_WRONLY),"<3>V10 mount failure %d %s\n",rc,report);
    sleep(6);reboot(RB_AUTOBOOT);return 1;
}

