/* SPDX-License-Identifier: Apache-2.0 */
#ifndef FLAME_INVENTORY_PROBE_H
#define FLAME_INVENTORY_PROBE_H
#include <stdint.h>
/* Only serialized, recovery-only invocation. CLOCK_MONOTONIC absolute ms.
 * Return1 only current real DB, SSC, VSC stable AND physical epoch unchanged.
 * Does not prove complete Android sensor descriptor equivalence or callbacks. */
int flame_inventory_ready(uint32_t epoch,int64_t deadline_ms);
#endif
