/* SPDX-License-Identifier: GPL-2.0-only */
/* Bounded, sanitized kmsg failure-line filter for temporary diagnostic boot.
 * Include after <linux/string.h> (or <string.h> / <stdio.h> on host).
 * Selects only high-signal boot/storage/security/SELinux/graphics error lines
 * and strips control characters before emitting over USB CDC.
 */
#ifndef FLAME_LOG_FILTER_H
#define FLAME_LOG_FILTER_H

#define FLAME_LOG_SLOTS 128U
#define FLAME_LOG_LINE 224U

struct flame_log_ring {
    unsigned int head;
    unsigned int tail;
    unsigned int count;
    unsigned int seq;
    unsigned int dropped;
    char lines[FLAME_LOG_SLOTS][FLAME_LOG_LINE];
    unsigned int line_seq[FLAME_LOG_SLOTS];
    char last[FLAME_LOG_LINE];
};

static int flame_log_has_ci(const char *hay, const char *needle)
{
    size_t i, j;
    if (!needle[0])
        return 1;
    for (i = 0; hay[i]; ++i) {
        for (j = 0; needle[j]; ++j) {
            char a = hay[i + j];
            char b = needle[j];
            if (!a)
                return 0;
            if (a >= 'A' && a <= 'Z')
                a = (char)(a + ('a' - 'A'));
            if (b >= 'A' && b <= 'Z')
                b = (char)(b + ('a' - 'A'));
            if (a != b)
                break;
        }
        if (!needle[j])
            return 1;
    }
    return 0;
}

static int flame_log_has_err_word(const char *s)
{
    static const char *const words[] = {
        "fail", "error", "err=", "errno", "denied", "abort", "timeout",
        "reset", "corrupt", "invalid", "unable", "cannot", "could not",
        "fatal", "panic", "crash", "exited with status", "received signal",
        "received sig", "critical", "not found", "missing", "refused",
        "unsupported", "sense"
    };
    unsigned int i;
    for (i = 0; i < sizeof(words) / sizeof(words[0]); ++i) {
        if (flame_log_has_ci(s, words[i]))
            return 1;
    }
    return 0;
}

static int flame_log_is_internal_counter(const char *line)
{
    static const char *const prefixes[] = {
        "FL20DEV ", "FL21PROBE ", "FL24U ", "FL25OP ", "FL25PM ",
        "FL26POWER ", "FL27DRM ", "FL27MODE ", "FL27NODE ",
        "FL28KMS ", "FL28PERM ", "FL29SHOW ", "FLGFX1 "
    };
    unsigned int i;
    for (i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); ++i) {
        if (strstr(line, prefixes[i]))
            return 1;
    }
    return 0;
}

static int flame_log_select(const char *line)
{
    if (!line || !line[0])
        return 0;
    if (flame_log_is_internal_counter(line))
        return 0;

    /* Always capture SELinux denials across all services. */
    if (strstr(line, "avc:") && strstr(line, "denied"))
        return 1;

    /* Always capture linker/crash/handoff/panic/lockup/OOM diagnostics. */
    if (strstr(line, "FL29STK") ||
        strstr(line, "CANNOT LINK EXECUTABLE") ||
        strstr(line, "Fatal signal") ||
        strstr(line, "Received sys.powerctl") ||
        strstr(line, "V18 ") ||
        strstr(line, "V18EVENT") ||
        strstr(line, "Kernel panic") ||
        strstr(line, "Internal error:") ||
        strstr(line, "Unable to handle") ||
        strstr(line, "BUG:") ||
        strstr(line, "Oops") ||
        strstr(line, "Out of memory") ||
        strstr(line, "Kill process") ||
        strstr(line, "Killed process") ||
        flame_log_has_ci(line, "soft lockup") ||
        flame_log_has_ci(line, "hard lockup") ||
        flame_log_has_ci(line, "watchdog") ||
        strstr(line, "rcu_sched"))
        return 1;

    /* Always capture vold, fs_mgr, mount_all, fscrypt, inline crypto, and
     * security/TEE/Citadel/Keystore lifecycle or error messages.
     */
    if (flame_log_has_ci(line, "vold") ||
        strstr(line, "fs_mgr") ||
        strstr(line, "mount_all") ||
        strstr(line, "fscrypt") ||
        strstr(line, "blk-crypto") ||
        strstr(line, "inline_crypto") ||
        flame_log_has_ci(line, "qseecom") ||
        flame_log_has_ci(line, "citadel") ||
        flame_log_has_ci(line, "strongbox") ||
        flame_log_has_ci(line, "keymaster") ||
        flame_log_has_ci(line, "keystore2") ||
        flame_log_has_ci(line, "boot-service") ||
        flame_log_has_ci(line, "bootcontrol") ||
        flame_log_has_ci(line, "rpmb") ||
        strstr(line, "FLAME-ION:"))
        return 1;

    /* Capture late-boot stage, BPF/netd, USB gadget/configfs, and runtime bring-up. */
    if (strstr(line, "dwc3") ||
        strstr(line, "configfs-gadget") ||
        strstr(line, "usb_gadget") ||
        strstr(line, "flamelog") ||
        strstr(line, "sys.usb.") ||
        flame_log_has_ci(line, "NetBpfLoad") ||
        flame_log_has_ci(line, "BpfLoader") ||
        flame_log_has_ci(line, "BpfHandler") ||
        flame_log_has_ci(line, "NetdUpdatable") ||
        flame_log_has_ci(line, "netd1shot") ||
        flame_log_has_ci(line, "libprocessgroup") ||
        flame_log_has_ci(line, "linkerconfig") ||
        flame_log_has_ci(line, "zygote") ||
        flame_log_has_ci(line, "system_server") ||
        (flame_log_has_ci(line, "apexd") &&
         (flame_log_has_err_word(line) ||
          strstr(line, "Bootstrap") ||
          strstr(line, "Activated") ||
          strstr(line, "Marking") ||
          strstr(line, "All ") ||
          strstr(line, "done"))))
        return 1;

    /* Capture Android init stage transitions, service starts, exits, and failures. */
    if (strstr(line, "init:") &&
        (strstr(line, "processing action (") ||
         flame_log_has_ci(line, "starting service '") ||
         strstr(line, "exited with status") ||
         strstr(line, "received signal") ||
         strstr(line, "received SIG") ||
         strstr(line, "wait_for_prop") ||
         flame_log_has_err_word(line)))
        return 1;

    /* Capture storage/filesystem/graphics subsystem errors only. */
    if ((strstr(line, "/data") || strstr(line, "/metadata") ||
         flame_log_has_ci(line, "f2fs") ||
         flame_log_has_ci(line, "ext4") ||
         strstr(line, "dm-") ||
         strstr(line, "device-mapper") ||
         flame_log_has_ci(line, "ufshcd") ||
         flame_log_has_ci(line, "scsi") ||
         flame_log_has_ci(line, "surfaceflinger") ||
         flame_log_has_ci(line, "hwcomposer") ||
         flame_log_has_ci(line, "simpledrm") ||
         flame_log_has_ci(line, "kgsl") ||
         flame_log_has_ci(line, "adreno") ||
         strstr(line, "[drm]")) &&
        flame_log_has_err_word(line))
        return 1;

    return 0;
}

static size_t flame_log_sanitize(const char *src, char *dst, size_t dst_size)
{
    size_t out = 0;
    int prev_space = 1;
    if (!dst || dst_size == 0)
        return 0;
    for (; *src && out + 1 < dst_size; ++src) {
        unsigned char c = (unsigned char)*src;
        if (c >= 0x20U && c <= 0x7eU) {
            if (c == ' ') {
                if (!prev_space) {
                    dst[out++] = ' ';
                    prev_space = 1;
                }
            } else {
                dst[out++] = (char)c;
                prev_space = 0;
            }
        } else if (!prev_space) {
            dst[out++] = ' ';
            prev_space = 1;
        }
    }
    while (out > 0 && dst[out - 1] == ' ')
        --out;
    dst[out] = '\0';
    return out;
}

static void flame_log_observe(struct flame_log_ring *r, const char *raw_line)
{
    char clean[FLAME_LOG_LINE];
    size_t n;
    if (!r || !flame_log_select(raw_line))
        return;
    n = flame_log_sanitize(raw_line, clean, sizeof(clean));
    if (!n)
        return;
    if (!strcmp(clean, r->last))
        return;
    memcpy(r->last, clean, n + 1);
    if (r->seq != ~0U)
        ++r->seq;
    if (r->count >= FLAME_LOG_SLOTS) {
        if (r->dropped != ~0U)
            ++r->dropped;
        return;
    }
    memcpy(r->lines[r->tail], clean, n + 1);
    r->line_seq[r->tail] = r->seq;
    r->tail = (r->tail + 1U) % FLAME_LOG_SLOTS;
    ++r->count;
}

/* Format as many complete FL29LOG lines as fit within out_cap bytes. */
static unsigned int flame_log_drain(struct flame_log_ring *r, char *out,
                                    unsigned int out_cap)
{
    unsigned int used = 0;
    while (r && r->count > 0) {
        char prefix[32];
        int plen;
        size_t mlen;
        unsigned int total;
        unsigned int idx = r->head;
#ifdef __KERNEL__
        plen = scnprintf(prefix, sizeof(prefix), "FL29LOG seq=%u ", r->line_seq[idx]);
#else
        plen = snprintf(prefix, sizeof(prefix), "FL29LOG seq=%u ", r->line_seq[idx]);
        if (plen < 0 || (size_t)plen >= sizeof(prefix))
            break;
#endif
        mlen = strlen(r->lines[idx]);
        total = (unsigned int)plen + (unsigned int)mlen + 2U; /* \r\n */
        if (total + 1U > out_cap - used)
            break;
        memcpy(out + used, prefix, (size_t)plen);
        used += (unsigned int)plen;
        memcpy(out + used, r->lines[idx], mlen);
        used += (unsigned int)mlen;
        out[used++] = '\r';
        out[used++] = '\n';
        r->head = (r->head + 1U) % FLAME_LOG_SLOTS;
        --r->count;
    }
    if (out_cap > 0)
        out[used < out_cap ? used : out_cap - 1U] = '\0';
    return used;
}

#endif /* FLAME_LOG_FILTER_H */
