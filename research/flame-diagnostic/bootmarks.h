/* SPDX-License-Identifier: GPL-2.0-only */
/* Pure parser shared by the CDC collector and a native C fixture. */
static unsigned int flame_init_action(const char *s)
{
    static const struct { const char *name; unsigned int bit; } phases[] = {
        { "late-fs", 1U }, { "post-fs-data", 16U }, { "zygote-start", 32U },
    };
    const char *end = strstr(s, ") from (");
    unsigned int i;
    if (!end)
        return 0;
    for (i = 0; i < sizeof(phases) / sizeof(phases[0]); i++) {
        size_t n = strlen(phases[i].name);
        size_t width = (size_t)(end - s);
        if (width >= n && !memcmp(end - n, phases[i].name, n) &&
            (width == n || (width >= n + 4 && !memcmp(end - n - 4, " && ", 4))))
            return phases[i].bit;
    }
    return 0;
}

static unsigned int flame_boot_observe(const char *line)
{
    static const char action[] = "processing action (";
    static const char waiting[] = "SVC_EXEC service 'wait_for_strongbox' pid ";
    static const char reaped[] = "Service 'wait_for_strongbox' (pid ";
    static const char primary[] = "... started service 'zygote' has pid ";
    static const char secondary[] = "... started service 'zygote_secondary' has pid ";
    const char *p, *q;
    /* syslog=false suppresses priority, not printk time or caller prefixes. */
    while (*line == '[') {
        const char *q = line + 1;
        unsigned int n = 0;
        while (n < 24 && ((*q >= '0' && *q <= '9') || *q == '.' ||
                          *q == ' ' || *q == 'T' || *q == 'C')) {
            q++; n++;
        }
        if (!n || *q != ']') return 0;
        line = q + 1;
        while (*line == ' ') line++;
    }
    if (strncmp(line, "init: ", 6))
        return 0;
    p = line + 6;
    if (!strncmp(p, action, sizeof(action) - 1))
        return flame_init_action(p + sizeof(action) - 1);
    if (!strncmp(p, waiting, sizeof(waiting) - 1) &&
        strstr(p, ") started; waiting..."))
        return 2U;
    if (!strncmp(p, reaped, sizeof(reaped) - 1)) {
        q = p + sizeof(reaped) - 1;
        if (*q < '0' || *q > '9') return 0;
        while (*q >= '0' && *q <= '9') q++;
        if (!strncmp(q, ") exited with status ", 21)) {
            q += 21;
            if (*q < '0' || *q > '9') return 0;
            if (*q == '0' && (q[1] == ' ' || q[1] == '\n' || !q[1])) return 4U;
            if (*q >= '1' && *q <= '9') return 8U;
        } else if (!strncmp(q, ") received signal ", 18))
            return 8U;
        return 0;
    }
    if (!strncmp(p, primary, sizeof(primary) - 1))
        return 64U;
    if (!strncmp(p, secondary, sizeof(secondary) - 1))
        return 128U;
    return 0;
}
