/* SPDX-License-Identifier: Apache-2.0
 * Worker-only actual SUID membership query. Not a Sensor HAL or a sample stream.
 */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <linux/qrtr.h>
#include <sys/socket.h>

struct flame_suid { uint64_t lo,hi; };
/*
 * The source adapter obtains these from actual current transport/physical
 * checks, never from a cached "ready" property alone.  transport_generation
 * increments on true endpoint loss/replacement or QMI connection retirement;
 * connection generation is not interchangeable with physical crash count.
 */
struct flame_ssc_snapshot {
    struct sockaddr_qrtr peer;
    uint32_t physical_epoch,listener_epoch;
    uint64_t transport_generation;
    bool physical_running,unique_ssc_advert,listener_registered,native_sdsp;
};
typedef int (*flame_read_ssc_snapshot)(void *ctx,
                                      struct flame_ssc_snapshot *out,
                                      int64_t monotonic_deadline_ms);

enum flame_suid_result {
    FLAME_SUID_MATCH=0,
    FLAME_SUID_INVALID,
    FLAME_SUID_TIMEOUT,
    FLAME_SUID_TRANSPORT,
    FLAME_SUID_CHANGED,
    FLAME_SUID_PROTOCOL,
    FLAME_SUID_NOT_PRESENT,
};
/*
 * A worker may call only when old client has been retired and real proof is
 * available. expected_uid must come from the same already-enumerated sensor
 * (not its Android handle or synthetic catalog). One new socket, one accepted
 * subscription; after EAGAIN, resend only after true QRTR RESUME_TX.
 *
 * Snapshot callback + sendto must themselves satisfy their deadlines. In R10,
 * GLINK can block despite MSG_DONTWAIT; even a DATA-bounded kernel leaves
 * QRTR close() DEL_CLIENT broadcast potentially blocking. Never call/join
 * in a foreground HAL guard; no overlapping recovery before actual closure.
 * Requires reviewed bounded kernel transport before runtime integration.
 *
 * MATCH proves only actual membership on the checked epoch, not that a
 * particular physical sensor is active, calibrated or producing samples.
 * It is a short-lived proof bound to the caller's current recovery attempt.
 */
enum flame_suid_result flame_lookup_member(const struct flame_ssc_snapshot *expected,
                                          const char *datatype,
                                          struct flame_suid expected_uid,
                                          int64_t deadline_ms,
                                          flame_read_ssc_snapshot read_snapshot,
                                          void *ctx);
