/* SPDX-License-Identifier: Apache-2.0 */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "suid_once.h"
#ifdef __cplusplus
extern "C" {
#endif
struct flame_cci_wire;
struct flame_cci_wire_state {
    bool ack, seen, present, fault;
    unsigned count;
};
struct flame_cci_wire *flame_cci_wire_new(void);
void flame_cci_wire_free(struct flame_cci_wire*);
bool flame_cci_valid_query_name(const char*,size_t capacity);
bool flame_cci_valid_uid(struct flame_suid);
bool flame_cci_make_suid_request(const char*,uint8_t*,size_t cap,size_t *out);
bool flame_cci_feed_ack(struct flame_cci_wire*,const uint8_t*,size_t);
bool flame_cci_feed_indication(struct flame_cci_wire*,const char*,const uint8_t*,size_t);
struct flame_cci_wire_state flame_cci_status(const struct flame_cci_wire*,struct flame_suid);
#ifdef __cplusplus
}
#endif
