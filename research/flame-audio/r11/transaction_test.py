"""C fault injection. Run the production fm_transaction body with test doubles, no APR or hardware."""
from pathlib import Path as P
import subprocess,tempfile
c=P('common/sound/soc/qcom/qdsp6/flame-media.c').read_text()
assert 'CMD_RUN' not in c and 'q6asm_write' not in c and 'q6afe_port_start' not in c
pre=r'''
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <string.h>
#define FM_GLOBAL_SIZE 39588
#define FM_RX 56
#define FM_PRIMARY 4
#define FM_DEEP 0
#define LEGACY_PCM_MODE 0
#define FORMAT_LINEAR_PCM 0
#define CMD_CLOSE 4
#define ADM_PATH_PLAYBACK 1
#define BIT(x) (1<<x)
#define IS_ERR(p) ((intptr_t)(p)<0)
#define PTR_ERR(p) ((int)(intptr_t)(p))
struct firmware {const void *data; int size;};
struct flame_core_global_ack {unsigned transaction;};
struct route_payload {int num_copps; int port_id[1]; int session_id; int copp_idx[1];};
struct fm_profile {int bits;unsigned adm_top;int app;};
struct flame_audio_provider_view {void *core,*afe,*afe_dai_dev;};
struct audio_client {int session;} a;
struct q6copp {int index;} d;
'''
pre+=c[c.index('enum fm_field {'):c.index('struct flame_media {')]
pre+=r'''
struct flame_media {int report[F_N]; unsigned afe_transaction;void *stream,*routing;};
static int inject,registered,close_a,close_d,free_a,checkno,failcheck,acquired,got_a,got_d,pp,rx,tx;
static int point(int id){return inject==id ? -EIO : 0;}
static int q6core_flame_global_ack_ticket(void*c,void*v,struct flame_core_global_ack*t){t->transaction=33;return registered?0:-EAGAIN;}
static int q6core_flame_register_mapped(void*c,void*d,const struct firmware*f,int*step){assert(f->size==39588);for(int i=33;i<=37;i++){if(point(i)){*step=i;return -EIO;}}registered=!point(13);return point(13);}
static int q6core_flame_global_ack_check(void*c,void*v,struct flame_core_global_ack*t){assert(registered&&t->transaction==33);return ++checkno==failcheck?-ESTALE:0;}
static int flame_apr_prepare(void *v,int n){assert(n==1340||n==4200||n==572);return point(n==1340?30:n==572?31:32);}
static int q6afe_flame_static_prepare(void*d,void*c,struct flame_core_global_ack*t,const struct fm_profile*p,bool is_tx,int*s){
 assert(*s==(is_tx?16:14));if(is_tx)tx++;else rx++;if(point(*s))return -EIO;return point(++*s);}
static struct audio_client *q6asm_flame_acquire(void *stream,int id,const struct fm_profile *p){
 assert((id==4&&p->bits==16)||(id==0&&p->bits==24));a.session=id+1;if(point(18))return (void*)(intptr_t)-EIO;acquired++;return &a;}
static int q6asm_get_session_id(struct audio_client *ac){return ac->session;}
static int q6asm_open_write(struct audio_client *ac,int s,int f,int q,int bits,bool gap){
 assert(s==1&&!f&&!q&&!gap);got_a+=!point(19);return point(19);}
static int q6asm_media_format_block_multi_ch_pcm(struct audio_client *ac,int s,int rate,int ch,void*map,int bits){
 assert(rate==48000 && ch==2 && s==1 && !map && (bits==16||bits==24));return point(20);}
static int q6asm_flame_set(struct audio_client *a,const struct fm_profile *p){return point(21);}
static struct q6copp *q6adm_open(void*dev,int port,int path,int rate,int ch,unsigned top,int perf,int bits,int app,int id){
 assert(top==0x10000aaa && id==513 && port==56 && path==1 && rate==48000 && ch==2 && !perf);
 assert((bits==16&&app==69936)||(bits==24&&app==69940));if(point(22))return (void*)(intptr_t)-EIO;got_d++;return &d;}
static int q6adm_get_copp_id(struct q6copp*c){return 3;}
static int q6adm_matrix_map(void*dev,int path,struct route_payload r,int perf){
 assert(r.num_copps==1 && r.port_id[0]==56 && r.session_id==a.session && r.copp_idx[0]==3);return point(23);}
static int q6adm_flame_set(struct q6copp*c,const struct fm_profile*p){pp++;return point(24);}
static int q6asm_cmd(struct audio_client*ac,int s,int cmd){assert(cmd==4&&s==1);close_a++;return point(25);}
static int q6adm_close(void*dev,struct q6copp*c){close_d++;return point(26);}
static void q6asm_audio_client_free(struct audio_client*ac){free_a++;}
'''
body=c[c.index('static int fm_transaction('):c.index('static int fm_run(')]
main=r'''
static struct flame_audio_provider_view v;
static void run(struct flame_media *m, int mode, int expected, int lost) {
 struct fm_profile p={mode==1?16:24,0x10000aaa,mode==1?69936:69940};
 checkno=0;failcheck=lost;inject=expected;
 close_a=close_d=free_a=acquired=got_a=got_d=pp=rx=tx=0;
 memset(m->report,0,sizeof(m->report));m->report[F_MODE]=mode;
 int cached=m->afe_transaction;
 int r=fm_transaction(m,&v,&p,"stub");
 assert(close_a==got_a && close_d==got_d && free_a==acquired && pp<=1);
 if(lost){assert(r==-ESTALE);return;}
 if(expected){assert(r==-EIO && m->report[F_STEP]==expected);return;}
 assert(r==0 && m->report[F_FLAGS]==(cached?2041:1023) && got_d==1 && got_a==1 && pp==1);
 assert(tx==!cached && rx==!cached);
}
int main(void){
 for(int mode=1;mode<=2;mode++){
  struct flame_media m={0}; registered=0;run(&m,mode,0,0);
  int checks=checkno;run(&m,mode==1?2:1,0,0);
  for(int i=13;i<=37;i++){
   if(i>=27&&i<=30)continue;
   struct flame_media fail={0};registered=0;run(&fail,mode,i,0);
  }
  for(int j=1;j<=checks;j++){
   struct flame_media stale={0};registered=0;run(&stale,mode,0,j);
  }
  printf("mode=%d PASS fresh + cached, injected failures at 21 steps, %d stale tickets, all acquired resources balanced\n",mode,checks);
 }
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=P(tmp)/'flow.c';p.write_text(pre+body+main)
 subprocess.run(['cc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',tmp+'/flow'],check=True)
 subprocess.run([tmp+'/flow'],check=True)
