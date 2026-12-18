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
    if(mount("tmpfs","/android","tmpfs",MS_NOSUID|MS_NODEV,"mode=755,size=192m"))return 0;
    for(int i=0;i<4;i++)mkdir(targets[i],0755);
    const char *dirs[]={"system","proc","dev","dev/binderfs","data","apex","linkerconfig","sys","tmp",NULL};
    for(int i=0;dirs[i];i++){char s[100];snprintf(s,sizeof s,"/android/%s",dirs[i]);mkdir(s,0755);}
    if(chown("/android/data",1000,1000)||chown("/android/linkerconfig",1000,1000))return 0;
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
static void run7(const char *key,const char *path,const char *a,const char *b,int rpc){
    int s[2],p[2];
    if(socketpair(AF_UNIX,SOCK_SEQPACKET,0,s)||pipe2(p,O_NONBLOCK))return;
    pid_t child=fork();
    if(!child){
        if(chroot("/android")||chdir("/")||setgroups(0,NULL)||setgid(1000)||setuid(1000)||
           prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||prctl(PR_SET_PDEATHSIG,SIGKILL))_exit(125);
        if(dup2(p[1],1)<0||dup2(1,2)<0||dup2(s[1],3)<0)_exit(124);
        close(0);
        if(open("/dev/null",O_RDONLY)!=0||syscall(SYS_close_range,4,~0u,0))_exit(123);
        clearenv();
        setenv("PATH","/system/bin",1);setenv("ANDROID_ROOT","/system",1);
        setenv("ANDROID_DATA","/data",1);setenv("ANDROID_ART_ROOT","/apex/com.android.art",1);
        setenv("ANDROID_I18N_ROOT","/apex/com.android.i18n",1);
        setenv("ANDROID_TZDATA_ROOT","/apex/com.android.tzdata",1);
        setenv("LD_LIBRARY_PATH","/apex/com.android.runtime/lib64/bionic:/system/lib64:/apex/com.android.runtime/lib64:/apex/com.android.art/lib64:/system_ext/lib64:/apex/com.android.i18n/lib64:/apex/com.android.art/lib64/bionic",1);
        execl(path,path,a,b,rpc?"3":NULL,(char*)NULL);
        _exit(errno==ENOENT?127:126);
    }
    close(s[1]);close(p[1]);
    int ok=0,status=0,rc=-1;
    if(child>0){
        if(rpc){
            byte req[]={18,8,10,6,'f','l','a','m','e','7'},reply[256];
            send(s[0],req,sizeof req,MSG_NOSIGNAL);req[0]=26;
            struct pollfd q={.fd=s[0],.events=POLLIN};
            ok=poll(&q,1,2000)>0&&recv(s[0],reply,sizeof reply,MSG_DONTWAIT)==sizeof req&&!memcmp(req,reply,sizeof req);
        }
        close(s[0]);
        for(int i=0;i<100;i++){
            if(waitpid(child,&status,WNOHANG)==child){
                rc=WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);break;
            }
            usleep(30000);
        }
        if(rc<0){kill(child,SIGKILL);waitpid(child,NULL,0);}
    }else close(s[0]);
    if(rpc)add("init_rpc",ok?"ok":"failed");
    number7(key,rc);
    char line[4096];ssize_t n=read(p[0],line,sizeof line-1);close(p[0]);
    if(rc&&n>0&&!ok&&!strcmp(key,"dalvik")){
        for(int i=0;i<n;i++)if(line[i]<33||line[i]>126)line[i]='_';
        line[n]=0;add("reason",line+(n>580?n-580:0));
    }
    publish();
}
#include "gpu8.h"
static void android7(void){
    number7("joined",ready);publish();
    if(ready!=15)return;
    struct stat st;
    const char *src=!lstat("/sys7/system",&st)&&S_ISDIR(st.st_mode)?"/sys7/system":"/sys7";
    if(mount(src,"/android/system",NULL,MS_BIND,NULL))return;
    int vendor=open("/android/vendor",O_DIRECTORY|O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    int fw=stage_gpu(vendor);
    if(vendor>=0)close(vendor);
    number7("gpu_fw",fw);publish();
    int root=open("/android",O_DIRECTORY|O_RDONLY);
    const char *packages[]={"runtime","art","i18n","tzdata","conscrypt","os.statsd","media","permission",NULL};
    for(int i=0;packages[i];i++)apex7(root,packages[i]);
    close(root);
    mount("proc","/android/proc","proc",MS_RDONLY|MS_NOEXEC|MS_NOSUID|MS_NODEV,"hidepid=2");
    const char *nodes[]={"/dev/null","/dev/zero","/dev/random","/dev/urandom",NULL};
    for(int i=0;nodes[i];i++){
        char path[64];snprintf(path,sizeof path,"/android%s",nodes[i]);
        close(creat(path,0644));mount(nodes[i],path,NULL,MS_BIND,NULL);
    }
    if(!mount("binder","/android/dev/binderfs","binder",MS_NOSUID|MS_NOEXEC,NULL)){
        int ctl=open("/android/dev/binderfs/binder-control",O_RDWR);
        const char *names[]={"binder","hwbinder","vndbinder"};
        for(int i=0;i<3;i++){
            struct binderfs_device d={0};strcpy(d.name,names[i]);
            char from[128],to[128];snprintf(from,sizeof from,"binderfs/%s",names[i]);snprintf(to,sizeof to,"/android/dev/%s",names[i]);
            if((ioctl(ctl,BINDER_CTL_ADD,&d)&&errno!=EEXIST)||symlink(from,to)){
                number7("binder_fail",errno);continue;
            }
            int fd=open(to,O_RDWR|O_CLOEXEC);
            struct binder_version v={0};
            char key[48];snprintf(key,sizeof key,"ram_%s",names[i]);
            number7(key,ioctl(fd,BINDER_VERSION,&v)?-errno:v.protocol_version);
            close(fd);
        }
        close(ctl);
    }
    run7("linkerconfig","/system/bin/linkerconfig","--target","/linkerconfig",0);
    const char *link="/apex/com.android.runtime/bin/linker64";
    run7("toybox","/system/bin/toybox","true",NULL,0);
    run7("deps_init",link,"--list","/system/bin/init",0);
    run7("init_exit","/system/bin/init","subcontext","u:r:vendor_init:s0",1);
    run7("deps_sf",link,"--list","/system/bin/surfaceflinger",0);
    run7("deps_app",link,"--list","/system/bin/app_process64",0);
    run7("deps_sm",link,"--list","/system/bin/servicemanager",0);
    run7("dalvik","/apex/com.android.art/bin/dalvikvm64","-version",NULL,0);
    add("exec7","done");publish();
}
