// SPDX-License-Identifier: Apache-2.0
#ifndef FLAME_SAMPLE_H
#define FLAME_SAMPLE_H
#include <stdint.h>
#include <math.h>
#include <limits.h>
enum { MISSING=0, REG_ERROR, STREAM_ERROR, NO_DATA, INVALID_DATA, NO_STIMULUS, SHORT_STREAM, VERIFIED };
static const char *const result_words[]={"missing","registration_failure","io_failure","no_callbacks","invalid","needs_stimulus","insufficient_span","verified"};
struct stream { int type, handle, dims, present, registered, ioerror, n, changes, stale, invalid, badorder, foreign, rises, falls; int64_t first,last,gap,start; float prev[6],lo[6],hi[6]; };
static void observe(struct stream *s,int handle,int type,int version,int valid_size,int64_t ts,int64_t now,const float *data){
  if(type!=s->type||handle!=s->handle||!s->registered) {s->foreign++;return;}
  if(ts<=0||version!=valid_size||now<=0||ts>now+100000000LL){s->invalid++;return;}
  // An on-change HAL can legitimately return its cached initial sample. It doesn't prove a fresh read.
  if(ts<s->start){s->stale++;return;}
  if(s->n&&ts<=s->last){s->badorder++;return;}
  for(int j=0;j<s->dims;j++) if(!isfinite(data[j])){s->invalid++;return;}
  if((type==5||type==8)&&data[0]<0){s->invalid++;return;}
  if(type==6&&(data[0]<100.0f||data[0]>1200.0f)){s->invalid++;return;}
  if(type==5&&data[0]>10000000.0f){s->invalid++;return;}
  if(type==8&&data[0]>10.0f){s->invalid++;return;}
  int xyz=0;float bound=0.0f;
  if(type==1||type==35||type==10){xyz=3;bound=200.0f;}
  if(type==4||type==16){xyz=3;bound=100.0f;}
  if(type==2||type==14){xyz=3;bound=5000.0f;}
  if(type==9){xyz=3;bound=50.0f;}
  for(int j=0;j<xyz;j++)if(fabsf(data[j])>bound){s->invalid++;return;}
  if(type==11||type==15||type==20){
    float q2=0;for(int j=0;j<4;j++)q2+=data[j]*data[j];
    if(q2<0.65f||q2>1.35f){s->invalid++;return;}
  }
  if(type==5&&s->n){if(data[0]>s->prev[0]+0.05f)s->rises++;if(data[0]<s->prev[0]-0.05f)s->falls++;}
  int different=0;
  for(int j=0;j<s->dims;j++){float v=data[j];if(!s->n){s->lo[j]=s->hi[j]=v;}else {if(v!=s->prev[j])different=1;if(v<s->lo[j])s->lo[j]=v;if(v>s->hi[j])s->hi[j]=v;}s->prev[j]=v;}
  if(!s->n)s->first=ts;else if(ts-s->last>s->gap)s->gap=ts-s->last;
  s->last=ts;s->changes+=different;s->n++;
}
static int result(const struct stream *s){
  if(!s->present)return MISSING;
  if(!s->registered)return REG_ERROR;
  if(s->ioerror)return STREAM_ERROR;
  if(s->invalid||s->badorder||s->foreign)return INVALID_DATA;
  if(!s->n)return NO_DATA;
  // Flame's reported TMD3702V near/far Android distance is binary:
  // require actual fresh near (~0cm) and far (~5cm) evidence in BOTH windows.
  // Tiny positive jitter or an initial FAR event is not a near/far test.
  if(s->type==8)return s->changes&&s->lo[0]<=0.5f&&s->hi[0]>=4.0f?VERIFIED:NO_STIMULUS;
  // Deliberate cover/uncover twice in each window, not just arbitrary float jitter.
  if(s->type==5){
    float span=s->hi[0]-s->lo[0];
    return s->n>=3&&s->rises&&s->falls&&span>=0.5f&&
           (span>=5.0f||span>=0.2f*s->hi[0])?VERIFIED:NO_STIMULUS;
  }
  // Pressure is meaningful even in a stationary room. Angular/linear/magnetic streams
  // must also respond while the tester rotates the handset in each independent window.
  if(s->n<(s->type==6?2:8)||s->last-s->first<500000000LL)return SHORT_STREAM;
  if(s->type!=6){
    float span=0.0f;
    int dims=(s->type==11||s->type==15||s->type==20)?4:3;
    for(int j=0;j<dims;j++)if(s->hi[j]-s->lo[j]>span)span=s->hi[j]-s->lo[j];
    float minspan=0.0f;
    if(s->type==1||s->type==35)minspan=0.5f;
    else if(s->type==4||s->type==16)minspan=0.05f;
    else if(s->type==2||s->type==14)minspan=2.0f;
    else if(s->type==9||s->type==10)minspan=0.15f;
    else if(s->type==11||s->type==15||s->type==20)minspan=0.01f;
    if(!s->changes||span<minspan)return NO_STIMULUS;
  }
  return VERIFIED;
}
#endif
