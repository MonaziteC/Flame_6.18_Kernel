/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stddef.h>
#include <string.h>
#include "security_events.h"

int main(void)
{
    struct flame_sec_events s = {0};
    flame_sec_observe(&s, "init: starting service 'vendor.qseecomd'...");
    flame_sec_observe(&s, "init: Service 'vendor.qseecomd' (pid 345) exited with status 255");
    flame_sec_observe(&s, "init: starting service 'vendor.qseecomd2'...");
    flame_sec_observe(&s, "init: Could not start 'keymaster-4-0': service keymaster-4-0 not found");
    flame_sec_observe(&s, "init: Service 'vendor.keymaster-4-1-citadel' (pid 321) received signal 6");
    flame_sec_observe(&s, "init: starting service 'vendor.keymaster-4-1-citadel'...");
    flame_sec_observe(&s, "init: starting service 'keymaster-4-0'...");
    flame_sec_observe(&s, "init: service keymaster-4-0-test not found");
    flame_sec_observe(&s, "init: service keymaster-4-0 not foundry");
    flame_sec_observe(&s, "hidl: android.hardware.keymaster@4.0::IKeymasterDevice/default; retry");
    flame_sec_observe(&s, "hidl: android.hardware.keymaster@4.0::IKeymasterDevice/strongbox");
    flame_sec_observe(&s, "hidl: IKeymasterDevice/default2 not actual default");
    flame_sec_observe(&s, "lookalike OtherIKeymasterDevice/strongbox");
    flame_sec_observe(&s, "hidl: Strongbox not an instance reference");
    flame_sec_observe(&s, "");
    assert(s.starts[0] == 1 && s.starts[1] == 1 && s.starts[2] == 1);
    assert(s.endings[0] == 1 && s.endings[1] == 0 && s.endings[2] == 1);
    assert(s.unknown[0] == 0 && s.unknown[1] == 1 && s.unknown[2] == 0);
    assert(s.default_refs == 1 && s.strongbox_refs == 1);
    flame_sec_observe(&s, "init: Service 'keymaster-4-0' (pid 471) received SIGABRT");
    flame_sec_observe(&s, "init: Service 'keymaster-4-0-test' (pid 471) received SIGABRT");
    assert(s.endings[1] == 1);
    s.starts[0] = ~0U;
    flame_sec_observe(&s, "init: starting service 'vendor.qseecomd'...");
    assert(s.starts[0] == ~0U);
    return 0;
}
