/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef FLAME_INCIDENT_DECISION_H
#define FLAME_INCIDENT_DECISION_H
#include "flame_ssc_recovery_contract.h"
/* Offline research proposal only. Never called by init/gate. It classifies
 * evidence, never authorizes a service control, reset, or fake recovery. */
enum rp_incident_direction {
 RP_INCIDENT_INSUFFICIENT=0, RP_INCIDENT_TRANSPORT,
 RP_INCIDENT_PROACTIVE_NEXT_EPOCH_RESEARCH, RP_INCIDENT_ONE_SHOT_GATE_REVIEW,
 RP_INCIDENT_MEMBERSHIP_REVIEW, RP_INCIDENT_REPROOF_NEEDED
};
struct rp_incident {
 struct flame_epoch boot, listener, kernel;
 bool cold_registration_confirmed, current_physical_endpoint, hal_running,
      old_listener_running, old_listener_stopped, registered_ack,
      recovery_latch, real_inventory_ready, actual_membership_changed,
      transport_deadline_expired;
};
static inline enum rp_incident_direction rp_incident_direction(struct rp_incident a){
 if(!a.cold_registration_confirmed||a.boot.state!=FLAME_EPOCH_VALID||
    a.listener.state!=FLAME_EPOCH_VALID||a.kernel.state!=FLAME_EPOCH_VALID||
    a.boot.value==UINT32_MAX||a.old_listener_running==a.old_listener_stopped)
  return RP_INCIDENT_INSUFFICIENT;
 if(a.kernel.value<a.boot.value||a.kernel.value>a.boot.value+1u)return RP_INCIDENT_REPROOF_NEEDED;
 /* A completed real transport recovery may have a newly tagged current
  * listener. Membership failure concerns that actual returned HAL list,
  * not a second attach. It must have independently observed final proof. */
 if(a.actual_membership_changed&&a.real_inventory_ready&&a.current_physical_endpoint&&
    flame_epoch_eq(a.listener,a.kernel)&&a.old_listener_running&&a.registered_ack)
  return RP_INCIDENT_MEMBERSHIP_REVIEW;
 if(flame_epoch_eq(a.boot,a.kernel)){
  /* Same physical count cannot establish a safe new native registration.
   * Genuine expiry warrants actual transport/request audit, not retirement. */
  if(!flame_epoch_eq(a.boot,a.listener))return RP_INCIDENT_REPROOF_NEEDED;
  return a.transport_deadline_expired?RP_INCIDENT_TRANSPORT:RP_INCIDENT_INSUFFICIENT;
 }
 if(!flame_epoch_eq(a.boot,a.listener)||!a.current_physical_endpoint||a.recovery_latch)
  return RP_INCIDENT_REPROOF_NEEDED;
 /* Only immediate measured next epoch. A live HAL may be able to survive
  * via its native recovery if stale AP listener is retired/reattached in
  * time; this needs an independent actual ABI/ownership experiment. */
 if(a.hal_running)return RP_INCIDENT_PROACTIVE_NEXT_EPOCH_RESEARCH;
 return RP_INCIDENT_ONE_SHOT_GATE_REVIEW;
}
#endif
