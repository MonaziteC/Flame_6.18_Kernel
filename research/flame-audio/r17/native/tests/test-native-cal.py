from pathlib import Path
import subprocess, argparse, tempfile
ap=argparse.ArgumentParser();ap.add_argument('source_tree',type=Path);args=ap.parse_args();source=args.source_tree.resolve();s=(source/'hal/audio_extn/flame_native_cirrus_playback.c').read_text();start=s.index('static int flame_set_enum(');end=s.index('\n#endif',start);actual=s[start:end]
pre=r'''
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>
#define ALOGI(...) ((void)0)
#define ALOGE(...) ((void)0)
#define MIXER_CTL_TYPE_ENUM 1
#define CRUS_SP_FILE "/dev/msm_cirrus_playback"
#define CRUS_CAL_FILE "/persist/audio/audio.cal"
#define CRUS_SP_LOAD_CONF_MIXER "Cirrus SP Load Config"
#define CRUS_MODULE_ID_TX 2
#define CRUS_SP_IOCTL_SET_CALIB 222
struct mixer{int x;};struct mixer_ctl{int x;};struct audio_device{struct mixer*mixer;};
struct cirrus_cal_result_t{uint8_t buf[24];};
struct crus_sp_ioctl_header{uint32_t size,module_id,param_id,data_length;void*data;};
static struct mixer m;static struct mixer_ctl ctl;static struct audio_device dev={&m};static struct{struct audio_device*adev_handle;}handle={&dev};
static const char*keys[]={"Cirrus SP FBPort","Cirrus SP","Cirrus SP Usecase",CRUS_SP_LOAD_CONF_MIXER,CRUS_SP_LOAD_CONF_MIXER,CRUS_SP_LOAD_CONF_MIXER};
static const char*vals[]={"TERT_TDM_RX_0","Config SP Enable","Playback","Load TX","Load RX","Idle"};
static unsigned ctls,ctlidx,opens,closes,reads,readbytes,ioctls,meta_calls,live_dev,live_file;
static int fail_control,fail_lookup,fail_type,fail_dev,fail_file,fail_stat,fail_lstat,fail_vfs,fail_read,short_read,read_eintr,fail_ioctl,mutate_after,canonical_mismatch,readonly_ok,nonregular,links;
static off_t filesize; static unsigned char disk[32];
static struct mixer_ctl*mixer_get_ctl_by_name(struct mixer*mx,const char*n){assert(mx==&m);ctlidx=ctls;assert(ctlidx<6&&!strcmp(n,keys[ctlidx]));return fail_lookup?0:&ctl;}
static int mixer_ctl_get_type(struct mixer_ctl*c){assert(c==&ctl);return fail_type?0:MIXER_CTL_TYPE_ENUM;}
static int mixer_ctl_set_enum_by_string(struct mixer_ctl*c,const char*v){assert(c==&ctl&&!strcmp(v,vals[ctlidx]));ctls++;return fail_control==(int)ctls?-ENXIO:0;}
static int stub_open(const char*n,int flags){if(!strcmp(n,CRUS_SP_FILE)){assert(flags==(O_RDWR|O_NONBLOCK));if(fail_dev){errno=EACCES;return -1;}live_dev=1;opens++;return 8;}assert(!strcmp(n,CRUS_CAL_FILE)&&flags==(O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK));if(fail_file){errno=ENOENT;return -1;}assert(live_dev);live_file=1;opens++;return 9;}
static void fillstat(struct stat*s){memset(s,0,sizeof(*s));s->st_mode=(nonregular?S_IFDIR:S_IFREG)|0660;s->st_nlink=links;s->st_dev=42;s->st_ino=43;s->st_size=filesize;}
static int stub_fstat(int fd,struct stat*s){assert(fd==9&&live_file);if(fail_stat){errno=EACCES;return -1;}fillstat(s);meta_calls++;return 0;}
static int stub_lstat(const char*n,struct stat*s){assert(!strcmp(n,"/mnt/vendor/persist/audio/audio.cal")&&live_file);if(fail_lstat){errno=ELOOP;return -1;}fillstat(s);if(canonical_mismatch)s->st_ino++;return 0;}
static int stub_fstatvfs(int fd,struct statvfs*s){assert(fd==9&&live_file);if(fail_vfs){errno=EIO;return -1;}memset(s,0,sizeof(*s));s->f_flag=readonly_ok?ST_RDONLY:0;return 0;}
static ssize_t stub_pread(int fd,void*p,size_t n,off_t pos){assert(fd==9&&live_file&&n==24&&pos==0&&meta_calls==1);reads++;readbytes+=n;if(read_eintr){read_eintr=0;errno=EINTR;return -1;}if(fail_read){errno=EIO;return -1;}if(mutate_after)filesize=filesize==24?32:24;size_t count=short_read?23:n;memcpy(p,disk,count);return count;}
static int stub_ioctl(int fd,int cmd,struct crus_sp_ioctl_header*h){assert(fd==8&&live_dev&&!live_file&&cmd==222&&ctls==3&&meta_calls==2);assert(h->size==sizeof(*h)&&h->module_id==CRUS_MODULE_ID_TX&&h->param_id==0&&h->data_length==24);assert(!memcmp(h->data,disk,24));ioctls++;if(fail_ioctl){errno=EKEYREJECTED;return -1;}return 0;}
static int stub_close(int fd){if(fd==8){assert(live_dev);live_dev=0;}else{assert(fd==9&&live_file);live_file=0;}closes++;return 0;}
#define open stub_open
#define close stub_close
#define fstat stub_fstat
#define lstat stub_lstat
#define fstatvfs stub_fstatvfs
#define pread stub_pread
#define ioctl stub_ioctl
'''
post=r'''
static unsigned cases;
static void reset(off_t size){ctls=ctlidx=opens=closes=reads=readbytes=ioctls=meta_calls=live_dev=live_file=0;fail_control=fail_lookup=fail_type=fail_dev=fail_file=fail_stat=fail_lstat=fail_vfs=fail_read=short_read=read_eintr=fail_ioctl=mutate_after=canonical_mismatch=nonregular=0;readonly_ok=links=1;filesize=size;/* synthetic fixture, never actual device calibration */memset(disk,0xa5,24);memset(disk+24,0x5a,8);}
static void expect(int ret,unsigned nread,unsigned nioc){int rc=flame_cirrus_config_for_session();assert(rc==ret&&reads==nread&&readbytes==24*nread&&ioctls==nioc&&opens==closes&&!live_dev&&!live_file);if(!ret)assert(ctls==6);cases++;}
int main(void){
 for(off_t n=0;n<=128;n++){reset(n);expect(n==24||n==32?0:-EINVAL,n==24||n==32?1:0,n==24||n==32?1:0);}
 reset(32);read_eintr=1;expect(0,2,1);
 reset(32);fail_dev=1;expect(-EACCES,0,0);reset(32);fail_file=1;expect(-ENOENT,0,0);reset(32);fail_stat=1;expect(-EACCES,0,0);reset(32);fail_lstat=1;expect(-ELOOP,0,0);reset(32);fail_vfs=1;expect(-EIO,0,0);reset(32);readonly_ok=0;expect(-ESTALE,0,0);reset(32);canonical_mismatch=1;expect(-ESTALE,0,0);reset(32);nonregular=1;expect(-ESTALE,0,0);reset(32);links=2;expect(-ESTALE,0,0);
 reset(32);short_read=1;expect(-EIO,1,0);reset(32);fail_read=1;expect(-EIO,1,0);reset(24);mutate_after=1;expect(-ESTALE,1,0);reset(32);mutate_after=1;expect(-ESTALE,1,0);reset(32);fail_ioctl=1;expect(-EKEYREJECTED,1,1);
 reset(32);fail_lookup=1;expect(-ENODEV,0,0);reset(32);fail_type=1;expect(-ENODEV,0,0);for(int i=1;i<=6;i++){reset(32);fail_control=i;expect(-ENXIO,i>3?1:0,i>3?1:0);}
 printf("Actual native production original source + session functions: %u cases PASS; only pread24 offset0, actual ioctl222 before config, no tail, references balanced\n",cases);return 0;}
'''
tmp=tempfile.TemporaryDirectory(prefix='native-cal-test-');p=Path(tmp.name);f=p/'test-native-cal.c';f.write_text(pre+actual+post);exe=p/'test-native-cal';assert 'fgetc(' not in actual and 'fread(' not in actual and 'pread(fd,out,sizeof(*out),0)' in actual
subprocess.run(['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-sign-compare','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
