#pragma once

#include <string_view>

// Consume one complete hwservicemanager listing. Only these three exact names
// are relevant; the registry itself is never printed or persisted.
struct FlameHidlSnapshot {
    bool manager = false;
    bool km40_default = false;
    bool km41_strongbox = false;

    void add(std::string_view instance) {
        if (instance == "android.hidl.manager@1.0::IServiceManager/default") manager = true;
        if (instance == "android.hardware.keymaster@4.0::IKeymasterDevice/default") km40_default = true;
        if (instance == "android.hardware.keymaster@4.1::IKeymasterDevice/strongbox") km41_strongbox = true;
    }
};
