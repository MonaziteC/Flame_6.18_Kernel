/* SPDX-License-Identifier: GPL-2.0-only */
#include "qsee-dmabuf-range.h"
/* Caller serializes access and validates exporter and permissions separately.
 * Synchronous ordinary RAM only. Callback must not retain the pointer. */
int flame_cpu_window(const struct flame_qsee_dmabuf_range *range,
                     int (*visit)(void *, size_t, void *), void *arg);
