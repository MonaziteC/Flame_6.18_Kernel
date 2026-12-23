/* SPDX-License-Identifier: GPL-2.0-only */
/* Fold an allowlist of init / HIDL log messages into counters only.
 * Include after <linux/string.h> or the host's <string.h>. Never emit log text.
 */
struct flame_sec_events {
    unsigned int starts[3], unknown[3], endings[3];
    unsigned int default_refs, strongbox_refs;
};

static void flame_sec_inc(unsigned int *p)
{
    if (*p != ~0U)
        ++*p;
}

static int flame_sec_namechar(char c)
{
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
           (c >= '0' && c <= '9') || c == '_' || c == '.' ||
           c == '-' || c == '/';
}

static int flame_sec_instance(const char *line, const char *name)
{
    const char *const prefix = "IKeymasterDevice/";
    const size_t plen = strlen(prefix), nlen = strlen(name);
    const char *p = line;
    while ((p = strstr(p, prefix)) != NULL) {
        const int left_ok = p == line || !flame_sec_namechar(p[-1]);
        p += plen;
        if (left_ok && strncmp(p, name, nlen) == 0 && !flame_sec_namechar(p[nlen]))
            return 1;
    }
    return 0;
}

static void flame_sec_observe(struct flame_sec_events *s, const char *line)
{
    static const char *const services[] = {
        "vendor.qseecomd", "keymaster-4-0", "vendor.keymaster-4-1-citadel"
    };
    const char *start = strstr(line, "starting service '");
    const char *ended = strstr(line, "Service '");
    const char *missing = line;
    unsigned int i;

    for (i = 0; i < sizeof(services)/sizeof(services[0]); ++i) {
        const char *name = services[i];
        size_t len = strlen(name);
        if (start) {
            const char *p = start + sizeof("starting service '") - 1;
            if (!strncmp(p, name, len) && p[len] == '\'')
                flame_sec_inc(&s->starts[i]);
        }
        if (ended) {
            const char *p = ended + sizeof("Service '") - 1;
            if (!strncmp(p, name, len) && p[len] == '\'' &&
                (strstr(p + len + 1, "exited with status ") ||
                 strstr(p + len + 1, "received signal ") ||
                 strstr(p + len + 1, "received SIG")))
                flame_sec_inc(&s->endings[i]);
        }
    }
    /* AOSP do_start emits lowercase "service NAME not found". */
    while ((missing = strstr(missing, "service ")) != NULL) {
        missing += sizeof("service ") - 1;
        for (i = 0; i < sizeof(services)/sizeof(services[0]); ++i) {
            size_t len = strlen(services[i]);
            if (!strncmp(missing, services[i], len) &&
                !strncmp(missing + len, " not found", sizeof(" not found") - 1) &&
                !flame_sec_namechar(missing[len + sizeof(" not found") - 1])) {
                flame_sec_inc(&s->unknown[i]);
                return;
            }
        }
    }
    if (flame_sec_instance(line, "default"))
        flame_sec_inc(&s->default_refs);
    if (flame_sec_instance(line, "strongbox"))
        flame_sec_inc(&s->strongbox_refs);
}
