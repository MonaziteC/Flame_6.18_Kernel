/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef FLAME_RECOVERY_DIAG_SINK_H
#define FLAME_RECOVERY_DIAG_SINK_H
#include <pthread.h>
#include <semaphore.h>
#include <stdatomic.h>
#include <time.h>
#include <string.h>
#include <errno.h>
/* Single process-lifetime writer; one gate thread is the sole producer.
 * The observer will never wait for the Android property service. Latest
 * stage is coalesced, with no overwrite of an unread slot. Overflow drops
 * diagnostics, never data/control. Static storage remains valid until the
 * original gate process exits; a detached writer never references its stack. */
#define RP_DIAG_Q 64u
struct rp_diag_sink {
 pthread_t worker;
 sem_t wake;
 atomic_uint head,tail,attempted;
 atomic_bool stop;
 bool started;
 char record[RP_DIAG_Q][PROP_VALUE_MAX];
};
static struct rp_diag_sink rp_sink;
static void *rp_diag_writer(void *unused){
 (void)unused;
 for(;;){
  int r;do r=sem_wait(&rp_sink.wake);while(r&&errno==EINTR);
  if(r)return NULL;
  unsigned int head=atomic_load_explicit(&rp_sink.head,memory_order_acquire);
  unsigned int tail=atomic_load_explicit(&rp_sink.tail,memory_order_relaxed);
  if(head!=tail){
   char value[PROP_VALUE_MAX];memcpy(value,rp_sink.record[(head-1u)%RP_DIAG_Q],sizeof value);
   atomic_store_explicit(&rp_sink.tail,head,memory_order_release);
   /* Best effort, single ordered writer. Can block here, never in proof. */
   (void)__system_property_set(RP_DIAG,value);
   atomic_store_explicit(&rp_sink.attempted,head,memory_order_release);
  }
  if(atomic_load_explicit(&rp_sink.stop,memory_order_acquire)&&
     atomic_load_explicit(&rp_sink.head,memory_order_acquire)==
     atomic_load_explicit(&rp_sink.tail,memory_order_relaxed))return NULL;
 }
}
static void rp_diag_sink_start(void){
 int saved=errno;
 if(rp_sink.started)goto out;
 atomic_init(&rp_sink.head,0);atomic_init(&rp_sink.tail,0);atomic_init(&rp_sink.attempted,0);
 atomic_init(&rp_sink.stop,false);
 if(sem_init(&rp_sink.wake,0,0))goto out;
 pthread_attr_t attr;
 if(pthread_attr_init(&attr)){sem_destroy(&rp_sink.wake);goto out;}
#ifndef FLAME_DIAG_HOST_TEST
 if(pthread_attr_setdetachstate(&attr,PTHREAD_CREATE_DETACHED)){
  pthread_attr_destroy(&attr);sem_destroy(&rp_sink.wake);goto out;
 }
#endif
 if(pthread_create(&rp_sink.worker,&attr,rp_diag_writer,NULL)){
  pthread_attr_destroy(&attr);sem_destroy(&rp_sink.wake);goto out;
 }
 pthread_attr_destroy(&attr);rp_sink.started=true;
out:errno=saved;
}
static void rp_diag_submit(const char b[PROP_VALUE_MAX]){
 if(!rp_sink.started)return;
 unsigned int head=atomic_load_explicit(&rp_sink.head,memory_order_relaxed);
 unsigned int tail=atomic_load_explicit(&rp_sink.tail,memory_order_acquire);
 if(head-tail>=RP_DIAG_Q)return; /* no overwrite or producer wait */
 memcpy(rp_sink.record[head%RP_DIAG_Q],b,PROP_VALUE_MAX);
 atomic_store_explicit(&rp_sink.head,head+1u,memory_order_release);
 (void)sem_post(&rp_sink.wake);
}
static int64_t rp_diag_wall_ms(void){
 struct timespec ts;if(clock_gettime(CLOCK_MONOTONIC,&ts))return -1;
 return (int64_t)ts.tv_sec*1000+ts.tv_nsec/1000000;
}
/* Terminal failure only: give a working writer a short chance to finish.
 * No success path waits; original ready publication remains the final
 * authoritative transition. This never waits on the actual property call. */
static void rp_diag_failure_flush(void){
 int saved=errno;
 if(!rp_sink.started)goto out;
 unsigned int target=atomic_load_explicit(&rp_sink.head,memory_order_relaxed);
 int64_t start=rp_diag_wall_ms();if(start<0)goto out;
 while(atomic_load_explicit(&rp_sink.attempted,memory_order_acquire)!=target){
  int64_t now=rp_diag_wall_ms();if(now<0||now-start>=20)break;
  struct timespec one={0,1000000};(void)nanosleep(&one,NULL);
 }
out:errno=saved;
}
#ifdef FLAME_DIAG_HOST_TEST
/* Test harness only: drain/join between synthetic process runs. Android
 * production never joins the writer and never waits on a success path. */
static void rp_diag_test_join(void){
 if(!rp_sink.started)return;
 atomic_store_explicit(&rp_sink.stop,true,memory_order_release);(void)sem_post(&rp_sink.wake);
 (void)pthread_join(rp_sink.worker,NULL);sem_destroy(&rp_sink.wake);rp_sink.started=false;
}
#endif
#endif
