// SPDX-License-Identifier: Apache-2.0
#ifndef FLAME_QUEUE_WINDOW_H
#define FLAME_QUEUE_WINDOW_H
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
// These are public NDK looper constants. Target builds verify parity below.
enum { FW_POLL_ERROR=-4, FW_INPUT=1, FW_ERROR=4, FW_HANGUP=8, FW_INVALID=16 };
enum { WIN_CLOCK=-3, WIN_READ=-2, WIN_WAIT=-1, WIN_COMPLETE=0 };
enum { FW_EVENTS=256, FW_BATCHES=16 };
struct window_ops {
 int64_t (*now)(void *);
 int (*wait)(void *,int);
 long (*read)(void *); // return event count, 0 empty, negative error
};
struct window_stats { int64_t elapsed_ms; int waits, idle, drains, reads, empties, interrupted; long read_error; };
static int fw_poll_state(int id,int events,int wanted){
 if(id==FW_POLL_ERROR)return -1;
 if(id!=wanted)return 0; // TIMEOUT, WAKE, CALLBACK, unrelated id
 if(events&(FW_ERROR|FW_HANGUP|FW_INVALID))return -1;
 return !!(events&FW_INPUT);
}
/* A socket/looper can become idle while SensorEventQueue retains events in its
 * own receive array. After a readable notification, drain directly. Normal
 * EAGAIN/zero ends the drain, not the measuring window. No hasEvents oracle.
 * Monotonic checks run even under sustained input or repeated EINTR. */
static int fw_window(const struct window_ops *ops,void *ctx,int64_t duration_ms,struct window_stats *s){
 int64_t start=ops->now(ctx),now;
 if(start<0||duration_ms<=0||duration_ms>(INT64_MAX-start)/1000000LL)return WIN_CLOCK;
 int64_t deadline=start+duration_ms*1000000LL,prev=start;
 bool draining=false;
 for(;;){
  now=ops->now(ctx);if(now<prev)return WIN_CLOCK;prev=now;
  s->elapsed_ms=(now-start)/1000000LL;
  if(now>=deadline)return WIN_COMPLETE;
  if(!draining){
   int64_t remain=deadline-now;
   int timeout=remain>100000000LL?100:(int)((remain+999999LL)/1000000LL);
   int rc=ops->wait(ctx,timeout);s->waits++;
   if(rc<0)return WIN_WAIT;
   if(!rc){s->idle++;continue;}
   draining=true;s->drains++;
  }
  // Bound each burst but continue pending internal buffered events without
  // waiting for another fd edge. End of the outer/inner window is independent.
  for(unsigned batch=0;batch<FW_BATCHES;batch++){
   now=ops->now(ctx);if(now<prev)return WIN_CLOCK;prev=now;
   s->elapsed_ms=(now-start)/1000000LL;
   if(now>=deadline)return WIN_COMPLETE;
   long n=ops->read(ctx);s->reads++;
   if(n==0||n==-EAGAIN||n==-EWOULDBLOCK){s->empties++;draining=false;break;}
   if(n==-EINTR){s->interrupted++;continue;}
   if(n<0||n>FW_EVENTS){s->read_error=n;return WIN_READ;}
  }
 }
}
#endif
