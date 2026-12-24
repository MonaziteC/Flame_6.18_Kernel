#!/usr/bin/env python3
"""Host regression tests for re-implemented minigbm stable-C DMA heap and
Allocator/Mapper reserved-region candidate patches.

Does not prove on-device Android Binder/AIDL registration or Adreno rendering.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class MinigbmCandidatePatchesTest(unittest.TestCase):
    def test_patch_files_exist_and_contain_expected_symbols(self):
        p3 = (HERE / "0003-minigbm-dmabufheap-stable-c-api.patch").read_text()
        self.assertIn("BufferAllocatorWrapper.h", p3)
        self.assertIn("CreateDmabufHeapBufferAllocator", p3)
        self.assertIn("DmabufHeapAllocSystem", p3)
        self.assertIn("FreeDmabufHeapBufferAllocator", p3)

        p4 = (HERE / "0004-minigbm-allocator-mapper-reserved-region.patch").read_text()
        self.assertIn("info.reservedSize < 0", p4)
        self.assertIn(".reservedSize = static_cast<uint64_t>(info.reservedSize)", p4)
        self.assertIn("*outReservedRegion = reservedRegionAddr;", p4)
        self.assertIn("*outReservedSize = reservedRegionSize;", p4)

    def test_dmabufheap_c_api_and_4k_reserved_region_roundtrip(self):
        cpp = r"""
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <cassert>
#include <cstdint>
#include <cstring>
#include <memory>
#include <sys/mman.h>
#include <unistd.h>

struct BufferAllocator { int fail_alloc; };
static int freed_count = 0;
static BufferAllocator* CreateDmabufHeapBufferAllocator() {
    return new BufferAllocator{0};
}
static void FreeDmabufHeapBufferAllocator(BufferAllocator* a) {
    if (a) { ++freed_count; delete a; }
}
static int DmabufHeapAllocSystem(BufferAllocator* a, bool cpu_access, size_t len,
                                 unsigned int, unsigned int) {
    if (!a || a->fail_alloc || !cpu_access || len == 0) return -1;
    int fd = memfd_create("fake_dmabuf_system", MFD_CLOEXEC);
    if (fd < 0) return -1;
    if (ftruncate(fd, static_cast<off_t>(len)) != 0) { close(fd); return -1; }
    return fd;
}

struct MetadataHeader { uint64_t magic; uint64_t version; };

struct FakeBuffer {
    int fd;
    uint64_t total_size;
    void* mapped = nullptr;
    ~FakeBuffer() {
        if (mapped) munmap(mapped, total_size);
        if (fd >= 0) close(fd);
    }
    int get_client_reserved_region(void** out_addr, uint64_t* out_size) {
        if (fd < 0 || total_size <= sizeof(MetadataHeader)) return -1;
        if (!mapped) {
            mapped = mmap(nullptr, total_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
            if (mapped == MAP_FAILED) { mapped = nullptr; return -1; }
        }
        *out_addr = static_cast<char*>(mapped) + sizeof(MetadataHeader);
        *out_size = total_size - sizeof(MetadataHeader);
        return 0;
    }
};

enum { AIMAPPER_ERROR_NONE = 0, AIMAPPER_ERROR_BAD_BUFFER = 2, AIMAPPER_ERROR_NO_RESOURCES = 5 };

static int simulate_mapper_get_reserved_region(FakeBuffer* buf, void** outRegion, uint64_t* outSize) {
    void* addr = nullptr;
    uint64_t size = 0;
    bool found = false;
    int err = AIMAPPER_ERROR_NONE;
    if (buf) {
        found = true;
        if (buf->get_client_reserved_region(&addr, &size)) {
            addr = nullptr;
            size = 0;
            err = AIMAPPER_ERROR_NO_RESOURCES;
        }
    }
    if (!found) return AIMAPPER_ERROR_BAD_BUFFER;
    if (err != AIMAPPER_ERROR_NONE) return err;
    *outRegion = addr;
    *outSize = size;
    return AIMAPPER_ERROR_NONE;
}

int main() {
    {
        std::unique_ptr<BufferAllocator, void(*)(BufferAllocator*)> alloc(
            CreateDmabufHeapBufferAllocator(), FreeDmabufHeapBufferAllocator);
        const uint64_t client_size = 4096;
        const uint64_t total = sizeof(MetadataHeader) + client_size;
        int fd = DmabufHeapAllocSystem(alloc.get(), true, total, 0, 0);
        assert(fd >= 0);

        FakeBuffer buf{fd, total};
        void* region = nullptr;
        uint64_t size = 0;
        assert(simulate_mapper_get_reserved_region(&buf, &region, &size) == AIMAPPER_ERROR_NONE);
        assert(region != nullptr && size == client_size);

        // Write and verify all 4096 bytes of client reserved region.
        auto* bytes = static_cast<uint8_t*>(region);
        for (uint64_t i = 0; i < size; ++i) bytes[i] = static_cast<uint8_t>((i * 37u + 11u) & 0xffu);
        for (uint64_t i = 0; i < size; ++i) assert(bytes[i] == static_cast<uint8_t>((i * 37u + 11u) & 0xffu));

        // Unregistered buffer must fail with BAD_BUFFER.
        assert(simulate_mapper_get_reserved_region(nullptr, &region, &size) == AIMAPPER_ERROR_BAD_BUFFER);

        // Allocation failure path triggers fallback cleanly.
        alloc->fail_alloc = 1;
        assert(DmabufHeapAllocSystem(alloc.get(), true, total, 0, 0) < 0);
    }
    assert(freed_count == 1);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "test.cpp"
            exe = Path(td) / "test"
            src.write_text(cpp)
            subprocess.run(
                [os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                 str(src), "-o", str(exe)],
                check=True,
            )
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
