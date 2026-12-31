// SPDX-License-Identifier: Apache-2.0
// Synthetic transport controls only; never emitted as real handset samples.
#include <assert.h>
#include <stdio.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include "queue_window.h"
struct fixture {
 int64_t time;
 int id, flags, ready_at, ready_flags, waits, reads, event_count;
 int bad_read, broken_poll, interrupted, bursts, zero, saturated;
};
static int64_t tick(void *ctx){return ((struct fixture*)ctx)->time;}
static int wait_for_events(void *ctx,int timeout){
 struct fixture *f=ctx;assert(timeout>=1&&timeout<=100);
 f->time+=(int64_t)timeout*1000000LL;f->waits++;
 if(f->broken_poll)return fw_poll_state(FW_POLL_ERROR,0,7);
 if(f->waits==f->ready_at)return fw_poll_state(7,f->ready_flags,7);
 return fw_poll_state(f->id,f->flags,7);
}
static long fake_read(void *ctx){
 struct fixture *f=ctx;int n=++f->reads;
 if(f->bad_read)return f->bad_read;
 if(f->zero)return 0;
 if(f->saturated){f->time+=5000000;return 12;}
 if(f->interrupted&&n==1){f->time+=1000000;return -EINTR;}
 if(n<=(f->bursts+f->interrupted)){f->event_count+=12;return 12;}
 return n==f->bursts+f->interrupted+1?-EAGAIN:0;
}
static const struct window_ops ops={tick,wait_for_events,fake_read};
static int old_has(int fd){
 struct pollfd p={fd,POLLIN,0};int n=poll(&p,1,0);if(n<0)return -errno;
 if(p.revents!=POLLIN)return -1;
 return n?1:0;
}
int main(void){
 int s[2];assert(socketpair(AF_UNIX,SOCK_SEQPACKET,0,s)==0);
 assert(old_has(s[0])==-1);assert(write(s[1],"x",1)==1);assert(old_has(s[0])==1);
 char c;assert(read(s[0],&c,1)==1&&c=='x');assert(old_has(s[0])==-1);close(s[0]);close(s[1]);
 puts("Observed old hasEvents control ordering: empty -> -1; queued -> 1; drained -> -1.");
 struct fixture f={.id=-3,.flags=0};struct window_stats q={0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_COMPLETE&&q.elapsed_ms==5000&&q.idle==50&&!q.reads);
 puts("PASS empty queue for entire 5 seconds; no I/O failure or fabricated data");
 f=(struct fixture){.id=-3,.flags=FW_HANGUP,.ready_at=2,.ready_flags=FW_INPUT,.bursts=20,.interrupted=1};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_COMPLETE&&q.elapsed_ms==5000&&q.drains==1&&q.reads==22&&q.interrupted==1&&q.empties==1&&f.event_count==240);
 puts("PASS >16 nonempty batches drain across budget even with no new wake, then normal EAGAIN continues five seconds");
 f=(struct fixture){.id=-1,.ready_at=1,.ready_flags=FW_INPUT,.zero=1};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_COMPLETE&&q.elapsed_ms==5000&&q.reads==1&&q.empties==1);
 puts("PASS spurious readability then empty queue returning 0");
 f=(struct fixture){.id=-3,.ready_at=1,.ready_flags=FW_INPUT,.saturated=1};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_COMPLETE&&q.elapsed_ms==5000&&q.waits==1&&q.reads==980);
 puts("PASS saturated stream still exits at the 5 second deadline");
 f=(struct fixture){.id=-3,.ready_at=1,.ready_flags=FW_INPUT|FW_HANGUP};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_WAIT&&q.elapsed_ms<5000&&!q.reads);
 f=(struct fixture){.id=-3,.ready_at=1,.ready_flags=FW_INVALID};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_WAIT&&q.elapsed_ms<5000);
 f=(struct fixture){.id=-3,.broken_poll=1};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_WAIT);
 f=(struct fixture){.id=-3,.ready_at=1,.ready_flags=FW_INPUT,.bad_read=-EPIPE};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_READ&&q.read_error==-EPIPE);
 f=(struct fixture){.id=-3,.ready_at=1,.ready_flags=FW_INPUT,.bad_read=FW_EVENTS+1};q=(struct window_stats){0};
 assert(fw_window(&ops,&f,5000,&q)==WIN_READ&&q.read_error==FW_EVENTS+1);
 puts("PASS real HANGUP, INVALID, poll/read failure and invalid count fail closed.");
 f=(struct fixture){.time=-1,.id=-3};q=(struct window_stats){0};assert(fw_window(&ops,&f,5000,&q)==WIN_CLOCK);
 printf("PASS monotonic clock failure; fixture only, no device samples.\n");
}
