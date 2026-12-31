/* SPDX-License-Identifier: BSD-3-Clause
 * Proposed one-generation AP listener re-attach. Not a hardware recovery API.
 * Shared pure checks; a gate must establish the physical epoch, current
 * endpoint, old-listener stop and actual inventory separately.
 */
#ifndef FLAME_SSC_RECOVERY_CONTRACT_H
#define FLAME_SSC_RECOVERY_CONTRACT_H
#include <stdbool.h>
#include <stdint.h>

enum flame_epoch_state { FLAME_EPOCH_ABSENT=0, FLAME_EPOCH_VALID=1, FLAME_EPOCH_INVALID=2 };
struct flame_epoch { enum flame_epoch_state state; uint32_t value; };

static inline struct flame_epoch flame_parse_epoch(const char *p)
{
 struct flame_epoch ret={FLAME_EPOCH_INVALID,0};
 if (!p || !p[0]) { ret.state=FLAME_EPOCH_ABSENT; return ret; }
 /* Canonical decimal only; disallow signs, whitespace, leading zeros,
  * overflow and wrapping. Zero is a valid first kernel epoch. */
 if (p[0]=='0' && p[1]) return ret;
 uint32_t v=0;
 for (unsigned n=0;*p;p++,n++) {
  if (n>=10 || *p<'0' || *p>'9') return ret;
  unsigned x=(unsigned)(*p-'0');
  if (v>(UINT32_MAX-x)/10u) return ret;
  v=v*10u+x;
 }
 ret.state=FLAME_EPOCH_VALID;ret.value=v;return ret;
}
static inline bool flame_epoch_eq(struct flame_epoch a,struct flame_epoch b)
{
 return a.state==FLAME_EPOCH_VALID && b.state==FLAME_EPOCH_VALID && a.value==b.value;
}

struct flame_recovery_view {
 bool paired_registry_ssc; /* original board/UID/seed/SSC guard */
 bool initial_hal_released; /* exact 1, never changed back at runtime */
 bool init_recovery_armed; /* per-boot init latch, exact 1 */
 bool gate_attach; /* gate-only phase after old listener observed STOPPED */
 bool ack_cleared; /* exact 0, only required at post-claim recheck */
 struct flame_epoch boot_epoch,old_listener_epoch,desired_epoch,attempt_epoch;
};

/* Only the immediate next measured kernel crash count, from a known
 * successful boot attachment. Never a stale/same epoch or a jump/wrap. */
static inline bool flame_recovery_generation(const struct flame_recovery_view *v)
{
 return v->paired_registry_ssc && v->initial_hal_released &&
        v->init_recovery_armed && v->gate_attach &&
        flame_epoch_eq(v->boot_epoch,v->old_listener_epoch) &&
        v->boot_epoch.value!=UINT32_MAX &&
        v->desired_epoch.state==FLAME_EPOCH_VALID &&
        v->desired_epoch.value==v->boot_epoch.value+1u;
}

static inline bool flame_recovery_entry(const struct flame_recovery_view *v)
{
 /* Missing attempt latch only. An invalid, stale, current or advanced
  * latch is not permission for an additional process or retry. */
 return flame_recovery_generation(v) && v->attempt_epoch.state==FLAME_EPOCH_ABSENT;
}

static inline bool flame_recovery_finish(const struct flame_recovery_view *v,uint32_t this_epoch)
{
 return flame_recovery_generation(v) && v->ack_cleared &&
        v->desired_epoch.value==this_epoch &&
        flame_epoch_eq(v->desired_epoch,v->attempt_epoch);
}

/* Gate-side route helper. A valid same-epoch listener is not killed on a
 * HAL-only crash. A new epoch may retire the old AP listener once, only
 * after the gate independently verifies real current SLPI/QRTR/device. */
enum flame_recovery_route { FLAME_RECOVERY_REFUSE=0, FLAME_RECOVERY_REUSE=1,
 FLAME_RECOVERY_RETIRE=2, FLAME_RECOVERY_ATTACH=3 };
static inline enum flame_recovery_route flame_recovery_route(
 struct flame_epoch boot,struct flame_epoch attached,struct flame_epoch current,
 bool current_physical_ready,bool service_running,bool service_stopped,bool ack)
{
 if (!current_physical_ready || !flame_epoch_eq(boot,attached) ||
     current.state!=FLAME_EPOCH_VALID || service_running==service_stopped)
  return FLAME_RECOVERY_REFUSE;
 if (flame_epoch_eq(attached,current))
  return service_running && ack ? FLAME_RECOVERY_REUSE : FLAME_RECOVERY_REFUSE;
 if (attached.value==UINT32_MAX || current.value!=attached.value+1u)
  return FLAME_RECOVERY_REFUSE;
 return service_running ? FLAME_RECOVERY_RETIRE : FLAME_RECOVERY_ATTACH;
}
#endif
