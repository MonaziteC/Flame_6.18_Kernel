#define main flame_embedded_main
#include "after/flame_audio_persist_check.c"
#undef main
#include <assert.h>
int __system_property_set(const char *key,const char *val){(void)key;(void)val;abort();}
int __system_property_get(const char*k,char*v){(void)k;v[0]=0;return 0;}
static const char *m="1 0 0:2 / /mnt rw,relatime shared:5 - tmpfs tmpfs rw,seclabel\n";
static const char *r="2 1 8:2 / /mnt/vendor/flame-persist-ro ro,nosuid,nodev,noexec,noatime shared:50 - ext4 /dev/block/sda2 ro,seclabel,norecovery\n";
static const char *a="3 1 8:2 /audio /mnt/vendor/persist/audio ro,nosuid,nodev,noexec,noatime shared:51 - ext4 /dev/block/sda2 ro,seclabel,norecovery\n";
static int cases;
static void check(const char *s,bool result){struct snapshot ss={0};FILE*f=fmemopen((void*)s,strlen(s),"r");assert(f);bool ok=inventory(f,makedev(8,2),&ss);fclose(f);if(ok!=result){fprintf(stderr,"case %d expected %d got %d: %s",cases,result,ok,s);abort();}cases++;}
static void alt(const char *o,const char *from,const char *to,bool res){assert(strstr(o,from));char buf[4096];const char *p=strstr(o,from);int k=snprintf(buf,sizeof buf,"%.*s%s%s",(int)(p-o),o,to,p+strlen(from));assert(k>0&&(size_t)k<sizeof buf);check(buf,res);}
int main(int argc,char**argv){assert(argc==2);char buf[1024];check(m,true);snprintf(buf,sizeof buf,"%s%s",m,r);check(buf,true);snprintf(buf,sizeof buf,"%s%s%s",m,r,a);check(buf,true);
alt(buf,"/audio /mnt/vendor/persist/audio","/copy /mnt/vendor/persist/audio",false);
alt(buf,"8:2 / /mnt","8:3 / /mnt",false);alt(buf,"ro,nosuid,nodev,noexec,noatime","rw,nosuid,nodev,noexec,noatime",false);alt(buf,"noexec,noatime","exec,noatime",false);alt(buf,"nodev,noexec","dev,noexec",false);alt(buf,"nosuid,nodev","suid,nodev",false);alt(buf,"noexec,noatime","noexec,relatime",false);alt(buf,"ro,seclabel,norecovery","rw,seclabel,norecovery",false);alt(buf,"norecovery","discard",false);alt(buf,"norecovery","noload",true);alt(buf,"ext4","ext3",false);alt(buf,"tmpfs","ext4",false);alt(buf,"rw,relatime","ro,relatime",false);
check("",false);check(r,false);snprintf(buf,sizeof buf,"%s%s",m,a);check(buf,false);snprintf(buf,sizeof buf,"%s%s%s",m,r,r);check(buf,false);
const char *bad[]={"/mnt/vendor","/mnt/vendor/persist","/mnt/vendor/flame-persist-ro/gap","/mnt/vendor/persist/data","/mnt/vendor/persist/secnvm","/mnt/vendor/persist/audio/stale"};for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);i++){snprintf(buf,sizeof buf,"%s%s4 1 9:1 / %s rw,suid - tmpfs tmpfs rw\n",m,r,bad[i]);check(buf,false);}
snprintf(buf,sizeof buf,"%s%s4 1 8:2 / /other ro,noexec - ext4 /dev/block/sda2 ro,noload\n",m,r);check(buf,false);
assert(ispart("/dev/block/sda2")&&!ispart("/dev/block/sda")&&!ispart("/dev/block/dm-4")&&!ispart("/dev/block/sda2/more"));cases+=4;
assert(suppliers(argv[1]));cases++;
char p[1024];snprintf(p,sizeof p,"%s/remoteproc2/state",argv[1]);FILE*f=fopen(p,"w");assert(f);fputs("offline\n",f);fclose(f);assert(!suppliers(argv[1]));cases++;f=fopen(p,"w");fputs("running\n",f);fclose(f);snprintf(p,sizeof p,"%s/remoteproc2/name",argv[1]);f=fopen(p,"w");fputs("slpi\n",f);fclose(f);assert(!suppliers(argv[1]));cases++;printf("PASS %d production-C mixed inputs (mount inventory, GPT syntax, four actual remote names). No mount or physical device.\n",cases);}
