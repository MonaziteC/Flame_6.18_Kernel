/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stddef.h>
#include <string.h>
#include "bootmarks.h"
int main(void)
{
    static const struct { const char *s; unsigned int bit; } cases[] = {
        { "init: processing action (late-fs) from (/vendor/etc/init/hw/init.sm8150.rc:1)", 1 },
        { "init: processing action (vendor.skip.init=0 && post-fs-data) from (/file:1)", 16 },
        { "init: processing action (zygote-start) from (/system/etc/init/hw/init.rc:1)", 32 },
        { "init: SVC_EXEC service 'wait_for_strongbox' pid 61 (uid 0 gid 0+0 context default) started; waiting...", 2 },
        { "init: Service 'wait_for_strongbox' (pid 61) exited with status 0 waiting took 2.123 seconds", 4 },
        { "init: Service 'wait_for_strongbox' (pid 61) exited with status 255 waiting took 0.1 seconds", 8 },
        { "init: Service 'wait_for_strongbox' (pid 61) received signal 6 waiting took 0.1 seconds", 8 },
        { "init: ... started service 'zygote' has pid 321", 64 },
        { "init: ... started service 'zygote_secondary' has pid 322", 128 },
        { "init: processing action (vendor.tries=late-fs) from (/file:2)", 0 },
        { "init: processing action (post-fs-data-checkpointed) from (/file:2)", 0 },
        { "init: processing action (late-fs) from truncated", 0 },
        { "[   13.753015][    T1] init: processing action (late-fs) from (/vendor/etc/init/hw/init.sm8150.rc:1)", 1 },
        { "[    T1] init: ... started service 'zygote' has pid 321", 64 },
        { "[   17.098765] init: Service 'wait_for_strongbox' (pid 61) exited with status 0", 4 },
        { "[wifi] init: ... started service 'zygote' has pid 321", 0 },
        { "init: starting service 'zygote'...", 0 },
        { "init: ... started service 'zygote_helper' has pid 322", 0 },
        { "init: Service 'wait_for_strongbox' (pid 6) exited with status 0x10", 0 },
        { "other: init: ... started service 'zygote' has pid 321", 0 },
        { "init: Command 'exec_start wait_for_strongbox' from /etc/init.rc:123", 0 },
        { "init: Service 'unrelated' exited with status 0", 0 },
    };
    unsigned int observed = 0;
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        unsigned int bit = flame_boot_observe(cases[i].s);
        assert(bit == cases[i].bit);
        observed |= bit;
    }
    assert(observed == 255);
    return 0;
}
