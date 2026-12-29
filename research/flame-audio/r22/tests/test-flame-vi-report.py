#!/usr/bin/env python3
"""Host UBSan unit test for real flame-vi-report.c (GET_TEMP variable psize + TX timing)."""
from pathlib import Path
import subprocess, sys, tempfile

src_root = Path(sys.argv[1]).resolve()
qdsp6 = src_root / "sound/soc/qcom/qdsp6"

harness = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
typedef uint32_t __le32;
typedef uint16_t __le16;

static inline u32 le32_to_cpu(__le32 v) { return v; }
static inline __le32 cpu_to_le32(u32 v) { return v; }
static inline u16 get_unaligned_le16(const void *p) {
    u16 v;
    memcpy(&v, p, sizeof(v));
    return v;
}
static inline u32 get_unaligned_le32(const void *p) {
    u32 v;
    memcpy(&v, p, sizeof(v));
    return v;
}
static inline void put_unaligned_le16(u16 v, void *p) {
    memcpy(p, &v, sizeof(v));
}
static inline void put_unaligned_le32(u32 v, void *p) {
    memcpy(p, &v, sizeof(v));
}
static const void *memchr_inv(const void *s, int c, size_t n) {
    const u8 *p = s;
    for (size_t i = 0; i < n; i++)
        if (p[i] != (u8)c)
            return p + i;
    return NULL;
}

#define static_assert _Static_assert
#include "flame-vi-report.h"

struct flame_cirrus_rx_case {
    __le32 value;
    __le32 status_l;
    __le32 checksum_l;
    __le32 z_l;
    __le32 status_r;
    __le32 checksum_r;
    __le32 z_r;
    __le32 atemp;
};

#include "flame-vi-report-body.c"

static void make_accepted(struct flame_cirrus_rx_case *c) {
    memset(c, 0, sizeof(*c));
    c->value = cpu_to_le32(0);
    c->status_l = cpu_to_le32(1);
    c->z_l = cpu_to_le32(10001);
    c->checksum_l = cpu_to_le32(10002);
    c->status_r = cpu_to_le32(1);
    c->z_r = cpu_to_le32(10003);
    c->checksum_r = cpu_to_le32(10004);
    c->atemp = cpu_to_le32(23);
}

static void make_get_temp_reply(u8 *buf, u16 psize, const struct flame_cirrus_rx_case *c) {
    memset(buf, 0, FLAME_CIRRUS_VI_V2_RESPONSE_BYTES);
    put_unaligned_le32(0, buf + 0); /* status = 0 */
    put_unaligned_le32(FLAME_CIRRUS_VI_MODULE, buf + 4);
    put_unaligned_le32(FLAME_CIRRUS_VI_GET_TEMP, buf + 8);
    put_unaligned_le16(psize, buf + 12);
    put_unaligned_le16(0, buf + 14);
    u8 *d = buf + 16;
    put_unaligned_le32(10010, d + 1 * 4); /* R right */
    put_unaligned_le32(le32_to_cpu(c->z_r), d + 2 * 4); /* Z right */
    put_unaligned_le32(10020, d + 3 * 4); /* R left */
    put_unaligned_le32(le32_to_cpu(c->z_l), d + 4 * 4); /* Z left */
    put_unaligned_le32(23, d + 10 * 4); /* ambient */
    put_unaligned_le32(2, d + 12 * 4);
    put_unaligned_le32(2, d + 13 * 4);
    put_unaligned_le32(2, d + 14 * 4);
    put_unaligned_le32(2, d + 15 * 4);
}

static void make_tx_timing(u8 *buf, bool v3, u32 psize) {
    size_t hdr = v3 ? 20 : 16;
    memset(buf, 0, hdr + FLAME_AFE_VI_TIMING_DATA_BYTES);
    put_unaligned_le32(0, buf + 0);
    put_unaligned_le32(FLAME_AFE_VI_TIMING_MODULE, buf + 4);
    if (v3) {
        put_unaligned_le16(0, buf + 8);
        put_unaligned_le16(0, buf + 10);
        put_unaligned_le32(FLAME_AFE_VI_TIMING_PARAM, buf + 12);
        put_unaligned_le32(psize, buf + 16);
    } else {
        put_unaligned_le32(FLAME_AFE_VI_TIMING_PARAM, buf + 8);
        put_unaligned_le16((u16)psize, buf + 12);
        put_unaligned_le16(0, buf + 14);
    }
    u8 *d = buf + hdr;
    put_unaligned_le32(1, d + 0); /* version = 1 */
    put_unaligned_le16(1, d + 4); /* TX */
    put_unaligned_le16(0, d + 6); /* AVTimer */
    put_unaligned_le32(0, d + 8); /* resync */
    put_unaligned_le32(0, d + 12); /* drift */
    put_unaligned_le32(0x12345678, d + 16); /* ts lo */
    put_unaligned_le32(0, d + 20); /* ts hi */
}

int main(void) {
    struct flame_cirrus_rx_case acc;
    struct flame_cirrus_vi_report rep;
    struct flame_afe_vi_tx_timing tim;
    u8 buf[FLAME_CIRRUS_VI_V2_RESPONSE_BYTES];
    u8 tbuf[FLAME_AFE_VI_TIMING_V3_RESPONSE_BYTES];
    unsigned cases = 0;

    make_accepted(&acc);

    /* Valid variable psize: 64, 68, 72, 80, 96, 128, 256, 384 */
    const u16 good_sizes[] = {64, 68, 72, 80, 96, 128, 256, 384};
    for (size_t i = 0; i < sizeof(good_sizes)/sizeof(good_sizes[0]); i++) {
        make_get_temp_reply(buf, good_sizes[i], &acc);
        /* Put non-zero data inside [64, psize) when psize > 64 to verify it is allowed */
        if (good_sizes[i] > 64)
            buf[16 + good_sizes[i] - 1] = 0x5a;
        assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == 0);
        assert(rep.measured_l == 10020 && rep.measured_r == 10010);
        assert(rep.reference_l == 10001 && rep.reference_r == 10003);
        assert(rep.ambient == 23);
        cases++;

        /* Non-zero byte past psize MUST fail with -EPROTO */
        if (good_sizes[i] < 384) {
            buf[16 + good_sizes[i]] = 1;
            assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == -EPROTO);
            buf[16 + good_sizes[i]] = 0;
            buf[16 + 383] = 1;
            assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == -EPROTO);
            cases += 2;
        }
    }

    /* Invalid psize: too small, unaligned, too large */
    const u16 bad_sizes[] = {0, 4, 60, 62, 63, 65, 66, 67, 70, 386, 388, 512, 65535};
    for (size_t i = 0; i < sizeof(bad_sizes)/sizeof(bad_sizes[0]); i++) {
        make_get_temp_reply(buf, bad_sizes[i], &acc);
        assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == -EPROTO);
        cases++;
    }

    /* Non-zero reserved field still rejected */
    make_get_temp_reply(buf, 72, &acc);
    put_unaligned_le16(1, buf + 14);
    assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == -EPROTO);
    cases++;

    /* Unsettled flags still return -EAGAIN */
    make_get_temp_reply(buf, 72, &acc);
    put_unaligned_le32(1, buf + 16 + 15 * 4);
    assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == -EAGAIN);
    cases++;

    /* Wrong Z reference still returns -EKEYREJECTED */
    make_get_temp_reply(buf, 72, &acc);
    put_unaligned_le32(99999, buf + 16 + 4 * 4);
    assert(flame_cirrus_vi_decode_v2(buf, sizeof(buf), &acc, &rep) == -EKEYREJECTED);
    cases++;

    /* TX timing still strictly requires exact 24B for both v2 and v3 */
    make_tx_timing(tbuf, false, FLAME_AFE_VI_TIMING_DATA_BYTES);
    assert(flame_afe_vi_tx_timing_decode(tbuf, FLAME_AFE_VI_TIMING_V2_RESPONSE_BYTES, false, &tim) == 0);
    make_tx_timing(tbuf, false, FLAME_AFE_VI_TIMING_DATA_BYTES - 4);
    assert(flame_afe_vi_tx_timing_decode(tbuf, FLAME_AFE_VI_TIMING_V2_RESPONSE_BYTES, false, &tim) == -EPROTO);
    make_tx_timing(tbuf, true, FLAME_AFE_VI_TIMING_DATA_BYTES);
    assert(flame_afe_vi_tx_timing_decode(tbuf, FLAME_AFE_VI_TIMING_V3_RESPONSE_BYTES, true, &tim) == 0);
    make_tx_timing(tbuf, true, FLAME_AFE_VI_TIMING_DATA_BYTES - 4);
    assert(flame_afe_vi_tx_timing_decode(tbuf, FLAME_AFE_VI_TIMING_V3_RESPONSE_BYTES, true, &tim) == -EPROTO);
    cases += 4;

    printf("PASS flame-vi-report UBSan test: %u cases\n", cases);
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="flame-vi-test-") as td:
    tdp = Path(td)
    # Strip kernel headers from flame-vi-report.c and include directly
    body_lines = []
    for line in (qdsp6 / "flame-vi-report.c").read_text().splitlines():
        if line.startswith("#include"):
            continue
        body_lines.append(line)
    (tdp / "flame-vi-report-body.c").write_text("\n".join(body_lines) + "\n")

    # Strip linux/types.h include from flame-vi-report.h
    hdr_lines = []
    for line in (qdsp6 / "flame-vi-report.h").read_text().splitlines():
        if line.startswith("#include"):
            continue
        hdr_lines.append(line)
    (tdp / "flame-vi-report.h").write_text("\n".join(hdr_lines) + "\n")

    test_c = tdp / "test.c"
    test_c.write_text(harness)
    exe = tdp / "test"
    subprocess.run(
        ["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-sign-compare",
         "-fsanitize=undefined", "-fno-sanitize-recover=all", f"-I{tdp}", str(test_c), "-o", str(exe)],
        check=True,
    )
    subprocess.run([str(exe)], check=True)
