// SPDX-License-Identifier: GPL-2.0-only
// The guest already owns the KMS master and established the mode.
#include "../gbm-independent/kms.c"
int check_scanout(int dst,int red,int blue,unsigned pitch,int acquire) {
    card=dst;
    if(checked_name(card,"simpledrm") || select_pipe(card,&s) ||
       s.format!=DRM_FORMAT_ABGR8888) return -1;
    int f=flame_present(red,pitch,acquire);
    if(f<0 || fence_done(f))return -1;
    int next=flame_present(blue,pitch,f);
    close(f);
    if(next<0 || fence_done(next))return -1;
    close(next);
    return 0;
}
