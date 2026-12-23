// SPDX-License-Identifier: Apache-2.0
// CI only. Excluded from Android.bp. The fixture requires a CPU Vulkan device.
#include "vk_check.cpp"
#include <cstdio>
int main() {
    Check test;
    int rc=test.run();
    std::printf("CPU Vulkan 12-frame shader grid status %d\n",rc);
    return rc;
}
