/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef FLAME_RECOVERY_DIAGNOSTIC_H
#define FLAME_RECOVERY_DIAGNOSTIC_H
#include "flame_ssc_recovery_contract.h"
#include <stdint.h>
#include <stdio.h>
#include <limits.h>
/* Numeric wire stages, no user data or unbounded error strings. This is a
 * diagnostic only: neither successful publication nor its values authorize
 * any init transition. Never use this property as a recovery gate. */
enum rp_diag_stage {
 RP_D_ENTRY=1, RP_D_BASELINE, RP_D_PHYSICAL, RP_D_REUSE, RP_D_RETIRE,
 RP_D_BEFORE_ATTACH, RP_D_ATTACH, RP_D_INVENTORY, RP_D_FINAL, RP_D_READY,
 /* Reserved for inventory callback stage IDs. */
 RP_D_INV_BASE=32
};
enum rp_diag_outcome {RP_D_ENTER=0,RP_D_OK=1,RP_D_FAIL=2,RP_D_REFUSED=3};
enum rp_diag_bits {
 RP_D_PAIRED=1u<<0, RP_D_SEED=1u<<1, RP_D_SSC=1u<<2,
 RP_D_RELEASE=1u<<3, RP_D_STARTED=1u<<4, RP_D_ARMED=1u<<5,
 RP_D_HAL_STOPPED=1u<<6, RP_D_BOOT_COMPLETE=1u<<7, RP_D_IDLE=1u<<8,
 RP_D_LISTENER_RUNNING=1u<<9, RP_D_LISTENER_ACK=1u<<10,
 RP_D_RPC_OK=1u<<11, RP_D_LISTENER_STOPPED=1u<<12
};
struct rp_diag {
 enum rp_diag_stage stage;
 enum rp_diag_outcome outcome;
 struct flame_epoch boot, listener, physical;
 uint32_t bits;
 int64_t start_ms;
};
static inline int rp_diag_epoch(char b[12],struct flame_epoch e) {
 if(e.state==FLAME_EPOCH_VALID)return snprintf(b,12,"%u",e.value);
 return snprintf(b,12,"%c",e.state==FLAME_EPOCH_ABSENT?'a':'i');
}
/* `raw_error` is sampled at the failure branch; zero/negative means unknown;
 * it is not a stable ABI error code unless the reported substage defines it.
 * Clock failure => unavailable time encoded as -1. Every field is bounded. */
static inline int rp_diag_format(char*out,size_t cap,const struct rp_diag*d,
                                enum rp_diag_outcome o,int raw_error,int64_t now) {
 char b[12],l[12],k[12];
 if(rp_diag_epoch(b,d->boot)<1||rp_diag_epoch(l,d->listener)<1||rp_diag_epoch(k,d->physical)<1)return -1;
 long elapsed=-1;
 if(d->start_ms>=0&&now>=d->start_ms){
  int64_t dt=now-d->start_ms;elapsed=dt<=999999?(long)dt:999999;
 }
 if(raw_error<0||raw_error>4095)raw_error=0;
 int n=snprintf(out,cap,"v1/%u/%u/%d/%ld/%s/%s/%s/%04x",
  (unsigned)d->stage,(unsigned)o,raw_error,elapsed,b,l,k,d->bits&0x1fffu);
 return n>0&&(size_t)n<cap?n:-1;
}
#endif
