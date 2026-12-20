// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include "flame-ion.h"
int main(void)
{
    for (unsigned i=0;i<32;i++) {
        assert(flame_request_ok(1u<<i,0,4096)==(i==27));
        assert(flame_request_ok(1u<<i,1,4096)==(i==19));
        assert(!flame_request_ok(1u<<i,0x80000000u,4096));
    }
    assert(!flame_request_ok((1u<<19)|(1u<<27),0,4096));
    assert(!flame_request_ok(1u<<27,0,0));
    assert(!flame_request_ok(1u<<19,1,(16u<<20)+1));
    assert(!flame_request_ok(1u<<27,0,~0ULL));
    puts("FLAME_ION_REQUEST_POLICY_PASS");
}
