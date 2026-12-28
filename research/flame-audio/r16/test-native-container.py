from pathlib import Path
import re, subprocess, sys, tempfile
assert len(sys.argv)==2, 'usage: test-native-container.py INTEGRATED_ACK_SOURCE'
s=(Path(sys.argv[1])/'sound/soc/qcom/qdsp6/flame-cirrus-persist-source.c').read_text()
work=tempfile.TemporaryDirectory();p=Path(work.name)
# Compiled verbatim production ABI, metadata/preflight and original prefix
# accept/revalidate; kernel/VFS, real user copy and credentials are mocks.
actual=s[s.index('struct flame_cal_original {'):s.index('static bool flame_cal_board')]
actual+=s[s.index('static int flame_cal_original_file'):s.index('/* Exact same-device stock ioctl222 descriptor')]
actual+=s[s.index('static int flame_cal_case'):s.index('int flame_cirrus_persist_accept_222_locked')]
actual+=s[s.index('int flame_cirrus_persist_accept_222_locked'):]
# Put helper follows actual struct but references kernel mocks.
pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#include <sys/types.h>
#include <sys/stat.h>
#define __le32 uint32_t
#define __u32 uint32_t
#define __u64 uint64_t
#define u32 uint32_t
#define u64 uint64_t
#define static_assert _Static_assert
#define PAGE_SIZE 4096
#define scnprintf snprintf
#define memzero_explicit(p,n) memset(p,0,n)
#define le32_to_cpu(x) (x)
#define cpu_to_le32(x) (x)
#define FMODE_READ 1
#define FMODE_WRITE 2
#define O_RDONLY 0
#define O_NOFOLLOW 4
#define O_NONBLOCK 8
#define MAY_READ 4
#define LSM_ID_SELINUX 1
#define PIDTYPE_TGID 1
#define GFP_KERNEL 0
#define IS_ERR(p) ((intptr_t)(p)<0)
#define PTR_ERR(p) ((intptr_t)(p))
#define lockdep_assert_held(p) do {assert(p);}while(0)
struct kernel_param {int _;};
struct kernel_param_ops {int(*set)(const char*,const struct kernel_param*);int(*get)(char*,const struct kernel_param*);};
#define module_param_cb(n,ops,arg,perm) static const struct kernel_param_ops*test_ops=(ops);static unsigned test_perm=(perm)
#define MODULE_PARM_DESC(n,s)
struct super_block {int _;};struct dentry {struct dentry*d_parent;struct super_block*d_sb;const char*name;};
struct path {void*mnt;struct dentry*dentry;};
struct inode {mode_t i_mode;unsigned i_nlink;loff_t size;};
struct file {struct path f_path;unsigned f_mode;struct inode*inode;const struct cred*f_cred;};
struct lsm_context {int id;void*context;size_t len;};
struct cred {int _;};struct pid {int _;};struct mutex{int _;};struct q6core{int _;};struct apr_device{int _;};struct device{int _;};
struct flame_audio_provider_view{struct q6core*core;const struct apr_device*afe;struct device*afe_dai_dev;u64 binding_epoch;};
struct flame_cirrus_rx_case{__le32 value,status_l,checksum_l,z_l,status_r,checksum_r,z_r,atemp;};
struct flame_cal_original;
static struct path root_path,audio_path; static struct file actual_file,endpoint;static struct cred actual_cred;static struct pid actual_pid;
static struct inode actual_inode;static struct super_block sb;static struct dentry root_d,audio_d,file_d;static struct q6core core;static struct apr_device afe;static struct device dai;static struct mutex lock;static struct flame_audio_provider_view view;static int owner;
static unsigned path_refs,file_refs,cred_refs,pid_refs,allocs,read_calls,read_bytes;static unsigned char disk_bytes[32], user_prefix[24];
static bool board_ok,physical_ok,paths_ok,alias_ok,label_ok,cred_ok;static int path_error,open_error,permission_error,copy_error,read_error;static int mutate_permission,mutate_read,wrong_position,short_read,mutate_label;
static bool flame_cal_board(void){return board_ok;}
static const struct cred*current_cred(void){return &actual_cred;}
static int flame_audio_cal_normal_cred(const struct cred*c){return cred_ok&&c==&actual_cred?0:-EACCES;}
static int flame_cal_resolve_paths(struct path*r,struct path*a){if(path_error)return path_error;*r=root_path;*a=audio_path;path_refs+=2;return 0;}
static bool flame_cal_orig_audio(const struct path*r,const struct path*a){return physical_ok&&r->mnt==root_path.mnt&&a->mnt==audio_path.mnt;}
static bool flame_cal_component(const struct dentry*d,const char*n){return d&&!strcmp(d->name,n);}
static struct inode*file_inode(struct file*f){return f->inode;}
static loff_t i_size_read(struct inode*i){return i->size;}
static int flame_cal_file_paths_current(const struct path*r,const struct path*a,const struct file*f){(void)r;(void)a;(void)f;return alias_ok?0:-EXDEV;}
static int flame_cal_paths_current(const struct path*r,const struct path*a){(void)r;(void)a;return paths_ok?0:-ESTALE;}
static int security_inode_getsecctx(struct inode*i,struct lsm_context*s){static char good[]="u:object_r:persist_audio_file:s0",bad[]="u:object_r:wrong:s0";assert(i==&actual_inode);s->id=LSM_ID_SELINUX;s->context=label_ok?good:bad;s->len=strlen(s->context)+1;if(mutate_label){actual_inode.size=mutate_label;mutate_label=0;}return 0;}
static void security_release_secctx(struct lsm_context*s){(void)s;}
static struct file*filp_open(const char*n,int f,int m){assert(!strcmp(n,"/mnt/vendor/persist/audio/audio.cal")&&f==(O_RDONLY|O_NOFOLLOW|O_NONBLOCK)&&!m);if(open_error)return(struct file*)(intptr_t)open_error;file_refs++;return &actual_file;}
static int security_file_permission(struct file*f,int mode){assert(f==&actual_file&&mode==MAY_READ&&file_refs);if(mutate_permission){actual_inode.size=mutate_permission;mutate_permission=0;}return permission_error;}
static void fput(struct file*f){assert(f==&actual_file&&file_refs);file_refs--;}
static void path_put(struct path*p){assert(p->mnt&&p->dentry&&path_refs);path_refs--;}
static void* kzalloc(size_t n,int flag){(void)flag;allocs++;return calloc(1,n);}
static void kfree_sensitive(void*p){assert(allocs);allocs--;free(p);}
static const struct cred*get_current_cred(void){cred_refs++;return &actual_cred;}
static void put_cred(const struct cred*p){assert(p==&actual_cred&&cred_refs);cred_refs--;}
#define current ((void*)1)
static struct pid*get_task_pid(void*p,int type){assert(p==current&&type==PIDTYPE_TGID);pid_refs++;return &actual_pid;}
static void put_pid(struct pid*p){assert(p==&actual_pid&&pid_refs);pid_refs--;}
static struct pid*task_tgid(void*p){assert(p==current);return &actual_pid;}
static ssize_t kernel_read(struct file*f,void*out,size_t n,loff_t*pos){assert(f==&actual_file&&file_refs&&*pos==0&&n==24);read_calls++;read_bytes+=n;if(read_error)return read_error;size_t count=short_read?23:n;memcpy(out,disk_bytes,count);*pos=wrong_position?32:count;if(mutate_read){actual_inode.size=mutate_read;mutate_read=0;}return count;}
static int crypto_memneq(const void*a,const void*b,size_t n){assert(n==24);return memcmp(a,b,n)!=0;}
static int flame_cal_copy_222(unsigned int cmd,unsigned long arg,bool compat,struct flame_cal_original*out){(void)cmd;(void)arg;(void)compat;if(copy_error)return copy_error;memcpy(out,user_prefix,24);return 0;}
'''
post=r'''
static unsigned cases;
static void reset(loff_t storage){
 assert(!path_refs&&!file_refs&&!cred_refs&&!pid_refs&&!allocs);read_calls=read_bytes=0;
 board_ok=physical_ok=paths_ok=alias_ok=label_ok=cred_ok=true;path_error=open_error=permission_error=copy_error=read_error=mutate_permission=mutate_read=wrong_position=short_read=mutate_label=0;
 root_d=(struct dentry){&root_d,&sb,"/"};audio_d=(struct dentry){&root_d,&sb,"audio"};file_d=(struct dentry){&audio_d,&sb,"audio.cal"};root_path=(struct path){&root_d,&root_d};audio_path=(struct path){&audio_d,&audio_d};actual_inode=(struct inode){S_IFREG|0660,1,storage};actual_file=(struct file){ {&audio_d,&file_d},FMODE_READ,&actual_inode,&actual_cred}; endpoint=(struct file){{0},FMODE_WRITE,0,&actual_cred};view=(struct flame_audio_provider_view){&core,&afe,&dai,1};
 /* Synthetic, non-device fixture for local byte equality/range testing only. */
 struct flame_cal_original good={1,8672,8671,1,8672,8671};memcpy(disk_bytes,&good,24);memcpy(user_prefix,&good,24);memset(disk_bytes+24,0xa5,8);
}
static void preflight_expect(int ret){assert(flame_cirrus_persist_preflight_normal()==ret);assert(!read_calls&&!read_bytes&&!path_refs&&!file_refs&&!allocs);cases++;}
static struct flame_cirrus_persist_source*accept_expect(int ret,unsigned reads){struct flame_cirrus_persist_source*src=0;assert(flame_cirrus_persist_accept_222_locked(&lock,&owner,&endpoint,&view,2,3,0,0,true,&src)==ret);assert(read_calls==reads&&read_bytes==reads*24);if(ret){assert(!src&&!allocs&&!path_refs&&!file_refs&&!cred_refs&&!pid_refs);}else{assert(src&&src->storage_size==actual_inode.size&&allocs==1&&path_refs==2&&file_refs==1&&cred_refs==1&&pid_refs==1);}cases++;return src;}
int main(void){
 char marker[PAGE_SIZE]={0}; assert(test_perm==0444&&test_ops->set==0); assert(test_ops->get(marker,0)==(int)strlen("storage=24,32 read=24\n")&&!strcmp(marker,"storage=24,32 read=24\n"));cases++;
 for(loff_t n=0;n<=128;n++){reset(n);preflight_expect(n==24||n==32?0:-EKEYREJECTED);}
 reset(24);mutate_permission=32;preflight_expect(-ESTALE);reset(32);mutate_permission=24;preflight_expect(-ESTALE);reset(32);mutate_label=24;preflight_expect(-ESTALE);reset(32);actual_inode.i_nlink=2;preflight_expect(-EKEYREJECTED);reset(32);label_ok=false;preflight_expect(-EACCES);reset(32);physical_ok=false;preflight_expect(-EXDEV);reset(32);alias_ok=false;preflight_expect(-EXDEV);reset(32);paths_ok=false;preflight_expect(-ESTALE);reset(32);permission_error=-EACCES;preflight_expect(-EACCES);reset(32);cred_ok=false;preflight_expect(-EACCES);
 reset(24);flame_cirrus_persist_put(accept_expect(0,1));reset(32);struct flame_cirrus_persist_source*src=accept_expect(0,1);struct flame_cirrus_rx_case out;assert(flame_cirrus_persist_case_locked(&lock,&owner,src,&view,2,3,&out)==0);assert(read_calls==1&&read_bytes==24);cases++;actual_inode.size=24;assert(flame_cirrus_persist_case_locked(&lock,&owner,src,&view,2,3,&out)==-ESTALE);cases++;flame_cirrus_persist_put(src);
 reset(23);accept_expect(-EKEYREJECTED,0);reset(33);accept_expect(-EKEYREJECTED,0);reset(32);short_read=1;accept_expect(-EIO,1);reset(32);wrong_position=1;accept_expect(-EIO,1);reset(32);read_error=-EACCES;accept_expect(-EACCES,1);reset(32);mutate_read=24;accept_expect(-ESTALE,1);reset(32);user_prefix[0]^=1;accept_expect(-EKEYREJECTED,1);reset(32);disk_bytes[0]=0;user_prefix[0]=0;accept_expect(-EKEYREJECTED,1);reset(32);memset(disk_bytes+8,0,4);memset(user_prefix+8,0,4);accept_expect(-EKEYREJECTED,1);reset(32);paths_ok=false;accept_expect(-ESTALE,1);reset(32);actual_inode.i_nlink=2;accept_expect(-EKEYREJECTED,0);reset(32);label_ok=false;accept_expect(-EACCES,0);
 printf("Actual production native storage/prefix/preflight/accepted source: %u cases PASS; read only 24, never 8-byte tail; immutable capability; refs balanced\n",cases);return 0;
}
'''
f=p/'test-native-container.c';f.write_text(pre+actual+post);exe=p/'test-native-container'
assert s.count('kernel_read(')==1
assert 'count = kernel_read(f, &authentic, sizeof(authentic), &pos)' in s
assert 'crypto_memneq(&authentic, &normal, sizeof(authentic))' in s
subprocess.run(['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
