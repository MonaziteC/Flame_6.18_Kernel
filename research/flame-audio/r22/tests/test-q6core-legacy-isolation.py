#!/usr/bin/env python3
"""Host UBSan test for R22c q6core.c zero-token legacy_faulted isolation."""
from pathlib import Path
import re, subprocess, sys, tempfile

src = Path(sys.argv[1]).resolve() / "sound/soc/qcom/qdsp6/q6core.c"
text = src.read_text()

m = re.search(r'(?m)^static int q6core_legacy_query_token\(', text)
assert m, "q6core_legacy_query_token not found"
b = text.find('{', m.start())
depth = 0
end = None
for i in range(b, len(text)):
    if text[i] == '{':
        depth += 1
    elif text[i] == '}':
        depth -= 1
        if depth == 0:
            end = i + 1
            break
assert end is not None
fn = text[m.start():end]

harness = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_PKT_VER 0
#define APR_HDR_SIZE 20
#define APR_HDR_LEN(n) ((n) / 4)
#define APR_HDR_FIELD(mt, hl, ver) (((mt) << 8) | ((hl) << 4) | (ver))
#define AVCS_CMD_ADSP_EVENT_GET_STATE 0x0001290cU
#define Q6_READY_TIMEOUT_MS 1000
#define BIT(n) (1U << (n))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define lockdep_assert_held(x) ((void)(x))
#define spin_lock_irqsave(l, f) do { (void)(l); (f) = 0; } while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(l); (void)(f); } while (0)
#define msecs_to_jiffies(x) (x)

struct apr_hdr {
    u16 hdr_field, pkt_size;
    u8 src_svc, src_domain;
    u16 src_port;
    u8 dest_svc, dest_domain;
    u16 dest_port;
    u32 token, opcode;
};
struct apr_pkt { struct apr_hdr hdr; };

struct q6core {
    int lock, topology_lock, wait;
    void *adev;
    bool topology_live, legacy_faulted, legacy_pending, resp_received, get_state_supported;
    u32 legacy_cmd, legacy_token, avcs_state;
    int legacy_error;
};

static int stub_send_rc;
static long stub_wait_done;
static bool stub_set_resp;
static u32 stub_last_token;
static unsigned stub_send_calls;

static int apr_send_pkt(void *adev, struct apr_pkt *pkt) {
    (void)adev;
    stub_send_calls++;
    stub_last_token = pkt->hdr.token;
    return stub_send_rc;
}

static long wait_event_timeout_stub(struct q6core *core) {
    if (stub_set_resp)
        core->resp_received = true;
    return stub_wait_done;
}
#define wait_event_timeout(wq, cond, timeout) wait_event_timeout_stub(core)
''' + fn + r'''

int main(void) {
    struct q6core c;
    unsigned cases = 0;

    /* 1. Zero-token timeout poisons legacy_faulted */
    memset(&c, 0, sizeof(c));
    c.topology_live = true;
    stub_send_rc = APR_HDR_SIZE;
    stub_wait_done = 0;
    stub_set_resp = false;
    stub_send_calls = 0;
    assert(q6core_legacy_query_token(&c, AVCS_CMD_ADSP_EVENT_GET_STATE, 0) == -ETIMEDOUT);
    assert(c.legacy_faulted == true);
    assert(c.legacy_pending == false);
    cases++;

    /* 2. Subsequent zero-token query still fails closed with -EIO */
    stub_send_calls = 0;
    assert(q6core_legacy_query_token(&c, AVCS_CMD_ADSP_EVENT_GET_STATE, 0) == -EIO);
    assert(stub_send_calls == 0);
    cases++;

    /* 3. Unique-token (BIT(30)|1) query is NOT blocked by legacy_faulted */
    stub_send_rc = APR_HDR_SIZE;
    stub_wait_done = 10;
    stub_set_resp = true;
    stub_send_calls = 0;
    assert(q6core_legacy_query_token(&c, AVCS_CMD_ADSP_EVENT_GET_STATE, BIT(30) | 1) == 0);
    assert(stub_send_calls == 1);
    assert(stub_last_token == (BIT(30) | 1));
    assert(c.legacy_pending == false);
    cases++;

    /* 4. Concurrent legacy_pending still blocks even unique-token query */
    c.legacy_pending = true;
    stub_send_calls = 0;
    assert(q6core_legacy_query_token(&c, AVCS_CMD_ADSP_EVENT_GET_STATE, BIT(30) | 2) == -EIO);
    assert(stub_send_calls == 0);
    c.legacy_pending = false;
    cases++;

    /* 5. Unique-token timeout does NOT set legacy_faulted when initially false */
    c.legacy_faulted = false;
    stub_wait_done = 0;
    stub_set_resp = false;
    assert(q6core_legacy_query_token(&c, AVCS_CMD_ADSP_EVENT_GET_STATE, BIT(30) | 3) == -ETIMEDOUT);
    assert(c.legacy_faulted == false);
    assert(c.legacy_pending == false);
    cases++;

    printf("PASS q6core legacy_faulted isolation UBSan test: %u cases\n", cases);
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="q6core-r22c-test-") as td:
    tdp = Path(td)
    cfile = tdp / "test.c"
    exe = tdp / "test"
    cfile.write_text(harness)
    subprocess.run(
        ["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
         "-fsanitize=undefined", "-fno-sanitize-recover=all", str(cfile), "-o", str(exe)],
        check=True,
    )
    subprocess.run([str(exe)], check=True)
