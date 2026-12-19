#!/usr/bin/env python3
"""Prepare selected PixelOS source inputs and an independent HAL staging directory.
Never apply the source manifest or vendor.prop directly to an installed image.
"""
import argparse
import hashlib
import shutil
import subprocess
import re
from pathlib import Path
import xml.etree.ElementTree as ET

# its-hecker/pixelos_android_device_google_coral @938cd7d973142fa13514e3b763a2c1bb7267bbfd
pins = {
    "init/init.hardware.rc": "28f2730f73dc660513e2d50297992df7883d0c3901c9522251cc2b28dbe9c7b4",
    "manifest.xml": "2dfac7738eac959aba6f6515a23f8d01c22ba1efe4990efb3a75096da55c2876",
    "vendor.prop": "447f8b8d947a80251a09b07a87372172ec0313a267849598545ecabc460717c3",
}

def read(root, key):
    data = (root / key).read_text().rstrip() + "\n"
    if hashlib.sha256(data.encode()).hexdigest() != pins[key]:
        raise ValueError("unexpected Flame input " + key)
    return data

def gpu_stage(gpu, out):
    lib = out/"stage/vendor/lib64"
    (lib/"egl").mkdir()
    (lib/"dri").mkdir()
    dependencies = set()
    for src, dest in {
        "libEGL.so":"egl/libEGL_mesa.so",
        "libGLESv1_CM.so":"egl/libGLESv1_CM_mesa.so",
        "libGLESv2.so":"egl/libGLESv2_mesa.so",
        "libgallium_dri.so":"libgallium_dri.so",
        "libvulkan_freedreno.so":"hw/vulkan.freedreno.so",
    }.items():
        path = lib/dest
        shutil.copyfile(gpu/src,path)
        if path.name != src:
            subprocess.run(["patchelf","--page-size","16384","--set-soname",path.name,path],check=True)
        elf = subprocess.check_output(["readelf","-Whld",path],text=True)
        if "AArch64" not in elf or "SONAME" not in elf or "["+path.name+"]" not in elf:
            raise ValueError(dest)
        if any(k in elf for k in ("RPATH","RUNPATH","TEXTREL")):
            raise ValueError(dest)
        for line in elf.splitlines():
            cols=line.split()
            if cols and cols[0]=="LOAD":
                if int(cols[-1],16)<16384 or (int(cols[2],16)-int(cols[1],16))%16384:
                    raise ValueError("ELF alignment: "+dest)
        dependencies.update(re.findall(r"NEEDED.*?\[([^]]+)\]",elf))
    (lib/"dri/msm_dri.so").symlink_to("../libgallium_dri.so")
    (out/"gpu-required-platform-libs.txt").write_text("\n".join(sorted(dependencies-{"libgallium_dri.so"}))+"\n")

def assemble(device, hal, gpu, out):
    for folder in (hal,gpu):
        subprocess.run(["sha256sum","-c","SHA256SUMS"],check=True,cwd=folder)
    rc = read(device, "init/init.hardware.rc")
    manifest = read(device, "manifest.xml")
    props = read(device, "vendor.prop")
    vendor = hal / "stage/vendor"
    for f in ("bin/hw/flame-allocator", "bin/hw/flame-composer", "lib64/hw/mapper.flame-test.so"):
        with (vendor/f).open("rb") as stream:
            header=stream.read(20)
        if header[:6]!=b"\x7fELF\x02\x01" or header[18:20]!=b"\xb7\x00":
            raise ValueError(f)
    fragment = ET.parse(vendor/"etc/vintf/manifest/flame-display.xml")
    services = (vendor/"etc/init/flame-display.rc").read_text()
    expected = {"android.hardware.graphics.allocator":"3","android.hardware.graphics.composer3":"5"}
    if {h.findtext("name"):h.findtext("version") for h in fragment.findall("hal")} != expected:
        raise ValueError("wrong graphics interfaces")
    for h in fragment.findall("hal"):
        if "interface aidl "+h.findtext("name")+"."+h.findtext("fqname") not in services:
            raise ValueError("init interface mismatch")
    start = rc.index("    wait_for_prop vendor.display.native_display_primaries_ready")
    rc = rc[:start] + rc[rc.index("    # Permission for hwcomposer", start):]
    rc = rc.replace("    start vendor.hwcomposer-2-4\n    start vendor.qti.hardware.display.allocator\n","")
    rc = rc.replace("    start surfaceflinger\n",
                    "    start vendor.flame-allocator\n    start vendor.flame-composer\n    start surfaceflinger\n")
    rc = rc[:rc.index("on property:init.svc.vendor.hwcomposer-2-4=stopped")] + rc[rc.index("service insmod_sh "):]
    if "vendor.hwcomposer-2-4" in rc or "exec_start wait_for_strongbox" not in rc:
        raise ValueError("unexpected service order")
    # Preserve other HALs, including Keymaster. Install the AIDL fragment separately.
    original = ET.fromstring(manifest)
    remove = {"android.hardware.graphics.allocator","android.hardware.graphics.composer",
              "android.hardware.graphics.mapper","vendor.qti.hardware.display.allocator",
              "vendor.qti.hardware.display.mapper","vendor.display.config"}
    for node in original.findall("hal"):
        if node.findtext("name") in remove:
            remove.remove(node.findtext("name"))
            original.remove(node)
    if remove:
        raise ValueError(remove)
    manifest = manifest[:manifest.index("    <!-- display -->")] + manifest[manifest.index('    <hal format="hidl">',manifest.index("<name>vendor.display.config</name>")):]
    if [ET.tostring(h).strip() for h in original] != [ET.tostring(h).strip() for h in ET.fromstring(manifest)]:
        raise ValueError("unrelated manifest change")
    drop = ("ro.hardware.gralloc=", "ro.hardware.egl=", "ro.hardware.vulkan=", "ro.hardware.hwcomposer=")
    props = "\n".join(line for line in props.splitlines() if not line.startswith(drop))+"\n"
    for key in ("has_HDR_display","has_wide_color_display","protected_contents","support_kernel_idle_timer"):
        props = props.replace("ro.surface_flinger."+key+"=true","ro.surface_flinger."+key+"=false")
    props += (hal/"stage/product.properties").read_text()
    out.mkdir()
    shutil.copytree(hal/"stage",out/"stage")
    gpu_stage(gpu,out)
    for f in ("flame-allocator","flame-composer"):
        (out/"stage/vendor/bin/hw"/f).chmod(0o755)
    (out/"device/init").mkdir(parents=True)
    (out/"device/init/init.hardware.rc").write_text(rc)
    (out/"device/manifest.xml").write_text(manifest)
    (out/"device/vendor.prop").write_text(props)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("device","hal","gpu","out"):
        parser.add_argument(name,type=Path)
    assemble(**vars(parser.parse_args()))
