/* SPDX-License-Identifier: BSD-3-Clause
 * Public AP CHRE ABI whitelist, not the internal Qualcomm reverse RPC API. */
#ifndef CHRE_BOUNDARY_H
#define CHRE_BOUNDARY_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#define C_STATIC "'\":;./\\createstaticpd:sensorspd"
#define C_MODULE "chre_slpi"
#define C_INVALID UINT32_MAX
#define C_TIME_SYNC 0x05020000u
#define C_MONITOR 0x02000000u
#define C_START 0x00000000u
#define C_WAIT 0x01000000u
#define C_STOP 0x03000000u
#define C_RX 0x04010200u
enum c_phase { C_OFF, C_SELECTED, C_SYNCED, C_MONITORED, C_RUNNING, C_STOPPED };
static inline bool c_scalar(unsigned p,uint32_t s){
 switch(s){
 case C_TIME_SYNC:return p>=C_SELECTED&&p<C_STOPPED;
 case C_MONITOR:return p==C_SYNCED;
 case C_START:return p==C_MONITORED;
 case C_WAIT:case C_RX:case C_STOP:return p==C_RUNNING;
 default:return false;
 }
}
#endif
