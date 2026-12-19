#!/usr/bin/env python3
"""Host check of the pinned pixel operation reused by the candidate ACK patch.

This checks patch applicability and compiles the real pinned pixel functions;
it does not run the kernel KUnit, DRM ioctls, or prove DMA/scanout.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ACK = "3dd93d5f1d922d5aa97103f2322c46b724c62e17"
PATCH = Path(__file__).with_name("0001-simpledrm-accept-android-linear-abgr8888.patch")

def run():
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} /path/to/ACK-{ACK}")
    tree = Path(sys.argv[1])
    subprocess.run(["git","apply","--check",str(PATCH)], cwd=tree, check=True)
    source = (tree/"drivers/gpu/drm/drm_format_internal.h").read_text()
    functions = []
    for kind in ("xbgr", "abgr"):
        m = re.search(r"static inline u32 drm_pixel_xrgb8888_to_" + kind
                      + r"8888\(u32 pix\)\n\{.*?\n\}", source, re.S)
        if not m:
            raise ValueError(f"pinned converter {kind} not found")
        functions.append(m[0])
    code = "\n".join(["#include <stdint.h>", "#include <stdio.h>",
        "typedef uint32_t u32;", "#define GENMASK(h,l) ((UINT32_MAX << (l)) & (UINT32_MAX >> (31-(h))))",
        *functions, r"""
int main(void) {
    unsigned n=0;
    for (unsigned r=0;r<256;r++)
        for (unsigned b=0;b<256;b++)
            for (unsigned g=0;g<256;g+=17)
                for (unsigned a=0;a<256;a+=51) {
                    const u32 in=(a<<24)|(b<<16)|(g<<8)|r;
                    const u32 expected=(255u<<24)|(r<<16)|(g<<8)|b;
                    if (drm_pixel_xrgb8888_to_abgr8888(in)!=expected) return 1;
                    n++;
                }
    printf("Host %u pixel checks OK; not a KUnit/DRM runtime test\n", n);
    return 0;
}
"""])
    with tempfile.TemporaryDirectory() as directory:
        src = Path(directory)/"pixels.c"
        out = Path(directory)/"test"
        src.write_text(code)
        subprocess.run([os.environ.get("CC","cc"),"-O2","-std=c11","-Wall","-Wextra","-Werror",
                        str(src),"-o",str(out)],check=True)
        subprocess.run([str(out)],check=True)

if __name__ == "__main__":
    run()
