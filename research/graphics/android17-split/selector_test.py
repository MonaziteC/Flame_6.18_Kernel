#!/usr/bin/env python3
"""Run actual patched selector and name/capability check with test fd shims."""
from pathlib import Path
import sys

src = Path(sys.argv[1]) / "drm"
resource = (src / "ResourceManager.cpp").read_text()
device = (src / "DrmDevice.cpp").read_text()
selector = resource[resource.index("  // A path, a trailing-percent wildcard,"):
                    resource.index("  // Ensure that Backends")]
kms = device[device.index("auto DrmDevice::IsKMSDev"):
             device.index("auto DrmDevice::GetConnectors()")]
print(r'''
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <memory>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>
#include <sys/stat.h>
#include <vector>

constexpr int O_RDWR = 0, O_CLOEXEC = 0;
static bool card0 = true, card11 = false, card3 = true;
static unsigned errors, versions, mode_queries;
static void ALOGE(const char *, ...) { ++errors; }
static int open(const char *p, int) {
  const std::string_view path(p);
  if (card0 && path == "/dev/dri/card0") return 1;
  if (path == "/dev/dri/card1") return 2;
  if (card3 && path == "/dev/dri/card3") return 4;
  if (card11 && path == "/dev/dri/card11") return 12;
  if (path == "/dev/dri/card63") return 64;
  return -1;
}
static bool FakeStat(const char *path, struct stat *) { return open(path, 0) < 0; }
static std::optional<int> MakeUniqueFd(int fd) {
  return fd >= 0 ? std::optional<int>(fd) : std::nullopt;
}
struct Version { const char *name; };
static Version *drmGetVersion(int fd) {
  ++versions;
  static Version msm { "msm" }, simple { "simpledrm" }, other { "simpledrmX" };
  if (fd == 1) return &msm;
  if (fd == 2 || fd == 4 || fd == 12) return &simple;
  if (fd == 64) return &other;
  return nullptr;
}
static void drmFreeVersion(Version *) {}
struct Mode { int count_crtcs, count_connectors, count_encoders; };
static const Mode *MakeDrmModeResUnique(int fd) {
  ++mode_queries;
  static Mode good { 1, 1, 1 }, no_encoder { 1, 1, 0 };
  if (fd == 4 || fd == 12 || fd == 64) return &good;
  if (fd == 2) return &no_encoder;
  return nullptr;
}
class ResourceManager;
class DrmDevice {
 public:
  static auto IsKMSDev(const char *, std::string_view) -> bool;
  static auto CreateInstance(const std::string &path, ResourceManager *,
                             uint32_t idx, std::string_view driver = {}) {
    return IsKMSDev(path.c_str(), driver) ? std::make_unique<uint32_t>(idx) : nullptr;
  }
};
class Properties {
 public:
  static inline std::string selection;
  static auto GetDevicePath() { return selection; }
};
class ResourceManager {
 public:
  std::vector<std::unique_ptr<uint32_t>> drms_;
  void Find();
};
''')
print(kms)
print("void ResourceManager::Find() {")
print(selector.replace("stat(path.str().c_str(), &buf)", "FakeStat(path.str().c_str(), &buf)"))
print(r'''}
int main() {
  const auto check = [](std::string selection, std::optional<unsigned> expected) {
    Properties::selection = std::move(selection);
    ResourceManager rm;
    rm.Find();
    assert(rm.drms_.size() == expected.has_value());
    if (expected) assert(*rm.drms_[0] == *expected);
  };
  check("driver:simpledrm", 0);
  assert(versions == 4 && mode_queries == 2 && errors == 0);
  check("driver:simpledrmX", 0);
  check("driver:msm", std::nullopt);
  check("driver:", std::nullopt);
  check("driver:unknown", std::nullopt);
  check("/dev/dri/card3", 0);
  check("/dev/dri/card%", std::nullopt);
  check("", std::nullopt);
  card0 = false;
  check("driver:simpledrm", 0);
  // Same primary display can move to another DRM minor after a cold boot.
  card3 = false;
  card11 = true;
  check("driver:simpledrm", 0);
  // Match two devices whose physical minors have identical low three bits.
  // GetPort encodes only the low three bits of the device array index.
  card3 = true;
  ResourceManager two;
  Properties::selection = "driver:simpledrm";
  two.Find();
  assert(two.drms_.size() == 2);
  assert(*two.drms_[0] == 0 && *two.drms_[1] == 1);
  puts("PASS: 11 composer selector cases, including minor migration and collision");
}
''')
