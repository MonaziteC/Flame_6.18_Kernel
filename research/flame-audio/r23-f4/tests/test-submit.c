#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <sound/asound.h>
static int mocked_ioctl(int fd,unsigned long cmd,...);
#define ioctl mocked_ioctl
#include "flame_native_pcm_submit.h"
#undef ioctl
enum { WR=1, ST=2 };
struct result {int op,rc,err,state;long done;unsigned long avail;};
static struct result seq[32]; static int num,cursor;
static unsigned char input[2400],pad[1920];
static size_t source_frame,submitted,cap;static bool packed;
static int writes,states;
static int mocked_ioctl(int fd,unsigned long cmd,...){
    assert(fd==5&&cursor<num);
    struct result r=seq[cursor++];
    va_list ap;va_start(ap,cmd);void *ptr=va_arg(ap,void*);va_end(ap);
    errno=r.err;
    if (cmd==SNDRV_PCM_IOCTL_WRITEI_FRAMES){
        struct snd_xferi *x=ptr;assert(r.op==WR);writes++;
        if(packed){
            unsigned char *p=x->buf;assert(p==pad&&x->frames<=cap/8);
            for(size_t k=0;k<(size_t)x->frames*2;k++){
                size_t j=source_frame*6+3*k;
                assert(p[4*k]==0&&p[4*k+1]==input[j]&&p[4*k+2]==input[j+1]&&p[4*k+3]==input[j+2]);
            }
        }else assert(x->buf==input+source_frame*4);
        x->result=r.done;
        if(!r.rc&&r.done>0&&(unsigned long)r.done<=x->frames){source_frame+=r.done;submitted+=r.done;}
    }else{
        assert(cmd==SNDRV_PCM_IOCTL_STATUS&&r.op==ST);states++;
        struct snd_pcm_status *s=ptr;s->state=r.state;s->avail=r.avail;
    }
    return r.rc;
}
static void setup(const struct result*s,int n,bool p,size_t c){
    memcpy(seq,s,n*sizeof(*s));num=n;cursor=writes=states=0;source_frame=submitted=0;packed=p;cap=c;
}
#define W(n) {WR,0,0,0,n,0}
#define S(state,avail) {ST,0,0,state,0,avail}
#define WERR(err,n) {WR,-1,err,0,n,0}
int main(void){
    for(unsigned i=0;i<sizeof(input);i++)input[i]=(unsigned char)(i*71u+13u);
    struct pcm pcm={.fd=5,.buffer=480};size_t a;bool u;int ret;
    {
        struct result s[]={W(240),S(SNDRV_PCM_STATE_RUNNING,240)};
        setup(s,2,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(!ret&&!u&&a==960&&writes==1&&states==1&&cursor==num);
    }{
        struct result s[]={W(100),S(SNDRV_PCM_STATE_PREPARED,380)};
        setup(s,2,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(!ret&&!u&&a==400&&writes==1&&states==1&&cursor==num);
    }{
        struct result s[]={W(240),S(SNDRV_PCM_STATE_PREPARED,240)};
        setup(s,2,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EPIPE&&!u&&a==960&&writes==1&&states==1&&cursor==num);
    }{
        struct result s[]={W(240),S(SNDRV_PCM_STATE_XRUN,240)};
        setup(s,2,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EPIPE&&a==960&&writes==1&&cursor==num);
    }{
        struct result s[]={W(240),S(SNDRV_PCM_STATE_RUNNING,240),W(50),S(SNDRV_PCM_STATE_RUNNING,430)};
        setup(s,4,true,sizeof(pad));ret=flame_pcm_submit(&pcm,input,2400,true,pad,cap,240,&a,&u);
        assert(!ret&&!u&&a==290*6&&submitted==290&&writes==2&&states==2&&cursor==num);
    }{
        struct result s[]={W(240),S(SNDRV_PCM_STATE_RUNNING,240),WERR(EFAULT,0)};
        setup(s,3,true,sizeof(pad));ret=flame_pcm_submit(&pcm,input,2400,true,pad,cap,240,&a,&u);
        assert(ret==-EFAULT&&u&&a==240*6&&writes==2&&states==1&&cursor==num);
    }{
        struct result s[]={WERR(EINTR,0)};
        setup(s,1,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EINTR&&!a&&!u&&writes==1&&states==0&&cursor==num);
    }{
        struct result s[]={W(0)};
        setup(s,1,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EIO&&!a&&!u&&writes==1&&cursor==num);
    }{
        struct result s[]={W(241)};
        setup(s,1,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EPROTO&&!a&&u&&writes==1&&cursor==num);
    }{
        struct result s[]={W(240),{ST,-1,EIO,0,0,0}};
        setup(s,2,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EIO&&a==960&&u&&writes==1&&states==1&&cursor==num);
    }{
        struct result s[]={W(240),S(SNDRV_PCM_STATE_PREPARED,481)};
        setup(s,2,false,0);ret=flame_pcm_submit(&pcm,input,960,false,NULL,0,240,&a,&u);
        assert(ret==-EPROTO&&a==960&&u&&writes==1&&states==1&&cursor==num);
    }
    puts("PASS 11 independent F2 real submit-helper cases: exact partial prefix, Q31 byte conversion, no retry, prefill/hidden START/XRUN/status failure, uncertain copyback. No hardware.");
}
