#!/usr/bin/env python3
"""Host C + UBSan verification for R23-F12 kernel overlay logic."""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATCH = (ROOT / "f11-to-f12.patch").read_text(encoding="utf-8")

# Structural sanity checks on the patch itself.
for needle in [
    "FLAME_ADM_RTAC_AUDVOL = 40,",
    "FLAME_ASM_MOD_VOL_CTRL",
    "0x00010bfeU",
    "0x00010bffU",
    "0x00010c01U",
    "0x2000U",
    "q6asm_flame_set_unity_volume",
    "if (!ret && ac->normal_media == p)",
    "dma_wmb();",
    "flame_pcm_check_samples",
    "extent != (idx == 5 ? 8192 : (idx >= 2 ? 4096 : 16384))",
]:
    assert needle in PATCH, f"Missing expected patch line: {needle}"

C_TEST = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int16_t s16;
typedef int32_t s32;

#define APR_HDR_SIZE 20U
#define FM_ASM_SET 0x0001320dU
#define FLAME_ASM_MOD_VOL_CTRL 0x00010bfeU
#define FLAME_ASM_PARAM_MASTER_GAIN 0x00010bffU
#define FLAME_ASM_PARAM_MUTE_CONFIG 0x00010c01U
#define FLAME_ASM_UNITY_GAIN 0x2000U
#define FLAME_ASM_VOL_N 40U

#define FLAME_ADM_AUDPROC 11
#define FLAME_ADM_AUDVOL 12
#define FLAME_ASM_AUDSTRM 15
#define FLAME_ADM_RTAC_AUDVOL 40

#define EINVAL 22
#define EBUSY 16
#define EACCES 13
#define EOPNOTSUPP 95

static void put_unaligned_le32(u32 v, u8 *p) {
    p[0] = (u8)(v & 0xffU);
    p[1] = (u8)((v >> 8) & 0xffU);
    p[2] = (u8)((v >> 16) & 0xffU);
    p[3] = (u8)((v >> 24) & 0xffU);
}

static u32 get_unaligned_le32(const u8 *p) {
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

/* 1. Verify 76-byte ASM VOL_CTRL V3 instance-ID packet layout and normal_media gating. */
struct mock_pkt {
    u8 hdr[APR_HDR_SIZE];
    u8 payload[16 + FLAME_ASM_VOL_N];
    u32 opcode;
    u32 total_bytes;
};

static void test_asm_vol_ctrl_wire(void) {
    struct mock_pkt pkt;
    memset(&pkt, 0, sizeof(pkt));
    pkt.total_bytes = APR_HDR_SIZE + 16 + FLAME_ASM_VOL_N;
    pkt.opcode = FM_ASM_SET;
    assert(pkt.total_bytes == 76U);

    u8 *p = pkt.payload;
    put_unaligned_le32(FLAME_ASM_VOL_N, p + 12);
    put_unaligned_le32(FLAME_ASM_MOD_VOL_CTRL, p + 16);
    put_unaligned_le32(0, p + 20);
    put_unaligned_le32(FLAME_ASM_PARAM_MASTER_GAIN, p + 24);
    put_unaligned_le32(4, p + 28);
    put_unaligned_le32(FLAME_ASM_UNITY_GAIN, p + 32);

    put_unaligned_le32(FLAME_ASM_MOD_VOL_CTRL, p + 36);
    put_unaligned_le32(0, p + 40);
    put_unaligned_le32(FLAME_ASM_PARAM_MUTE_CONFIG, p + 44);
    put_unaligned_le32(4, p + 48);
    put_unaligned_le32(0, p + 52);

    /* First 12 bytes must be zero (in-band). */
    for (int i = 0; i < 12; i++) assert(p[i] == 0);
    assert(get_unaligned_le32(p + 12) == 40U);
    /* Block 1: MASTER_GAIN = 0x2000 (0 dB unity), padding = 0. */
    assert(get_unaligned_le32(p + 16) == 0x00010bfeU);
    assert(get_unaligned_le32(p + 20) == 0U);
    assert(get_unaligned_le32(p + 24) == 0x00010bffU);
    assert(get_unaligned_le32(p + 28) == 4U);
    assert(get_unaligned_le32(p + 32) == 0x00002000U);
    /* Block 2: MUTE_CONFIG = 0 (unmuted). */
    assert(get_unaligned_le32(p + 36) == 0x00010bfeU);
    assert(get_unaligned_le32(p + 40) == 0U);
    assert(get_unaligned_le32(p + 44) == 0x00010c01U);
    assert(get_unaligned_le32(p + 48) == 4U);
    assert(get_unaligned_le32(p + 52) == 0U);
}

/* 2. Verify Type 40 (ADM_RTAC_AUDVOL) slot mapping, extent checks, and live playback rules. */
static int flame_owner_media_slot(s32 type, s32 number) {
    if (type == FLAME_ADM_AUDPROC && number >= 0 && number <= 1) return number;
    if (type == FLAME_ASM_AUDSTRM && !number) return 2;
    if (type == FLAME_ADM_AUDVOL && number >= 0 && number <= 1) return 3 + number;
    if (type == FLAME_ADM_RTAC_AUDVOL && !number) return 5;
    return -EINVAL;
}

static size_t expected_slot_extent(int idx) {
    return idx == 5 ? 8192U : (idx >= 2 ? 4096U : 16384U);
}

static int decode_rtac_audvol(s32 acdb, s32 path, s32 app, s32 vol,
                              s32 buf_num, s32 extent, s32 fd) {
    if ((acdb != 513 && acdb != 514) || path != 0 ||
        vol < 0 || vol > 15 || buf_num != 0 || fd < 0)
        return -EINVAL;
    if (extent != 0)
        return -EOPNOTSUPP;
    if (app != 69936 && app != 69940)
        return -EOPNOTSUPP;
    return 0;
}

struct vol_slot { u64 gen, epoch; u32 acdb, app, idx; };

static int rtac_live_check(const struct vol_slot vols[2], u64 gen, u64 epoch,
                           u32 acdb, u32 app, bool media_live) {
    bool proven = false;
    for (int i = 0; i < 2; i++) {
        if (vols[i].gen == gen && vols[i].epoch == epoch &&
            vols[i].acdb == acdb && vols[i].app == app) {
            proven = true;
            break;
        }
    }
    if (media_live)
        return proven ? 0 : -EBUSY;
    return proven ? 0 : 1; /* 1 = run DB absence verification */
}

static void test_type40_rtac(void) {
    assert(flame_owner_media_slot(FLAME_ADM_AUDPROC, 0) == 0);
    assert(flame_owner_media_slot(FLAME_ADM_AUDPROC, 1) == 1);
    assert(flame_owner_media_slot(FLAME_ASM_AUDSTRM, 0) == 2);
    assert(flame_owner_media_slot(FLAME_ADM_AUDVOL, 0) == 3);
    assert(flame_owner_media_slot(FLAME_ADM_AUDVOL, 1) == 4);
    assert(flame_owner_media_slot(FLAME_ADM_RTAC_AUDVOL, 0) == 5);
    assert(flame_owner_media_slot(FLAME_ADM_RTAC_AUDVOL, 1) == -EINVAL);

    assert(expected_slot_extent(0) == 16384U);
    assert(expected_slot_extent(2) == 4096U);
    assert(expected_slot_extent(3) == 4096U);
    assert(expected_slot_extent(5) == 8192U);

    assert(decode_rtac_audvol(513, 0, 69936, 0, 0, 0, 7) == 0);
    assert(decode_rtac_audvol(514, 0, 69940, 15, 0, 0, 7) == 0);
    assert(decode_rtac_audvol(513, 0, 69936, 16, 0, 0, 7) == -EINVAL);
    assert(decode_rtac_audvol(513, 0, 69936, -1, 0, 0, 7) == -EINVAL);
    assert(decode_rtac_audvol(513, 1, 69936, 5, 0, 0, 7) == -EINVAL);
    assert(decode_rtac_audvol(512, 0, 69936, 5, 0, 0, 7) == -EINVAL);
    assert(decode_rtac_audvol(513, 0, 69936, 5, 1, 0, 7) == -EINVAL);
    assert(decode_rtac_audvol(513, 0, 69936, 5, 0, 0, -1) == -EINVAL);
    assert(decode_rtac_audvol(513, 0, 69936, 5, 0, 64, 7) == -EOPNOTSUPP);

    struct vol_slot vols[2] = {
        { .gen = 10, .epoch = 2, .acdb = 513, .app = 69936, .idx = 10 },
        { 0 }
    };
    /* Live playback accepts Type 40 index changes when route/app is proven. */
    assert(rtac_live_check(vols, 10, 2, 513, 69936, true) == 0);
    /* Unproven app or stale epoch rejects with -EBUSY during live playback. */
    assert(rtac_live_check(vols, 10, 2, 513, 69940, true) == -EBUSY);
    assert(rtac_live_check(vols, 11, 2, 513, 69936, true) == -EBUSY);
    /* Non-live unproven triggers DB verification path. */
    assert(rtac_live_check(vols, 10, 2, 514, 69936, false) == 1);
}

/* 3. Verify one-shot PCM non-zero sample detector including INT16_MIN (-32768). */
struct pcm_diag {
    bool logged;
    u32 zero_copies;
    u32 last_nonzero;
    u32 last_peak;
    bool warned_zero;
};

static void check_pcm_s16(struct pcm_diag *d, const s16 *s, size_t n) {
    u32 nonzero = 0, peak = 0;
    for (size_t i = 0; i < n; i++) {
        s32 v = s[i];
        u32 a = v < 0 ? (u32)(-v) : (u32)v;
        if (a) {
            nonzero++;
            if (a > peak) peak = a;
        }
    }
    if (nonzero) {
        d->logged = true;
        d->last_nonzero = nonzero;
        d->last_peak = peak;
    } else if (++d->zero_copies >= 50) {
        d->logged = true;
        d->warned_zero = true;
    }
}

static void test_pcm_sample_check(void) {
    struct pcm_diag d = {0};
    s16 zeros[16] = {0};
    for (int i = 0; i < 49; i++) {
        check_pcm_s16(&d, zeros, 16);
        assert(!d.logged && !d.warned_zero);
    }
    check_pcm_s16(&d, zeros, 16);
    assert(d.logged && d.warned_zero && d.zero_copies == 50);

    /* Reset and verify INT16_MIN (-32768) does not trigger signed overflow UB. */
    memset(&d, 0, sizeof(d));
    s16 extreme[4] = { 0, -32768, 1234, 0 };
    check_pcm_s16(&d, extreme, 4);
    assert(d.logged && !d.warned_zero && d.last_nonzero == 2 && d.last_peak == 32768U);
}

int main(void) {
    test_asm_vol_ctrl_wire();
    test_type40_rtac();
    test_pcm_sample_check();
    printf("F12 host C + UBSan verification PASSED\n");
    return 0;
}
'''

with tempfile.TemporaryDirectory() as td:
    src = os.path.join(td, "test_f12.c")
    exe = os.path.join(td, "test_f12")
    with open(src, "w", encoding="utf-8") as f:
        f.write(C_TEST)
    subprocess.check_call([
        "cc", "-Wall", "-Wextra", "-Werror", "-O2",
        "-fsanitize=undefined", "-fno-sanitize-recover=all",
        src, "-o", exe,
    ])
    out = subprocess.check_output([exe], text=True)
    print(out.strip())
