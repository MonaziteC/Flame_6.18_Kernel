#!/usr/bin/env python3
"""Check the graphics-only patch against the exact upstream Flame device tree."""
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

PIN = "938cd7d973142fa13514e3b763a2c1bb7267bbfd"
TRACKED = {"BoardConfig-common.mk", "device-common.mk", "init/init.hardware.rc",
           "manifest.xml", "vendor.prop"}
OLD_HAL = {"android.hardware.graphics.allocator", "android.hardware.graphics.mapper",
           "android.hardware.graphics.composer", "vendor.qti.hardware.display.allocator",
           "vendor.qti.hardware.display.mapper", "vendor.display.config"}
OLD_START = ("    start vendor.hwcomposer-2-4\n",
             "    start vendor.qti.hardware.display.allocator\n")


def need(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    device = Path(sys.argv[1]).resolve(strict=True)
    patch = Path(__file__).with_name("0003-flame-source-product.patch").resolve(strict=True)

    def git(*args):
        return subprocess.check_output(["git", "-C", str(device), *args], text=True)

    need(git("rev-parse", "HEAD").strip() == PIN, "not the pinned Flame device tree")
    need(set(git("diff", "--name-only", "HEAD").splitlines()) == TRACKED,
         "unexpected tracked edits (may include policy/boot/security configuration)")
    need(git("ls-files", "--others", "--exclude-standard").splitlines() ==
         ["flame-v18-graphics.mk"], "unexpected new files in the device tree")
    subprocess.run(["git", "-C", str(device), "apply", "--reverse", "--check", str(patch)],
                   check=True)

    before = ET.fromstring(git("show", "HEAD:manifest.xml"))
    after = ET.parse(device / "manifest.xml").getroot()
    before_names = [n.findtext("name") for n in before.findall("hal")]
    need(OLD_HAL <= set(before_names), "pinned HAL list mismatch")
    for hal in list(before):
        if hal.tag == "hal" and hal.findtext("name") in OLD_HAL:
            need(hal.get("format") == "hidl", "refusing to remove a new-style HAL")
            before.remove(hal)

    def shape(node):
        return (node.tag, sorted(node.attrib.items()), (node.text or "").strip(),
                [shape(x) for x in node])

    need(shape(before) == shape(after), "non-graphics VINTF content changed")
    init_before = git("show", "HEAD:init/init.hardware.rc")
    for line in OLD_START:
        need(init_before.count(line) == 1, "legacy init stanza mismatch")
        init_before = init_before.replace(line, "")
    need(init_before == (device / "init/init.hardware.rc").read_text(),
         "changed something besides the two legacy display start commands")
    original_board = git("show", "HEAD:BoardConfig-common.mk")
    need((device / "BoardConfig-common.mk").read_text().startswith(original_board),
         "AVB, board, policy or kernel baseline changed")
    need("$(LOCAL_DIR)/custom_flame.mk" in (device / "AndroidProducts.mk").read_text(),
         "the real custom_flame product target is missing")
    print("PASS: exact Flame graphics product patch, other HALs and boot/security settings unchanged")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} <patched pinned device/google/coral>")
    main()
