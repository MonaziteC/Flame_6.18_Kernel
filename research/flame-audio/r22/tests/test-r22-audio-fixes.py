#!/usr/bin/env python3
"""Host verification of all R22 audio fixes directly against patched kernel C source."""
from pathlib import Path
import re, subprocess, sys, tempfile

SRC = Path(sys.argv[1]).resolve()
QDSP6 = SRC / 'sound/soc/qcom/qdsp6'

def extract_func(text: str, name: str) -> str:
    matches = list(re.finditer(r'(?m)^(?:static\s+)?(?:bool|int)\s+' + name + r'\(', text))
    for m in matches:
        start = m.start()
        brace = text.find('{', start)
        semi = text.find(';', start)
        if semi >= 0 and semi < brace:
            continue
        depth = 0
        for i in range(brace, len(text)):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    return text[start:i+1]
    raise ValueError(f'Function not found: {name}')

def extract_struct(path: Path, name: str) -> str:
    t = path.read_text()
    start = re.search(r'(?m)^struct ' + name + r'\s*\{', t).start()
    return t[start:t.index('};', start) + 2]

with tempfile.TemporaryDirectory(prefix='flame-r22-test-') as td:
    tdp = Path(td)

    # ---- Test 1: UAPI type=21 (248-byte AFE_HW_DELAY_CAL_TYPE) ----
    uapi_c = (QDSP6 / 'flame-audio-cal-uapi.c').read_text()
    uapi_h = (QDSP6 / 'flame-audio-cal-uapi.h').read_text()
    cal_meta_h = (QDSP6 / 'flame-cal-metadata.h').read_text()
    media_meta_h = (QDSP6 / 'flame-media-cal-metadata.h').read_text()
    # Provide minimal user-space linux/types.h shim
    (tdp / 'linux').mkdir()
    (tdp / 'linux/types.h').write_text(
        '#include <stdint.h>\n#include <stdbool.h>\n#include <stddef.h>\n'
        'typedef int32_t s32;\ntypedef uint32_t u32;\ntypedef uint64_t u64;\ntypedef uint8_t u8;\n'
    )
    (tdp / 'linux/errno.h').write_text('#include <asm-generic/errno.h>\n')
    (tdp / 'linux/ioctl.h').write_text('#include <asm-generic/ioctl.h>\n')
    (tdp / 'linux/string.h').write_text('#include <string.h>\n')
    (tdp / 'linux/minmax.h').write_text('')
    (tdp / 'linux/build_bug.h').write_text('#define BUILD_BUG_ON(x) _Static_assert(!(x), #x)\n')
    (tdp / 'linux/export.h').write_text('')
    (tdp / 'linux/kernel.h').write_text('#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))\n')
    (tdp / 'uapi_test.c').write_text(
        '#include <assert.h>\n#include <stdio.h>\n#include <string.h>\n'
        '#include <linux/errno.h>\n#include <linux/types.h>\n'
        '#define EXPORT_SYMBOL_GPL(x)\n'
        '#include "flame-cal-metadata.c"\n'
        '#include "flame-audio-cal-uapi.c"\n'
        'int main(void) {\n'
        '  u8 buf[256] = {0};\n'
        '  struct flame_audio_cal_base *h = (void *)buf;\n'
        '  struct flame_audio_cal_request req;\n'
        '  int checks = 0;\n'
        '  /* Valid 248-byte type=21 AFE_HW_DELAY_CAL_TYPE (acdb=513, path=0, prop=1, num=1) */\n'
        '  s32 *info = (s32 *)(buf + sizeof(*h));\n'
        '  h->data_size = 248; h->version = 0; h->type = 21; h->type_size = 232;\n'
        '  h->body_version = 0; h->buffer_number = 0; h->extent = 12; h->fd = 0;\n'
        '  info[0] = 513; info[1] = 0; info[2] = 1; info[3] = 1;\n'
        '  assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == 0);\n'
        '  assert(req.type == FLAME_AFE_HW_DELAY_CAL_TYPE && req.op == FLAME_CAL_SET && req.fd == -1 && req.extent == 12); checks++;\n'
        '  /* Valid 514 RX and 512 TX with fd=-1 */\n'
        '  h->fd = -1; info[0] = 514; info[1] = 0;\n'
        '  assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == 0 && req.fd == -1); checks++;\n'
        '  info[0] = 512; info[1] = 1;\n'
        '  assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == 0 && req.fd == -1); checks++;\n'
        '  info[0] = 513; info[1] = 0;\n'
        '  /* Invalid acdb_id rejected */\n'
        '  info[0] = 999; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); info[0] = 513; checks++;\n'
        '  /* Invalid property_type rejected */\n'
        '  info[2] = 2; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); info[2] = 1; checks++;\n'
        '  /* Too many entries rejected */\n'
        '  info[3] = 26; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); info[3] = 1; checks++;\n'
        '  /* Wrong op (ALLOC) rejected */\n'
        '  assert(flame_audio_cal_decode_request(FLAME_CAL_ALLOC, buf, 248, &req) == -EOPNOTSUPP); checks++;\n'
        '  /* Oversized extent rejected */\n'
        '  h->extent = 205; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); h->extent = 12; checks++;\n'
        '  /* Non-zero/non-minus-one fd rejected */\n'
        '  h->fd = 5; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); h->fd = -1; checks++;\n'
        '  /* Wrong type_size rejected */\n'
        '  h->type_size = 228; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); h->type_size = 232; checks++;\n'
        '  /* Wrong length (244) rejected */\n'
        '  h->data_size = 244; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 244, &req) == -EINVAL); h->data_size = 248; checks++;\n'
        '  /* Wrong type at 248 bytes rejected */\n'
        '  h->type = 16; assert(flame_audio_cal_decode_request(FLAME_CAL_SET, buf, 248, &req) == -EINVAL); checks++;\n'
        '  printf("PASS Test 1 (UAPI type=21 248B): %d cases\\n", checks);\n'
        '  return 0;\n'
        '}\n'
    )
    subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-function', '-Wno-unused-parameter', '-Wno-sign-compare',
                    f'-I{tdp}', f'-I{QDSP6}',
                    str(tdp / 'uapi_test.c'), '-o', str(tdp / 'uapi_test')], check=True)
    subprocess.run([str(tdp / 'uapi_test')], check=True)

    # ---- Test 2: Owner pre-FE standby + pre-unmute quiescent recovery ----
    owner_s = (QDSP6 / 'flame-audio-owner.c').read_text()
    funcs = [
        'flame_owner_media_ticket_equal', 'flame_owner_current_media_ticket_locked',
        'flame_owner_media_runtime_matches', 'flame_audio_owner_media_claim_locked',
        'flame_owner_media_end_locked', 'flame_audio_owner_media_abort_unsent_locked',
        'flame_audio_owner_media_retire_locked', 'flame_owner_standby_quiescent_locked',
        'flame_audio_owner_clean_standby_locked', 'flame_owner_playback_epoch_locked',
        'flame_owner_pre_unmute_recover_locked',
    ]
    pre = f'''#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <errno.h>
#include "{QDSP6 / 'flame-cirrus-guard.h'}"
#define U64_MAX UINT64_MAX
#define FLAME_GLOBAL_V3_FIXED_BYTES 4060
#define FL_V3_COVERAGE 0x0f
#define MSM_FRONTEND_DAI_MULTIMEDIA5 4
#define MSM_FRONTEND_DAI_MULTIMEDIA1 0
#define FLAME_TOPOLOGY_INSTANCE_V3 1
enum flame_core_global_ack_kind {{ FLAME_CORE_ACK_LEGACY=0, FLAME_CORE_ACK_HAL_V3=1 }};
enum flame_avcs_v3_authority {{ FL_V3_AUTH_FACTORY=1, FL_V3_AUTH_HAL_TYPE39=2 }};
''' + extract_struct(QDSP6 / 'flame-avcs-v3-transaction.h', 'flame_avcs_v3_identity') + '\n' \
    + extract_struct(QDSP6 / 'flame-avcs-v3-transaction.h', 'flame_avcs_v3_ack') + '\n' \
    + extract_struct(QDSP6 / 'flame-global-topology.h', 'flame_core_global_ack') + '''
struct snd_soc_card { int *dev; };
struct snd_soc_dai { int id; };
#define SNDRV_PCM_STREAM_PLAYBACK 0
struct snd_soc_dai_link { int id; };
struct snd_soc_pcm_runtime { struct snd_soc_card *card; void *pcm; struct snd_soc_dai_link *dai_link; };
struct snd_pcm_substream { int stream; void *pcm; struct snd_soc_pcm_runtime *rtd; };
static struct snd_soc_pcm_runtime *snd_soc_substream_to_rtd(struct snd_pcm_substream *s){return s->rtd;}
struct q6afe_instance_id_state { int dummy; };
struct q6afe_instance_id_lease { struct q6afe_instance_id_state *state; bool requested, attempted; };
struct flame_afe_lease_slot { bool in_use, attempted; };
struct flame_afe_lease_session { struct flame_afe_lease_slot slot[2]; struct q6afe_instance_id_lease *format; };
struct flame_fixed_global_lease { int active; };
struct flame_audio_owner_route { void *snapshot; bool topology_common_acked, have_topology; };
struct flame_cirrus_cached_config { void *fw; u64 ticket; };
struct flame_audio_owner_session {
 struct flame_fixed_global_lease global;
 struct flame_afe_lease_session afe;
 struct q6afe_instance_id_lease format;
 struct flame_cirrus_guard guard;
 struct flame_audio_owner_route route[2];
 struct flame_cirrus_cached_config factory[2];
 struct snd_pcm_substream *media_runtime;
 int media_fedai;
 u32 pcm_acked_acdb;
 u64 media_guard_generation, guard_generation, dsp_epoch, session_epoch;
 struct flame_core_global_ack media_ticket;
 bool media_retired, clean_standby, accepting, cirrus_attempted, case_valid;
 unsigned int media_ready[2];
};
struct qcom_flame_vi_machine {
 bool graph_ready, epoch_bound, tx_open, normal_rx_open, muted_rx_start_attempted;
 int close_error; u64 muted_rx_cookie, service_epoch, dsp_epoch, guard_generation;
 void *owner, *lock; struct snd_soc_card *card;
 struct flame_cirrus_guard *guard; struct flame_afe_lease_session *afe_lease;
 struct flame_fixed_global_lease *global_lease;
 struct q6core *core; const struct apr_device *afe;
 struct snd_pcm_substream *normal_rx_substream;
 struct flame_core_global_ack global_ticket;
 int (*confirm_muted_locked)(void *owner, u64 generation);
};
struct flame_audio_owner {
 void *lock, *cal_dma; struct snd_soc_card *card;
 struct qcom_flame_vi_machine *machine;
 struct flame_audio_owner_session *session;
 struct q6afe_instance_id_state *format_state;
 bool amp_fault, output_fault, cirrus_port_selected, cirrus_enable_requested;
 u64 last_guard_epoch, last_dsp_epoch;
};
struct flame_audio_provider_view { struct q6core *core; const struct apr_device *afe; u64 binding_epoch; };
static struct flame_audio_provider_view v;
static struct flame_core_global_ack real;
static int provider_errno, ticket_errno, retire_errno, afe_epoch_errno, afe_end_errno, fmt_end_errno, fmt_abort_errno, confirm_errno, abort_cached_errno;
static bool same_hal, pcm_active, matched[2], quiet[2], idle[2];
static unsigned int forget_count, release_count, afe_end_count, fmt_end_count, fmt_abort_count, confirm_count, abort_cached_count, logs;
static int lock, coreptr, afeptr, dmaptr, routerptr;
static struct snd_soc_dai daiids[2] = {{0}, {1}};
static void *lock_expected;
#define lockdep_assert_held(p) assert((p)==lock_expected)
#define snd_soc_dpcm_mutex_assert_held(x) assert(x)
#define dev_info(...) do { logs++; } while(0)
static int flame_owner_view_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s, struct flame_audio_provider_view *out) {
 assert(s==o->session); if(provider_errno||!s->accepting) return provider_errno?:-ESTALE; *out=v; return 0;
}
static int flame_fixed_global_ticket(struct flame_fixed_global_lease *g, struct flame_audio_owner *o, u64 e, struct q6core *c, const struct apr_device *a, struct flame_core_global_ack *out) {
 assert(g==&o->session->global && e==o->session->session_epoch && c==v.core && a==v.afe); if(ticket_errno) return ticket_errno; *out=real; return 0;
}
static struct snd_soc_dai *flame_owner_dai_locked(struct flame_audio_owner *o, int i) { (void)o; assert(i>=0&&i<2); return &daiids[i]; }
static bool q6afe_tdm_dai_matches_apr(struct snd_soc_dai *d, const struct apr_device *a) { assert(a==v.afe); return matched[d->id]; }
static bool q6afe_tdm_dai_is_quiescent(struct snd_soc_dai *d) { return quiet[d->id]; }
static bool q6afe_flame_dai_group_idle(struct snd_soc_dai *d) { return idle[d->id]; }
static int flame_afe_lease_check_epoch(struct flame_afe_lease_session *l, struct flame_audio_owner *o, u64 e, u64 d) { assert(l==&o->session->afe&&e==o->session->session_epoch&&d==o->session->dsp_epoch); return afe_epoch_errno; }
static int qcom_flame_vi_machine_retired_locked(struct qcom_flame_vi_machine *m, u64 g) { assert(m->guard_generation==g&&!m->epoch_bound); return retire_errno; }
static bool flame_owner_same_hal_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s) { return same_hal&&s&&s==o->session&&s->accepting; }
static bool q6afe_instance_id_pcm_active(struct snd_soc_card *card) { assert(card); return pcm_active; }
static int flame_afe_lease_end_format_quiescent(struct flame_afe_lease_session *l, struct flame_audio_owner *o, u64 e, u64 d) {
 assert(l==&o->session->afe&&e==o->session->session_epoch&&d==o->session->dsp_epoch); afe_end_count++; if(afe_end_errno) return afe_end_errno; l->format=NULL; return 0;
}
static int q6afe_instance_id_end_quiescent(struct q6afe_instance_id_lease *l) {
 assert(l->state&&l->attempted); fmt_end_count++; if(fmt_end_errno) return fmt_end_errno; l->state=NULL; l->attempted=false; return 0;
}
static int q6afe_instance_id_abort_unsent(struct q6afe_instance_id_lease *l) {
 assert(l->state&&!l->attempted); fmt_abort_count++; if(fmt_abort_errno) return fmt_abort_errno; l->state=NULL; l->requested=false; return 0;
}
static int flame_owner_abort_cached_locked(struct flame_audio_owner_session *s, int i) {
 abort_cached_count++; if(abort_cached_errno) return abort_cached_errno; s->route[i].snapshot=NULL; s->afe.slot[i].in_use=false; return 0;
}
static void flame_owner_forget_sources_locked(struct flame_audio_owner *o, struct flame_audio_owner_session *s) {
 assert(o->session==s); forget_count++; s->case_valid=false; s->media_ready[0]=s->media_ready[1]=0;
}
static void flame_cirrus_config_release(struct flame_cirrus_cached_config *c) { release_count++; memset(c,0,sizeof(*c)); }
static int mock_confirm_muted(void *owner, u64 gen) { (void)owner; assert(gen); confirm_count++; return confirm_errno; }
'''
    post = '''
static struct flame_audio_owner o;
static struct flame_audio_owner_session s;
static struct qcom_flame_vi_machine m;
static struct snd_soc_card card;
static struct snd_pcm_substream runtime;
static int pcmmock, fakeptr;
static struct snd_soc_dai_link link={.id=4};
static struct snd_soc_pcm_runtime rtd={.card=&card,.pcm=&pcmmock,.dai_link=&link};
static struct q6afe_instance_id_state format;
static int checks;
static void fixture(void) {
 memset(&o,0,sizeof(o)); memset(&s,0,sizeof(s)); memset(&m,0,sizeof(m));
 provider_errno=ticket_errno=retire_errno=afe_epoch_errno=afe_end_errno=fmt_end_errno=fmt_abort_errno=confirm_errno=abort_cached_errno=0;
 runtime=(struct snd_pcm_substream){.stream=0,.pcm=&pcmmock,.rtd=&rtd};
 same_hal=true; pcm_active=false; matched[0]=matched[1]=quiet[0]=quiet[1]=idle[0]=idle[1]=true;
 forget_count=release_count=afe_end_count=fmt_end_count=fmt_abort_count=confirm_count=abort_cached_count=logs=0;
 o.lock=lock_expected=&lock; o.card=&card; o.machine=&m; o.session=&s; o.format_state=&format; o.cal_dma=&dmaptr;
 o.last_guard_epoch=41; o.last_dsp_epoch=52; o.cirrus_port_selected=o.cirrus_enable_requested=true;
 s.session_epoch=63; s.guard_generation=41; s.dsp_epoch=52; s.accepting=true; s.case_valid=true; s.cirrus_attempted=true;
 s.guard=(struct flame_cirrus_guard){.live=true,.generation=41,.calibration_valid=true,.feedback_pcm_active=true,.feedback_dsp_active=true};
 for(int i=0;i<2;i++){
  s.guard.port[i]=(struct flame_cirrus_guard_port){.topology_acked=true,.config_planned=true,.protection_acked=true,.final_usecase_acked=true,.config_total=256,.config_acked=256};
  s.media_ready[i]=15; s.route[i].have_topology=true; s.factory[i].fw=&fakeptr; s.factory[i].ticket=41;
 }
 s.format=(struct q6afe_instance_id_lease){.state=&format,.requested=true,.attempted=true};
 s.afe.format=&s.format;
 v=(struct flame_audio_provider_view){.core=(void*)&coreptr,.afe=(void*)&afeptr,.binding_epoch=74};
 real=(struct flame_core_global_ack){.kind=FLAME_CORE_ACK_HAL_V3,.core=v.core,.afe=v.afe,.router=(const void*)&routerptr,.transaction=22,
  .v3={.id={.core=v.core,.afe=v.afe,.source_owner=&s.global,.dma_owner=o.cal_dma,.owner_epoch=63,.binding_epoch=74,.dsp_generation=85,.authority=FL_V3_AUTH_HAL_TYPE39},
  .map_token=21,.register_token=22,.unmap_token=23,.variant=1,.bytes=4060,.coverage=15}};
 m=(struct qcom_flame_vi_machine){.graph_ready=true,.epoch_bound=true,.guard=&s.guard,.afe_lease=&s.afe,.global_lease=&s.global,
  .owner=&o,.card=&card,.lock=&lock,.core=v.core,.afe=v.afe,.service_epoch=63,.dsp_epoch=52,.guard_generation=41,.global_ticket=real,.confirm_muted_locked=mock_confirm_muted};
}
static void revoked_pre_unmute(void) {
 fixture();
 flame_cirrus_guard_invalidate(&s.guard);
 m.epoch_bound = false;
}
#define FAIL_REC(mut) do { revoked_pre_unmute(); mut; assert(flame_owner_pre_unmute_recover_locked(&o,&s,&card)<0); assert(!s.guard.live && s.guard_generation==41 && !forget_count); checks++; } while(0)
int main(void) {
 /* 1. Pre-FE clean standby (pcm42 stopped before any FE claim) succeeds and advances generation */
 fixture(); flame_cirrus_guard_invalidate(&s.guard); m.epoch_bound=false;
 assert(s.media_guard_generation==0 && !s.media_retired);
 assert(flame_audio_owner_clean_standby_locked(&o, 41) == 0 && s.clean_standby); checks++;
 assert(flame_owner_playback_epoch_locked(&o, &s, &card) == 0 && s.guard.live && s.guard_generation == 42); checks++;

 /* 2. abort_unsent (FE claimed then aborted) MUST STILL FAIL clean_standby and pre_unmute_recover */
 fixture();
 assert(flame_audio_owner_media_claim_locked(&o, &runtime, 4, &real) == 0);
 assert(flame_audio_owner_media_abort_unsent_locked(&o, &runtime, 4, &real) == 0);
 flame_cirrus_guard_invalidate(&s.guard); m.epoch_bound=false;
 assert(flame_audio_owner_clean_standby_locked(&o, 41) == -ESTALE); checks++;
 assert(flame_owner_pre_unmute_recover_locked(&o, &s, &card) == -ESTALE); checks++;

 /* 3. Pre-unmute recovery succeeds when revoked before FE claim and all ports/amps quiescent & muted */
 revoked_pre_unmute();
 s.route[0].snapshot = &fakeptr; s.afe.slot[0].in_use = true; /* unsent cached snapshot */
 assert(flame_owner_pre_unmute_recover_locked(&o, &s, &card) == 0);
 assert(s.guard.live && s.guard_generation == 42 && o.last_guard_epoch == 42 && confirm_count == 1 && abort_cached_count == 2 && fmt_end_count == 1 && forget_count == 1); checks++;

 /* 4. Pre-unmute recovery with unsent format lease uses abort_unsent */
 revoked_pre_unmute(); s.format.attempted = false;
 assert(flame_owner_pre_unmute_recover_locked(&o, &s, &card) == 0);
 assert(s.guard.live && s.guard_generation == 42 && fmt_abort_count == 1 && fmt_end_count == 0); checks++;

 /* 5. Pre-unmute recovery with no format lease yet */
 revoked_pre_unmute(); s.format.state = NULL; s.afe.format = NULL;
 assert(flame_owner_pre_unmute_recover_locked(&o, &s, &card) == 0);
 assert(s.guard.live && s.guard_generation == 42 && afe_end_count == 0); checks++;

 /* 6. Every fault condition stays fail-closed */
 FAIL_REC(o.amp_fault = true);
 FAIL_REC(o.output_fault = true);
 FAIL_REC(m.close_error = -EIO);
 FAIL_REC(m.epoch_bound = true);
 FAIL_REC(m.tx_open = true);
 FAIL_REC(m.normal_rx_open = true);
 FAIL_REC(m.muted_rx_cookie = 9);
 FAIL_REC(m.muted_rx_start_attempted = true);
 FAIL_REC(m.confirm_muted_locked = NULL);
 FAIL_REC(confirm_errno = -EIO);
 FAIL_REC(s.afe.slot[0].attempted = true);
 FAIL_REC(s.afe.slot[1].attempted = true);
 FAIL_REC(s.route[0].topology_common_acked = true);
 FAIL_REC(quiet[0] = false);
 FAIL_REC(idle[1] = false);
 FAIL_REC(matched[0] = false);
 FAIL_REC(pcm_active = true);
 FAIL_REC(s.media_guard_generation = 41);
 FAIL_REC(s.media_retired = true);
 FAIL_REC(s.media_runtime = &runtime);
 FAIL_REC(same_hal = false);
 FAIL_REC(s.clean_standby = true);
 printf("PASS Test 2 (pre-FE standby & pre-unmute recovery): %d cases\\n", checks);
 return 0;
}
'''
    (tdp / 'owner_test.c').write_text(pre + '\n\n'.join(extract_func(owner_s, f) for f in funcs) + post)
    subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-function', '-Wno-unused-parameter',
                    '-fsanitize=undefined', '-fno-sanitize-recover=all',
                    str(tdp / 'owner_test.c'), '-o', str(tdp / 'owner_test')], check=True)
    subprocess.run([str(tdp / 'owner_test')], check=True)

    # ---- Test 3: q6afe_flame_cirrus_stock_health bounded -EAGAIN settle polling ----
    q6afe_s = (QDSP6 / 'q6afe.c').read_text()
    health_fn = extract_func(q6afe_s, 'q6afe_flame_cirrus_stock_health')
    (tdp / 'health_test.c').write_text(
        '#include <assert.h>\n#include <stdio.h>\n#include <stdint.h>\n#include <stdbool.h>\n'
        '#include <string.h>\n#include <errno.h>\n'
        'typedef uint32_t u32; typedef uint64_t u64; typedef uint8_t u8;\n'
        'struct q6afe { void *dev; int lock; };\n'
        'struct q6afe_port { struct q6afe *afe; int id; };\n'
        'struct q6core { int dummy; };\n'
        'struct flame_core_global_ack { int dummy; };\n'
        'struct flame_cirrus_rx_case { int dummy; };\n'
        'static int current_ret, temp_ret, fail_after_cur;\n'
        'static int eagain_until, calls, sleeps, logs;\n'
        'static void mutex_lock(int *l) { assert(!*l); *l = 1; }\n'
        'static void mutex_unlock(int *l) { assert(*l); *l = 0; }\n'
        'static void msleep(unsigned int ms) { assert(ms == 25); sleeps++; }\n'
        'static bool flame_cirrus_real_pair(struct q6afe_port *rx, struct q6afe_port *tx) { return rx && tx && rx->afe == tx->afe; }\n'
        'static bool flame_cirrus_case_valid(const struct flame_cirrus_rx_case *a) { return a != NULL; }\n'
        '#define dev_info_ratelimited(...) do { logs++; } while(0)\n'
        '#define dev_err_ratelimited(...) do { logs++; } while(0)\n'
        'static int flame_cirrus_stock_current_locked(struct q6afe_port *rx, struct q6afe_port *tx, struct q6core *c, const struct flame_core_global_ack *g) {\n'
        '  assert(rx->afe->lock == 1); (void)tx; (void)c; (void)g;\n'
        '  if (fail_after_cur > 0 && calls >= fail_after_cur) return -ESTALE;\n'
        '  return current_ret;\n'
        '}\n'
        'static int flame_cirrus_get_temp_locked(struct q6afe_port *rx, const struct flame_cirrus_rx_case *a) {\n'
        '  assert(rx->afe->lock == 1); (void)a;\n'
        '  calls++;\n'
        '  if (calls < eagain_until) return -EAGAIN;\n'
        '  return temp_ret;\n'
        '}\n'
        + health_fn + '\n'
        'int main(void) {\n'
        '  struct q6afe afe = {0};\n'
        '  struct q6afe_port rx = {&afe, 0}, tx = {&afe, 1};\n'
        '  struct q6core core = {0}; struct flame_core_global_ack g = {0}; struct flame_cirrus_rx_case acc = {0};\n'
        '  /* Case 1: Immediate success on attempt 1, zero sleeps, mutex unlocked */\n'
        '  current_ret=temp_ret=eagain_until=fail_after_cur=calls=sleeps=logs=0;\n'
        '  assert(q6afe_flame_cirrus_stock_health(&rx,&tx,&core,&g,&acc) == 0 && calls == 1 && sleeps == 0 && afe.lock == 0);\n'
        '  /* Case 2: Settles on attempt 6 (5x25ms = 125ms) -> succeeds */\n'
        '  calls=sleeps=logs=0; eagain_until=6;\n'
        '  assert(q6afe_flame_cirrus_stock_health(&rx,&tx,&core,&g,&acc) == 0 && calls == 6 && sleeps == 5 && afe.lock == 0);\n'
        '  /* Case 3: Never settles -> bounded 24 attempts (23 sleeps), returns -EAGAIN and logs */\n'
        '  calls=sleeps=logs=0; eagain_until=99;\n'
        '  assert(q6afe_flame_cirrus_stock_health(&rx,&tx,&core,&g,&acc) == -EAGAIN && calls == 24 && sleeps == 23 && logs == 1 && afe.lock == 0);\n'
        '  /* Case 4: Hard decode error (-EKEYREJECTED) fails immediately on attempt 1 with 0 sleeps */\n'
        '  calls=sleeps=logs=0; eagain_until=0; temp_ret=-EKEYREJECTED;\n'
        '  assert(q6afe_flame_cirrus_stock_health(&rx,&tx,&core,&g,&acc) == -EKEYREJECTED && calls == 1 && sleeps == 0 && logs == 1 && afe.lock == 0);\n'
        '  /* Case 5: Port stops / becomes stale mid-retry -> stops immediately with -ESTALE */\n'
        '  calls=sleeps=logs=0; eagain_until=10; temp_ret=0; fail_after_cur=3;\n'
        '  assert(q6afe_flame_cirrus_stock_health(&rx,&tx,&core,&g,&acc) == -ESTALE && calls == 3 && sleeps == 3 && logs == 1 && afe.lock == 0);\n'
        '  printf("PASS Test 3 (stock_health bounded settle polling): 5 cases\\n");\n'
        '  return 0;\n'
        '}\n'
    )
    subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fno-sanitize-recover=all',
                    str(tdp / 'health_test.c'), '-o', str(tdp / 'health_test')], check=True)
    subprocess.run([str(tdp / 'health_test')], check=True)

print('ALL R22 HOST TESTS PASSED')
