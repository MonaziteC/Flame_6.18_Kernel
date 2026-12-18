#include <hidl/ServiceManagement.h>
#include <android/hidl/manager/1.0/IServiceManager.h>

#include <cstdio>

#include "snapshot.h"

int main() {
    const auto manager = android::hardware::defaultServiceManager();
    if (manager == nullptr) return 1;

    FlameHidlSnapshot snapshot;
    const auto result = manager->list([&snapshot](const auto& registered) {
        for (const auto& instance : registered) {
            snapshot.add(std::string_view(instance.c_str(), instance.size()));
        }
    });
    // AOSP can return an empty list on denial. Require the manager's own normal
    // registration before treating a missing Keymaster instance as absent.
    if (!result.isOk() || !snapshot.manager) return 1;
    std::printf("FLAMEKMLIST1 %d %d\n", snapshot.km40_default, snapshot.km41_strongbox);
    return 0;
}
