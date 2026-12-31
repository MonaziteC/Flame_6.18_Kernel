// SPDX-License-Identifier: Apache-2.0
#ifndef FLAME_SAMPLE_H
#define FLAME_SAMPLE_H
#include <stdint.h>
#include <math.h>
#include <limits.h>
enum { MISSING=0, REG_ERROR, STREAM_ERROR, NO_DATA, INVALID_DATA, NO_STIMULUS, SHORT_STREAM, VERIFIED };
static const char *const result_words[]={"missing","registration_failure","io_failure","no_callbacks","invalid","needs_stimulus","insufficient_span","verified"};
struct stream { int type, handle, dims, present, registered, ioerror, n, changes, stale, invalid, badorder, foreign; int64_t first,last,gap,start; float prev[6],lo[6],hi[6]; };
static void observe(struct stream *s,int handle,int type,int version,int valid_size,int64_t ts,int64_t now,const float *data){
  if(type!=s->type||handle!=s->handle||!s->registered) {s->foreign++;return;}
  if(ts<=0||version!=valid_size||now<=0||ts>now+100000000LL){s->invalid++;return;}
  // An on-change HAL can legitimately return its cached initial sample. It doesn't prove a fresh read.
  if(ts<s->start){s->stale++;return;}
  if(s->n&&ts<=s->last){s->badorder++;return;}
  for(int j=0;j<s->dims;j++) if(!isfinite(data[j])){s->invalid++;return;}
  if((type==5||type==8)&&data[0]<0){s->invalid++;return;}
  if(type==6&&data[0]<=0){s->invalid++;return;}
  int different=0;
  for(int j=0;j<s->dims;j++){float v=data[j];if(!s->n){s->lo[j]=s->hi[j]=v;}else {if(v!=s->prev[j])different=1;if(v<s->lo[j])s->lo[j]=v;if(v>s->hi[j])s->hi[j]=v;}s->prev[j]=v;}
  if(!s->n)s->first=ts;else if(ts-s->last>s->gap)s->gap=ts-s->last;
  s->last=ts;s->changes+=different;s->n++;
}
static int result(const struct stream *s){
  if(!s->present)return MISSING;
  if(!s->registered)return REG_ERROR;
  if(s->ioerror)return STREAM_ERROR;
  if(s->invalid||s->badorder)return INVALID_DATA;
  if(!s->n)return NO_DATA;
  // Flame's reported TMD3702V near/far Android distance is binary:
  // require actual fresh near (~0cm) and far (~5cm) evidence in BOTH windows.
  // Tiny positive jitter or an initial FAR event is not a near/far test.
  if(s->type==8)return s->changes&&s->lo[0]<=0.5f&&s->hi[0]>=4.0f?VERIFIED:NO_STIMULUS;
  if(s->type==5)return s->changes?VERIFIED:NO_STIMULUS;
  // Pressure is meaningful even in a stationary room. Angular/linear/magnetic streams
  // must also respond while the tester rotates the handset in each independent window.
  if(s->n<(s->type==6?2:8)||s->last-s->first<500000000LL)return SHORT_STREAM;
  if(s->type!=6&&!s->changes)return NO_STIMULUS;
  return VERIFIED;
}
#endif
