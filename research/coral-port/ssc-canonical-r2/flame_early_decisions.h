/* SPDX-License-Identifier: Apache-2.0 */
#ifndef FLAME_EARLY_DECISIONS_H
#define FLAME_EARLY_DECISIONS_H
#include <stdbool.h>
#include <stdint.h>
/* Properties are produced/read only by real actors; these pure predicates
 * express fail-closed phase/attempt/release decisions and are unit-testable. */
struct flame_phase {
 bool paired,seed,released_zero,released_one,boot_done,attempted,boot_ok,safe_skip,early_stopped;
};
static inline bool flame_phase_allowed(struct flame_phase p,bool late){
 if(!p.paired||p.attempted||p.boot_ok)return false;
 return late?(p.boot_done&&p.released_one&&p.safe_skip&&p.early_stopped):
             (p.seed&&p.released_zero&&!p.boot_done);
}
static inline bool flame_can_record_skip(struct flame_phase p,bool late,bool identity,bool offline){
 return !late&&p.paired&&!p.attempted&&!p.boot_ok&&identity&&offline;
}
static inline const char *flame_finish_target(bool registry,bool accel,bool prereqs,bool registered,bool running){
 return registry&&accel&&prereqs&&registered&&running?"vendor.flame-ssc-wait":"vendor.sensors";
}
static inline bool flame_lookup_retry(int result,unsigned attempt,bool stable,bool within){
 return result==0&&attempt<2&&stable&&within;
}
static inline bool flame_fw_meta(bool regular,unsigned uid,unsigned gid,unsigned mode,uint64_t size,uint64_t expected,bool ro){
 return regular&&uid==0&&gid==0&&(mode&07777)==0644&&size==expected&&ro;
}
#endif

