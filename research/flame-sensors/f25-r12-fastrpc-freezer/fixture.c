/* SPDX-License-Identifier: GPL-2.0 */
/* Extracted production selectors and wait dispatcher, host ABI fixture only. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stddef.h>
typedef uint32_t u32;
#define SDSP_DOMAIN_ID 2
#define SENSORS_PD 2
#define FLAME_REVERSE_LISTENER_HANDLE 3
#define FLAME_REVERSE_LISTENER_SC 0x04020200U
#define FLAME_REVERSE_LISTENER1_HANDLE 7
#define FLAME_REVERSE_LISTENER1_SC 0x06020200U
#define CONFIG_FREEZER 1
#define IS_ENABLED(x) (x)
#define KUIDT_INIT(x) (x)
#define TASK_KILLABLE 0x102
#define TASK_FREEZABLE 0x2000
#define HZ 250
#define ERESTARTSYS 512
#define pr_info_once(...) ((void)0)
struct device_node {int id,refs; const char *name,*compat,*model,*label;u32 board[2],msm[2],pid;bool nonsecure;struct device_node *parent;};
struct device {struct device_node *of_node;struct device *parent;};
struct rpmsg_device {struct {char name[32];} id;struct device dev;};
struct fastrpc_channel_ctx {bool flame_freezable_listener,sdsp_dma_quirk;int domain_id;};
struct fastrpc_session_ctx {struct device *dev;};
struct fastrpc_user {struct fastrpc_channel_ctx *cctx;struct fastrpc_session_ctx *sctx;int pd;};
struct fastrpc_invoke_args {uint64_t ptr,length;int32_t fd;u32 attr;};
struct completion {int value;};
struct fastrpc_invoke_ctx {struct completion work;};
static struct {int id;} init_user_ns, nested_user_ns;
static void *cur_ns=&init_user_ns;
static unsigned real_uid=1000,euid=1000,fsuid=1000;
static void *current_user_ns(void){return cur_ns;}
static unsigned current_uid(void){return real_uid;}
static unsigned current_euid(void){return euid;}
static unsigned current_fsuid(void){return fsuid;}
static bool uid_eq(unsigned a,unsigned b){return a==b;}
static int last_wait,wait_result;
static unsigned state_seen;
static struct completion *actual_completion;
static int wait_for_completion_timeout(struct completion *p,unsigned ticks){last_wait=1;actual_completion=p;assert(ticks==10*HZ);return wait_result;}
static int wait_for_completion_interruptible(struct completion *p){last_wait=2;actual_completion=p;return wait_result;}
static int wait_for_completion_state(struct completion *p,unsigned state){last_wait=3;actual_completion=p;state_seen=state;return wait_result;}
static struct device_node root,edge,rproc,rpc,other;
static bool google_compat;
static struct device_node *get(struct device_node *p){if(p)p->refs++;return p;}
static void of_node_put(struct device_node *p){if(p){assert(p->refs>0);p->refs--;}}
static bool of_machine_is_compatible(const char *s){return google_compat&&!strcmp(s,"google,floral-sm8150");}
static struct device_node *of_find_node_by_path(const char *s){return !strcmp(s,"/")?get(&root):!strcmp(s,"/soc@0/remoteproc@5c00000")?get(&rproc):NULL;}
static struct device_node *of_get_parent(struct device_node *p){return get(p->parent);}
static bool of_device_is_compatible(struct device_node *p,const char *s){return p->compat&&!strcmp(p->compat,s);}
static bool of_node_name_eq(struct device_node *p,const char *s){return p->name&&!strcmp(p->name,s);}
static int of_property_read_string(struct device_node *p,const char *n,const char **v){*v=!strcmp(n,"model")?p->model:!strcmp(n,"label")?p->label:NULL;return *v?0:-EINVAL;}
static int of_property_read_u32_array(struct device_node *p,const char *n,u32 *v,size_t count){assert(count==2);const u32 *s=!strcmp(n,"qcom,board-id")?p->board:!strcmp(n,"qcom,msm-id")?p->msm:NULL;if(!s)return -EINVAL;memcpy(v,s,2*sizeof(*v));return 0;}
static int of_property_read_u32(struct device_node *p,const char *n,u32 *v){if(strcmp(n,"qcom,remote-pid"))return -EINVAL;*v=p->pid;return 0;}
static bool of_property_read_bool(struct device_node *p,const char *n){return !strcmp(n,"qcom,non-secure-domain")&&p->nonsecure;}
/* PROD */
static void check_refs(void){assert(!root.refs&&!edge.refs&&!rproc.refs&&!rpc.refs&&!other.refs);}
static void init(void){
 google_compat=true;
 root=(struct device_node){.name="/",.model="Google Pixel 4",.board={0x61e05,0},.msm={339,0x20000}};
 rproc=(struct device_node){.name="remoteproc",.compat="qcom,sm8150-slpi-pas"};
 edge=(struct device_node){.name="glink-edge",.label="dsps",.pid=3,.parent=&rproc};
 rpc=(struct device_node){.name="fastrpc",.label="sdsp",.compat="qcom,fastrpc",.nonsecure=true,.parent=&edge};
 other=rproc;
 cur_ns=&init_user_ns;real_uid=euid=fsuid=1000;
}
static unsigned lanes;
#define CHECK(expr) do{assert(expr);lanes++;}while(0)
static void physical(void){
 struct device parent={.of_node=&edge};
 struct rpmsg_device rp={.id={"fastrpcglink-apps-dsp"},.dev={.of_node=&rpc,.parent=&parent}};
 init();CHECK(fastrpc_flame_sdsp_listener(&rp));check_refs();
 #define TEST_BAD(edit) do{init();edit;CHECK(!fastrpc_flame_sdsp_listener(&rp));check_refs();}while(0)
 TEST_BAD(google_compat=false);
 TEST_BAD(root.model="Google Pixel 4 XL");
 TEST_BAD(root.board[0]=0x61e06);
 TEST_BAD(root.board[1]=1);
 TEST_BAD(root.msm[0]=340);
 TEST_BAD(root.msm[1]=1);
 TEST_BAD(rpc.compat="qcom,other");
 TEST_BAD(rpc.label="adsp");
 TEST_BAD(rpc.nonsecure=false);
 TEST_BAD(edge.name="qmi-edge");
 TEST_BAD(edge.label="lpass");
 TEST_BAD(edge.pid=2);
 TEST_BAD(edge.parent=&other);
 TEST_BAD(edge.parent=NULL);
 TEST_BAD(rproc.compat="qcom,sm8150-adsp-pas");
 init();rp.dev.parent=NULL;CHECK(!fastrpc_flame_sdsp_listener(&rp));check_refs();
 rp.dev.parent=&parent;rp.dev.of_node=NULL;CHECK(!fastrpc_flame_sdsp_listener(&rp));check_refs();
 rp.dev.of_node=&rpc;parent.of_node=&other;CHECK(!fastrpc_flame_sdsp_listener(&rp));check_refs();
 parent.of_node=&edge;strcpy(rp.id.name,"IPCRTR");CHECK(!fastrpc_flame_sdsp_listener(&rp));check_refs();
 #undef TEST_BAD
}
static void waits(void){
 struct device dev={0};struct fastrpc_session_ctx sess={.dev=&dev};
 struct fastrpc_channel_ctx c={0};struct fastrpc_user fl={.cctx=&c,.sctx=&sess};
 struct fastrpc_invoke_ctx ctx={0};struct fastrpc_invoke_args a[4]={0};
 for(int mask=0;mask<4096;mask++){
  init();c=(struct fastrpc_channel_ctx){.flame_freezable_listener=true,.sdsp_dma_quirk=true,.domain_id=2};fl.pd=2;
  a[0]=(struct fastrpc_invoke_args){.ptr=0x1000,.length=16,.fd=-1};
  a[2]=(struct fastrpc_invoke_args){.ptr=0x2000,.length=16,.fd=-1};
  u32 kernel=0,handle=3,sc=FLAME_REVERSE_LISTENER_SC;const struct fastrpc_invoke_args *argp=a;
  if(mask&1)c.flame_freezable_listener=false;
  if(mask&2)c.sdsp_dma_quirk=false;
  if(mask&4)c.domain_id=0;
  if(mask&8)fl.pd=1;
  if(mask&16)cur_ns=&nested_user_ns;
  if(mask&32)real_uid=1046;
  if(mask&64)euid=0;
  if(mask&128)fsuid=0;
  if(mask&256)kernel=1;
  if(mask&512)handle=7;
  if(mask&1024)sc=0x06020200;
  if(mask&2048)argp=NULL;
  CHECK(fastrpc_flame_reverse_listener(&fl,kernel,handle,sc,argp)==((mask==0)||(mask==1536)));
  last_wait=0;state_seen=0;wait_result=kernel?1:-ERESTARTSYS;
  int ret=fastrpc_wait_invoke(&fl,&ctx,kernel,handle,sc,argp);
  CHECK(last_wait==(kernel?1:(mask==0||mask==1536)?3:2));
  CHECK(actual_completion==&ctx.work);
  CHECK(ret==(kernel?0:-ERESTARTSYS));
  CHECK(state_seen==((mask==0||mask==1536)?(TASK_KILLABLE|TASK_FREEZABLE):0));
 }
 init();c=(struct fastrpc_channel_ctx){true,true,2};fl.pd=2;
 a[0]=(struct fastrpc_invoke_args){.ptr=0x1000,.length=16,.fd=-1};
 a[2]=(struct fastrpc_invoke_args){.ptr=0x2000,.length=16,.fd=-1};
 #define BAD_SHAPE(edit,fix) do{edit;CHECK(!fastrpc_flame_reverse_listener(&fl,0,3,FLAME_REVERSE_LISTENER_SC,a));fix;}while(0)
 BAD_SHAPE(a[0].ptr=0,a[0].ptr=0x1000);
 BAD_SHAPE(a[2].ptr=0,a[2].ptr=0x2000);
 BAD_SHAPE(a[0].length=15,a[0].length=16);
 BAD_SHAPE(a[2].length=17,a[2].length=16);
 BAD_SHAPE(a[0].fd=1,a[0].fd=-1);
 BAD_SHAPE(a[2].fd=1,a[2].fd=-1);
 BAD_SHAPE(a[0].attr=1,a[0].attr=0);
 BAD_SHAPE(a[2].attr=1,a[2].attr=0);
 #undef BAD_SHAPE
 wait_result=0;CHECK(fastrpc_wait_invoke(&fl,&ctx,1,3,FLAME_REVERSE_LISTENER_SC,a)==-ETIMEDOUT);
 wait_result=0;CHECK(!fastrpc_wait_invoke(&fl,&ctx,0,3,FLAME_REVERSE_LISTENER_SC,a));CHECK(last_wait==3);
 CHECK(!fastrpc_wait_invoke(&fl,&ctx,0,7,FLAME_REVERSE_LISTENER1_SC,a));CHECK(last_wait==3);
 CHECK(!fastrpc_flame_reverse_listener(&fl,0,3,FLAME_REVERSE_LISTENER1_SC,a));
 CHECK(!fastrpc_flame_reverse_listener(&fl,0,7,FLAME_REVERSE_LISTENER_SC,a));
 CHECK(!fastrpc_flame_reverse_listener(&fl,0,8,FLAME_REVERSE_LISTENER1_SC,a));
}
int main(void){physical();waits();printf("PASS %u extracted production physical/UID/wire/wait lanes; actual same completion and negative return preserved. Not a scheduler/device test.\n",lanes);return 0;}
