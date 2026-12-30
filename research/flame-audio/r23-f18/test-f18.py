#!/usr/bin/env python3
"""Host ASan+UBSan tests for R23-F18 actual patched driver functions:
1) afe_apr_send_tracked_locked: GLINK -EBUSY intent-prepare retry, exhaustion (sent=false),
   SSR mid-retry (-ENODEV, sent=false), short-send/transport error (sent=true), DSP NACK.
2) flame_owner_revalidate: AFE common RX/TX epoch recovery when !guard.live (RX-acked + TX-unsent
   and clean standby), strict refusal when quarantined/faulted, lock order verification.
3) flame_audio_owner_apply_port_locked: stage-0 unsent, GLINK -EBUSY exhaustion, stage-1 matched
   terminal DSP NACK cleanup vs strict quarantine on stage-1 timeout/short-send/stage-2 failure.
4) flame_sp_put FLAME_SP_LOAD: epoch recovery when !guard.live before caching Cirrus firmware.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(sys.argv[1]) / "sound/soc/qcom/qdsp6"


def extract_fn(path: Path, signature: str) -> str:
    s = path.read_text()
    idx = s.index(signature)
    start = s.rindex("\n", 0, idx) + 1
    depth = 0
    in_body = False
    i = idx
    while i < len(s):
        c = s[i]
        if c == "{":
            depth += 1
            in_body = True
        elif c == "}":
            depth -= 1
            if in_body and depth == 0:
                return s[start : i + 1] + "\n"
        i += 1
    raise RuntimeError(f"Unmatched braces for {signature}")


afe_send_fn = extract_fn(root / "q6afe.c", "static int afe_apr_send_tracked_locked(")
revalidate_fn = extract_fn(root / "flame-audio-owner.c", "static int flame_owner_revalidate(")
apply_port_fn = extract_fn(root / "flame-audio-owner.c", "int flame_audio_owner_apply_port_locked(")
sp_put_fn = extract_fn(root / "flame-audio-owner.c", "static int flame_sp_put(")

test1_src = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int64_t s64;

#define CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH 1
#define AFE_PORT_CMD_DEVICE_START 0x000100E5
#define AFE_PORT_CMD_DEVICE_STOP  0x000100E6
#define AFE_PORT_CMD_SET_PARAM_V2 0x000100EF
#define FLAME_AFE_SET_PARAM_V3    0x000100FA
#define AFE_PORT_MAX 64
#define TERTIARY_TDM_TX_0 10
#define TERTIARY_TDM_RX_0 11
#define TERTIARY_TDM_RX_1 12
#define Q6AFE_PORT_QUIESCENT 0
#define Q6AFE_PORT_UNKNOWN 1
#define Q6AFE_PORT_STARTED_ACK 2
#define FLAME_TDM_GROUP_ACKED 1
#define TIMEOUT_MS 1000

struct apr_hdr { u16 pkt_size; u32 opcode; u32 token; u16 src_port; u16 dest_port; };
struct apr_pkt { struct apr_hdr hdr; };
struct q6afe {
    void *dev;
    void *apr;
    int lock;
    int reply_lock;
    int reply_done;
    bool service_live;
    u8 flame_group_state[2];
    u8 port_state[AFE_PORT_MAX];
    u32 pending_token, pending_command, pending_response;
    u16 pending_src_port, pending_dst_port;
    bool reply_strict, reply_pending;
    u32 reply_status, reply_handle;
    int reply_error;
};
struct q6afe_port {
    struct q6afe *afe;
    int token;
    bool flame_group_claimed, flame_tx_private_xfer, flame_rx_private_xfer;
};

static s64 q6afe_sync_sequence = 1;
static int send_plan[32];
static int send_calls, prepare_calls, sleeps;
static int drop_live_after = -1;
static int comp_done = 1;
static u32 comp_status = 0;
static int comp_error = 0;
static struct q6afe *g_afe;

#define lockdep_assert_held(x) (void)(x)
#define spin_lock_irqsave(l, f) do { (void)(l); (f) = 0; } while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(l); (void)(f); } while (0)
#define atomic64_inc_return(p) (++(*(p)))
#define reinit_completion(c) (void)(c)
#define msecs_to_jiffies(ms) (ms)
#define dev_err(...) do {} while (0)

static int flame_apr_prepare(const void *apr, unsigned int bytes) {
    (void)apr;
    assert(bytes == 572);
    prepare_calls++;
    return 0;
}
static void usleep_range(unsigned long a, unsigned long b) {
    (void)a; (void)b;
    sleeps++;
    if (drop_live_after >= 0 && sleeps >= drop_live_after)
        g_afe->service_live = false;
}
static int apr_send_pkt(void *apr, struct apr_pkt *pkt) {
    (void)apr;
    int r = send_plan[send_calls++];
    if (r == 999) return pkt->hdr.pkt_size;
    return r;
}
static unsigned long wait_for_completion_timeout(int *c, unsigned long t) {
    (void)c; (void)t;
    g_afe->reply_status = comp_status;
    g_afe->reply_error = comp_error;
    return comp_done;
}
""" + afe_send_fn + r"""
static void reset_env(struct q6afe *afe, struct q6afe_port *port) {
    memset(afe, 0, sizeof(*afe));
    memset(port, 0, sizeof(*port));
    afe->service_live = true;
    port->afe = afe;
    port->token = TERTIARY_TDM_RX_0;
    g_afe = afe;
    send_calls = prepare_calls = sleeps = 0;
    drop_live_after = -1;
    comp_done = 1; comp_status = 0; comp_error = 0;
    memset(send_plan, 0, sizeof(send_plan));
}

int main(void) {
    struct q6afe afe;
    struct q6afe_port port;
    struct apr_pkt pkt = { .hdr = { .pkt_size = 64, .opcode = FLAME_AFE_SET_PARAM_V3 } };
    bool sent;
    u32 nack;

    /* 1. Transient GLINK -EBUSY x3 then success -> calls flame_apr_prepare(572), ACKed */
    reset_env(&afe, &port);
    send_plan[0] = -EBUSY; send_plan[1] = -EBUSY; send_plan[2] = -EBUSY; send_plan[3] = 999;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == 0);
    assert(send_calls == 4 && prepare_calls == 3 && sleeps == 3 && sent == true && nack == 0);

    /* 2. Exhausted GLINK -EBUSY (17 attempts) -> returns -EBUSY, sent MUST remain false! */
    reset_env(&afe, &port);
    for (int i = 0; i < 20; i++) send_plan[i] = -EBUSY;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == -EBUSY);
    assert(send_calls == 17 && prepare_calls == 16 && sleeps == 16 && sent == false && nack == 0);

    /* 3. SSR drops service_live during GLINK -EBUSY retry -> returns -ENODEV, sent stays false! */
    reset_env(&afe, &port);
    for (int i = 0; i < 20; i++) send_plan[i] = -EBUSY;
    drop_live_after = 2;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == -ENODEV);
    assert(send_calls == 2 && prepare_calls == 2 && sleeps == 2 && sent == false);

    /* 4. Short send -> returns -EPROTO, sent MUST be true (quarantine!) */
    reset_env(&afe, &port);
    send_plan[0] = 32;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == -EPROTO);
    assert(send_calls == 1 && prepare_calls == 0 && sent == true);

    /* 5. Non-EBUSY transport error (-EIO) -> returns -EIO, sent MUST be true (quarantine!) */
    reset_env(&afe, &port);
    send_plan[0] = -EIO;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == -EIO);
    assert(send_calls == 1 && sent == true);

    /* 6. Matched strict DSP NACK -> returns -EINVAL, sent=true, nack=12 */
    reset_env(&afe, &port);
    send_plan[0] = 999; comp_status = 12;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == -EINVAL);
    assert(sent == true && nack == 12);

    /* 7. Timeout -> returns -ETIMEDOUT, sent=true, nack=0 */
    reset_env(&afe, &port);
    send_plan[0] = 999; comp_done = 0;
    sent = false; nack = 0;
    assert(afe_apr_send_tracked_locked(&afe, &pkt, &port, pkt.hdr.opcode, NULL, true, &sent, &nack) == -ETIMEDOUT);
    assert(sent == true && nack == 0);

    puts("PASS F18 Part 1: afe_apr_send_tracked_locked GLINK -EBUSY prepare/retry, exhaustion, SSR, short-send, NACK, timeout");
    return 0;
}
"""

test2_src = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int32_t s32;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t u8;

enum flame_cal_type {
    FLAME_ADM_AUDPROC = 11,
    FLAME_ADM_AUDVOL = 12,
    FLAME_ASM_AUDSTRM = 15,
    FLAME_AFE_COMMON_RX = 16,
    FLAME_AFE_COMMON_TX = 17,
    FLAME_AFE_CUSTOM_TOPOLOGY = 24,
    FLAME_CORE_CUSTOM_TOPOLOGIES = 39,
    FLAME_ADM_RTAC_AUDVOL = 40,
};
enum flame_cirrus_port { FLAME_CIRRUS_RX = 0, FLAME_CIRRUS_TX = 1, FLAME_CIRRUS_PORTS = 2 };
enum { FLAME_SP_PORT = 1, FLAME_SP_ENABLE = 2, FLAME_SP_LOAD = 3, FLAME_SP_USECASE = 4 };
#define FLAME_CORE_ACK_HAL_V3 1

struct snd_soc_card { int dev_val; void *dev; };
struct snd_soc_dai { int quiescent; };
struct flame_audio_provider_view { int core, afe; u64 binding_epoch; };
struct flame_core_global_ack { int kind; };
struct flame_cal_desc { int sample_rate, path, acdb_id; };
struct flame_set_progress { unsigned int stage, acked; u32 nack; bool sent; };
struct flame_audio_cal_registration {
    int type; void *object; int number; size_t extent; u64 session_epoch;
};
struct flame_audio_owner_route {
    void *snapshot;
    bool have_topology, topology_common_acked;
    struct flame_cal_desc common, topology;
};
struct flame_audio_owner_session {
    bool accepting;
    u64 session_epoch, dsp_epoch, guard_generation;
    struct { bool live, calibration_valid, feedback_pcm_active; struct { bool topology_acked; } port[2]; } guard;
    struct { struct { void *buffer; int number; size_t extent; bool attempted, in_use; } slot[2]; } afe;
    struct flame_audio_owner_route route[2];
    struct { void *fw; u64 ticket; } factory[2];
    int custom, global;
};
struct flame_audio_owner {
    int endpoint_lock;
    struct { int lock; } endpoint;
    int *lock;
    struct snd_soc_card *card;
    struct flame_audio_owner_session *session;
    int output_fault;
    bool cirrus_port_selected, cirrus_enable_requested;
    int source;
};
struct snd_kcontrol { int private_value; struct flame_audio_owner *chip; };
struct snd_ctl_elem_value { struct { struct { unsigned int item[1]; } enumerated; } value; };

static int dpcm_depth, owner_depth, epoch_calls, epoch_ret, abort_calls, reval_calls, close_calls;
static int mock_apply_ret;
static struct flame_set_progress mock_progress;
static struct snd_soc_dai mock_dais[2];
static int mock_fw_ret;
static char flame_first_set[192] = "none";
static int flame_set_lock;

#define READ_ONCE(x) (x)
#define lockdep_assert_held(x) (void)(x)
#define mutex_lock(m) do { assert(owner_depth == 0); owner_depth++; } while (0)
#define mutex_unlock(m) do { assert(owner_depth == 1); owner_depth--; } while (0)
#define snd_soc_dpcm_mutex_lock(c) do { assert(dpcm_depth == 0 && owner_depth == 0); dpcm_depth++; } while (0)
#define snd_soc_dpcm_mutex_unlock(c) do { assert(dpcm_depth == 1 && owner_depth == 0); dpcm_depth--; } while (0)
#define spin_lock(l) (void)(l)
#define spin_unlock(l) (void)(l)
#define scnprintf snprintf
#define dev_info(...) do {} while (0)
#define dev_err_ratelimited(...) do {} while (0)
#define current_cred() NULL
#define flame_audio_cal_normal_cred(c) 0
#define snd_kcontrol_chip(k) ((k)->chip)

static int flame_owner_index(int t) { return t == FLAME_AFE_COMMON_RX ? 0 : (t == FLAME_AFE_COMMON_TX ? 1 : -EINVAL); }
static int flame_owner_view_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s, struct flame_audio_provider_view *v) {
    (void)o; (void)s; v->core = 1; v->afe = 1; v->binding_epoch = 1; return 0;
}
static bool flame_owner_same_hal_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s) { (void)o; (void)s; return true; }
static int flame_owner_media_reg(struct flame_audio_owner_session *s, const struct flame_audio_cal_registration *r, bool a) { (void)s;(void)r;(void)a; return 0; }
static int flame_afe_custom_revalidate(void *a, void *b, u64 c, const void *d) { (void)a;(void)b;(void)c;(void)d; return 0; }
static int flame_fixed_global_revalidate(void *a, void *b, u64 c, const void *d) { (void)a;(void)b;(void)c;(void)d; return 0; }
static int flame_afe_lease_revalidate_registered(void *a, void *b, u64 c, const void *d) { (void)a;(void)b;(void)c;(void)d; reval_calls++; return 0; }
static int flame_owner_abort_cached_locked(struct flame_audio_owner_session *s, int i) {
    abort_calls++;
    if (!s->route[i].snapshot) return 0;
    if (s->afe.slot[i].attempted) return -EBUSY;
    s->route[i].snapshot = NULL;
    return 0;
}
static int flame_owner_playback_epoch_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s, struct snd_soc_card *card) {
    assert(dpcm_depth == 1 && owner_depth == 1 && card == o->card);
    epoch_calls++;
    if (epoch_ret) return epoch_ret;
    s->guard.live = true;
    s->guard_generation++;
    for (int i = 0; i < 2; i++) {
        s->afe.slot[i].attempted = false;
        s->afe.slot[i].in_use = false;
        s->route[i].snapshot = NULL;
        s->route[i].topology_common_acked = false;
        s->factory[i].fw = NULL;
    }
    return 0;
}
static struct snd_soc_dai *flame_owner_dai_locked(struct flame_audio_owner *o, int i) { (void)o; return &mock_dais[i]; }
static bool flame_cal_topology_rate_valid(int r) { return r == 48000; }
static bool q6afe_tdm_dai_matches_apr(struct snd_soc_dai *d, int a) { (void)d;(void)a; return true; }
static bool q6afe_tdm_dai_is_quiescent(struct snd_soc_dai *d) { return d->quiescent; }
static int flame_fixed_global_ticket(void *a, void *b, u64 c, int d, int e, struct flame_core_global_ack *t) { (void)a;(void)b;(void)c;(void)d;(void)e; t->kind = FLAME_CORE_ACK_HAL_V3; return 0; }
static int flame_afe_inline_view(void *a, void *b, u64 c, int d, int e, const u8 **f, size_t *g, bool *h) { (void)a;(void)b;(void)c;(void)d;(void)e; *f=NULL; *g=40; *h=true; return 0; }
static int flame_afe_lease_check_set(void *a, void *b, u64 c, u64 d, void *e, void *f, size_t g, bool h) { (void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;(void)h; return 0; }
static int q6core_flame_global_ack_check(int a, int b, void *c) { (void)a;(void)b;(void)c; return 0; }
static int flame_afe_topology_require_ack(void *a, void *b, u64 c, u64 d, int e) { (void)a;(void)b;(void)c;(void)d;(void)e; return 0; }
static int flame_afe_lease_mark_attempted(void *a, void *b, u64 c, u64 d, int type) {
    struct flame_audio_owner *o = b;
    (void)a;(void)c;(void)d;
    int i = flame_owner_index(type);
    o->session->afe.slot[i].attempted = true;
    return 0;
}
static int q6afe_flame_dai_apply_topology_common_with_hw_delay(void *a, int b, void *c, void *d, void *e, void *f, u64 g, void *h, size_t j, struct flame_set_progress *p) {
    (void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;(void)h;(void)j;
    *p = mock_progress;
    return mock_apply_ret;
}
static int flame_cirrus_guard_topology_ack(void *g, u64 gen, int side) { (void)g;(void)gen;(void)side; return 0; }
static void flame_cirrus_guard_error(void *g, u64 gen, int ret) { (void)gen;(void)ret; ((struct flame_audio_owner_session *)0); (void)g; }
static int flame_owner_close_output_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s) { (void)o;(void)s; close_calls++; return 0; }
static int flame_cirrus_config_cache(void *dev, void *g, u64 gen, unsigned int side, void *f) {
    (void)dev; (void)g; (void)side;
    if (mock_fw_ret) return mock_fw_ret;
    struct { void *fw; u64 ticket; } *p = f;
    p->fw = (void *)0x1234;
    p->ticket = gen;
    return 0;
}
static int flame_owner_restore_case_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s) { (void)o;(void)s; return 0; }
""" + revalidate_fn + apply_port_fn + sp_put_fn + r"""
static void setup_owner(struct snd_soc_card *card, int *olock, struct flame_audio_owner *o, struct flame_audio_owner_session *s) {
    memset(card, 0, sizeof(*card));
    memset(o, 0, sizeof(*o));
    memset(s, 0, sizeof(*s));
    o->lock = olock;
    o->card = card;
    o->session = s;
    s->accepting = true;
    s->session_epoch = 1;
    s->dsp_epoch = 1;
    s->guard_generation = 2;
    s->guard.live = true;
    s->guard.calibration_valid = true;
    for (int i = 0; i < 2; i++) {
        s->afe.slot[i].buffer = (void *)(uintptr_t)(0x1000 + i);
        s->afe.slot[i].number = 0;
        s->afe.slot[i].extent = 40;
        s->route[i].snapshot = (void *)(uintptr_t)(0x2000 + i);
        s->route[i].have_topology = true;
        s->route[i].common.sample_rate = 48000;
        s->route[i].topology.sample_rate = 48000;
        s->route[i].common.path = i;
        s->route[i].topology.path = i;
        s->route[i].common.acdb_id = i ? 512 : 513;
        s->route[i].topology.acdb_id = i ? 512 : 513;
        mock_dais[i].quiescent = 1;
    }
    dpcm_depth = owner_depth = epoch_calls = epoch_ret = abort_calls = reval_calls = close_calls = 0;
}

int main(void) {
    struct snd_soc_card card;
    int olock = 0;
    struct flame_audio_owner o;
    struct flame_audio_owner_session s;

    /* A. flame_owner_revalidate on Type 16 when !guard.live & RX-acked + TX-unsent -> recovers cleanly! */
    setup_owner(&card, &olock, &o, &s);
    s.guard.live = false;
    s.afe.slot[0].attempted = true;
    s.route[0].topology_common_acked = true;
    struct flame_audio_cal_registration reg = {
        .type = FLAME_AFE_COMMON_RX, .object = s.afe.slot[0].buffer,
        .number = 0, .extent = 40, .session_epoch = 1
    };
    assert(flame_owner_revalidate(&o, &s, &reg) == 0);
    assert(epoch_calls == 1 && abort_calls == 1 && reval_calls == 1);
    assert(s.guard.live == true && s.guard_generation == 3 && !s.afe.slot[0].attempted);
    assert(dpcm_depth == 0 && owner_depth == 0);

    /* B. flame_owner_revalidate when epoch recovery rejects (-EBUSY quarantined) -> fails closed! */
    setup_owner(&card, &olock, &o, &s);
    s.guard.live = false;
    s.afe.slot[0].attempted = true;
    epoch_ret = -EBUSY;
    assert(flame_owner_revalidate(&o, &s, &reg) == -EBUSY);
    assert(epoch_calls == 1 && abort_calls == 0 && reval_calls == 0 && s.afe.slot[0].attempted == true);
    assert(dpcm_depth == 0 && owner_depth == 0);

    /* C. flame_audio_owner_apply_port_locked: unsent GLINK -EBUSY exhaustion -> clears attempted! */
    setup_owner(&card, &olock, &o, &s);
    mock_apply_ret = -EBUSY;
    mock_progress = (struct flame_set_progress){ .stage = 1, .sent = false, .acked = 0, .nack = 0 };
    assert(flame_audio_owner_apply_port_locked(&o, FLAME_AFE_COMMON_RX) == -EBUSY);
    assert(s.afe.slot[0].attempted == false);

    /* D. flame_audio_owner_apply_port_locked: stage-1 explicit matched DSP NACK + quiescent -> clears attempted! */
    setup_owner(&card, &olock, &o, &s);
    mock_apply_ret = -EINVAL;
    mock_progress = (struct flame_set_progress){ .stage = 1, .sent = true, .acked = 0, .nack = 12 };
    assert(flame_audio_owner_apply_port_locked(&o, FLAME_AFE_COMMON_RX) == -EINVAL);
    assert(s.afe.slot[0].attempted == false);

    /* E. stage-1 NACK on NON-quiescent port -> stays QUARANTINED! */
    setup_owner(&card, &olock, &o, &s);
    mock_dais[0].quiescent = 0; /* wait: precheck rejects non-quiescent; test stage-1 timeout instead */
    mock_dais[0].quiescent = 1;
    mock_apply_ret = -ETIMEDOUT;
    mock_progress = (struct flame_set_progress){ .stage = 1, .sent = true, .acked = 0, .nack = 0 };
    assert(flame_audio_owner_apply_port_locked(&o, FLAME_AFE_COMMON_RX) == -ETIMEDOUT);
    assert(s.afe.slot[0].attempted == true);

    /* F. stage-2 failure after stage-1 ACK -> stays STRICTLY QUARANTINED even with DSP NACK! */
    setup_owner(&card, &olock, &o, &s);
    mock_apply_ret = -EINVAL;
    mock_progress = (struct flame_set_progress){ .stage = 2, .sent = true, .acked = 1, .nack = 12 };
    assert(flame_audio_owner_apply_port_locked(&o, FLAME_AFE_COMMON_RX) == -EINVAL);
    assert(s.afe.slot[0].attempted == true);

    /* G. flame_sp_put FLAME_SP_LOAD when !guard.live -> recovers epoch and caches firmware! */
    setup_owner(&card, &olock, &o, &s);
    s.guard.live = false;
    mock_fw_ret = 0;
    struct snd_kcontrol k = { .private_value = FLAME_SP_LOAD, .chip = &o };
    struct snd_ctl_elem_value u = { .value.enumerated.item = { 1 } };
    assert(flame_sp_put(&k, &u) == 1);
    assert(epoch_calls == 1 && s.guard.live == true && s.factory[0].fw != NULL && s.factory[0].ticket == 3);
    assert(dpcm_depth == 0 && owner_depth == 0);

    /* H. flame_sp_put FLAME_SP_LOAD when quarantined -> fails closed, does not cache fw! */
    setup_owner(&card, &olock, &o, &s);
    s.guard.live = false;
    epoch_ret = -EBUSY;
    assert(flame_sp_put(&k, &u) == -EBUSY);
    assert(epoch_calls == 1 && s.factory[0].fw == NULL);
    assert(dpcm_depth == 0 && owner_depth == 0);

    puts("PASS F18 Part 2: revalidate epoch recovery, stage-1 NACK/unsent cleanup vs strict stage-2/timeout quarantine, FLAME_SP_LOAD recovery");
    return 0;
}
"""

with tempfile.TemporaryDirectory() as d:
    for idx, code in enumerate((test1_src, test2_src), 1):
        exe = Path(d) / f"test_f18_{idx}"
        subprocess.run(
            ["gcc", "-O1", "-g", "-Wall", "-Wextra", "-fsanitize=address,undefined", "-x", "c", "-", "-o", str(exe)],
            input=code,
            text=True,
            check=True,
        )
        subprocess.run([str(exe)], check=True)
