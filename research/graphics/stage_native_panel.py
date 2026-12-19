#!/usr/bin/env python3
"""Stage the matching Flame panel for an isolated, compile-only Kbuild trial."""
import argparse
import hashlib
import re
from pathlib import Path

ACK = "3dd93d5f1d922d5aa97103f2322c46b724c62e17"
PANEL = "panel-lg-nt37280-lh568wf3-ed01"
PANEL_SHA = "6f21194bc5439ea6e32c1f74c238237201733e5c75c7579c53a01cb60d228062"
COMPAT = "lg,nt37280-lh568wf3-ed01"
CONFIGS = ("DRM_MSM_KMS", "DRM_MSM_DPU", "DRM_MSM_DSI",
           "DRM_MIPI_DSI", "DRM_DISPLAY_DSC_HELPER", "DRM_DISPLAY_HELPER",
           "DRM_PANEL", "BACKLIGHT_CLASS_DEVICE", "GPIOLIB", "OF", "REGULATOR")
INLINE_OR_MACRO = {"mipi_dsi_dcs_write_seq_multi", "mipi_dsi_msleep",
                   "mipi_dsi_get_drvdata", "mipi_dsi_set_drvdata"}


def stage(source, artifact_dir, dsi_header, destination):
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != PANEL_SHA:
        raise ValueError("the panel input is not the exact reviewed upstream source")
    if (artifact_dir / "ACK_SHA").read_text().strip() != ACK:
        raise ValueError("wrong pinned kernel artifact")
    config = set((artifact_dir / "flame.config").read_text().splitlines())
    bad = [k for k in CONFIGS if f"CONFIG_{k}=y" not in config]
    if bad:
        raise ValueError("missing built-in dependencies: " + ", ".join(bad))
    code = data.decode()
    if f'"{COMPAT}"' not in code:
        raise ValueError("source does not advertise the exact Flame panel")
    calls = set(re.findall(r"\b((?:mipi_dsi_|drm_(?:panel|mode|dsc)_|devm_regulator_)[a-z0-9_]+)\s*\(", code))
    header = dsi_header.read_text()
    for func in sorted(calls & INLINE_OR_MACRO):
        if not re.search(r"^(?:#define |static inline [^\n]*)"+func+r"\(", header, re.M):
            raise ValueError("missing inline/macro API " + func)
    symbols = {parts[1] for line in (artifact_dir / "Module.symvers").read_text().splitlines()
               if len(parts := line.split()) >= 4}
    missing = sorted(calls - INLINE_OR_MACRO - symbols)
    if missing:
        raise ValueError("missing exported APIs: " + ", ".join(missing))
    destination.mkdir(parents=True, exist_ok=False)
    # The already-GPL-2.0-only source uses an unrecognized uppercase V.
    # Correct its module tag to the kernel's canonical string; do not
    # alter the source's license, panel callbacks or access policies.
    license_tag = b'MODULE_LICENSE("GPL V2");'
    if data.count(license_tag) != 1 or b"SPDX-License-Identifier: GPL-2.0-only" not in data:
        raise ValueError("unexpected source license metadata")
    (destination / (PANEL + ".c")).write_bytes(
        data.replace(license_tag, b'MODULE_LICENSE("GPL v2");'))
    (destination / "Makefile").write_text(f"obj-m := {PANEL}.o\n")
    print(f"Staged {len(calls)} checked panel APIs for {ACK[:8]}; not compiled or tested on hardware.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("kernel_artifacts", type=Path)
    p.add_argument("ack_drm_mipi_dsi_h", type=Path)
    p.add_argument("new_stage_directory", type=Path)
    a = p.parse_args()
    stage(a.source, a.kernel_artifacts, a.ack_drm_mipi_dsi_h, a.new_stage_directory)


if __name__ == "__main__":
    main()
