/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_ABC_LEASE_H
#define FLAME_ABC_LEASE_H
#include <linux/device.h>
#include <linux/kconfig.h>
struct device_node;
#if IS_ENABLED(CONFIG_FLAME_ABC_COLD_ID)
int flame_abc_unbind_enter(struct device *dev);
bool flame_abc_of_frozen(struct device_node *np);
void flame_abc_unbind_exit(int token);
int flame_abc_lease_enter(void);
int flame_abc_supplier_graph_check(struct device **devices,unsigned int n);
void flame_abc_lease_exit(bool quarantine);
int flame_abc_pon_is(struct device *provider, unsigned int active);
#else
static inline bool flame_abc_of_frozen(struct device_node *np) { return false; }
static inline int flame_abc_unbind_enter(struct device *dev) { return 0; }
static inline void flame_abc_unbind_exit(int token) { }
#endif
#endif
