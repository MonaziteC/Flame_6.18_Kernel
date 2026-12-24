/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "log_filter.h"

int main(void)
{
    struct flame_log_ring r;
    char buf[1024];
    unsigned int used;
    unsigned int i;

    memset(&r, 0, sizeof(r));

    /* Benign and internal counter lines must be ignored. */
    assert(!flame_log_select(""));
    assert(!flame_log_select("[   1.000] sched: energy model initialized"));
    assert(!flame_log_select("[   2.000] FL20DEV 0 1 13"));
    assert(!flame_log_select("[   2.001] FL25OP 3 2"));
    assert(!flame_log_select("[   2.002] FL27DRM 0 1 0"));
    assert(!flame_log_select("[   2.003] FLGFX1 4 0"));
    assert(!flame_log_select("[   2.004] ufshcd-qcom 1d84000.ufshc: link startup ok"));

    /* High-signal vold, storage, security, SELinux, and init failure lines must match. */
    assert(flame_log_select("[   5.120] init: Service 'vold' (pid 412) exited with status 1"));
    assert(flame_log_select("[   5.121] vold: Failed to prepare /data/misc/vold"));
    assert(flame_log_select("[   5.122] type=1400 audit(0.0:12): avc:  denied  { read } for  comm=\"vold\""));
    assert(flame_log_select("[   5.123] fs_mgr: __mount(source=/dev/block/sda,target=/metadata)=-1: Invalid argument"));
    assert(flame_log_select("[   5.124] fscrypt: AES-256-CTS-CBC using implementation \"cts-cbc-aes-ce\""));
    assert(flame_log_select("[   5.125] ufshcd-qcom 1d84000.ufshc: ufshcd_abort: cmd timeout"));
    assert(flame_log_select("[   5.126] qseecomd: failed to open /dev/qseecom"));
    assert(flame_log_select("[   5.127] init: Could not start 'keystore2': service not found"));
    assert(flame_log_select("[   5.128] V18 PID1 exec /system/bin/init selinux_setup"));
    assert(flame_log_select("[   5.129] simpledrm: atomic commit failed errno=-22"));
    assert(flame_log_select("[   5.130] FLAME-ION: alloc failed mask=0x8000000 flags=0x0 len=4096 rc=-13"));
    assert(flame_log_select("[   5.131] QSEECOM: ioctl nr=12 rc=-22"));
    assert(flame_log_select("[   5.132] android.hardware.boot-service.qti: Check failed: bootcontrol_init()"));
    assert(flame_log_select("[   5.133] bootcontrolhal: Could not read merge status: failed to find /misc partition"));

    /* Sanitization strips control chars and collapses whitespace. */
    flame_log_observe(&r, "  [  5.12]\tinit: Service 'vold'\x01\x02 exited with status 1\r\n");
    assert(r.count == 1 && r.seq == 1);
    assert(strcmp(r.lines[0], "[ 5.12] init: Service 'vold' exited with status 1") == 0);

    /* Consecutive duplicate is suppressed. */
    flame_log_observe(&r, "  [  5.12]\tinit: Service 'vold'\x01\x02 exited with status 1\r\n");
    assert(r.count == 1 && r.seq == 1);

    /* Distinct second message is queued. */
    flame_log_observe(&r, "avc:  denied  { write } for comm=\"vold\"");
    assert(r.count == 2 && r.seq == 2);

    /* Drain formats complete FL29LOG lines without truncation. */
    used = flame_log_drain(&r, buf, sizeof(buf));
    assert(used > 0 && r.count == 0);
    assert(strstr(buf, "FL29LOG seq=1 [ 5.12] init: Service 'vold' exited with status 1\r\n") == buf);
    assert(strstr(buf, "FL29LOG seq=2 avc: denied { write } for comm=\"vold\"\r\n") != NULL);

    /* Small buffer only drains lines that completely fit. */
    flame_log_observe(&r, "vold: first error line");
    flame_log_observe(&r, "vold: second error line");
    used = flame_log_drain(&r, buf, 45);
    assert(used == strlen("FL29LOG seq=3 vold: first error line\r\n"));
    assert(r.count == 1);
    used = flame_log_drain(&r, buf, sizeof(buf));
    assert(strcmp(buf, "FL29LOG seq=4 vold: second error line\r\n") == 0);
    assert(r.count == 0);

    /* Overflow keeps earliest root-cause lines and counts drops. */
    for (i = 0; i < FLAME_LOG_SLOTS + 10; ++i) {
        char msg[64];
        snprintf(msg, sizeof(msg), "vold: error #%u", i);
        flame_log_observe(&r, msg);
    }
    assert(r.count == FLAME_LOG_SLOTS);
    assert(r.dropped == 10);
    used = flame_log_drain(&r, buf, 64);
    assert(strstr(buf, "vold: error #0\r\n") != NULL);

    return 0;
}
