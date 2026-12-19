#include "snapshot.h"

#include <cassert>

int main() {
    FlameHidlSnapshot s;
    assert(!s.manager && !s.km40_default && !s.km41_strongbox);
    s.add("android.hidl.manager@1.0::IServiceManager/default");
    s.add("android.hardware.keymaster@4.0::IKeymasterDevice/strongbox");
    s.add("android.hardware.keymaster@4.1::IKeymasterDevice/default");
    s.add("android.hardware.keymaster@4.0::IKeymasterDevice/default-other");
    assert(s.manager && !s.km40_default && !s.km41_strongbox);
    s.add("android.hardware.keymaster@4.0::IKeymasterDevice/default");
    assert(s.km40_default && !s.km41_strongbox);
    s.add("android.hardware.keymaster@4.1::IKeymasterDevice/strongbox");
    assert(s.km40_default && s.km41_strongbox);
}
