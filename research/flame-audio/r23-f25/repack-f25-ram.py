#!/usr/bin/env python3
"""Repack Flame R23-F25 2-stage U-Boot RAM boot kit from Image.gz."""
import argparse
import gzip
import hashlib
import os
import shutil
import struct
import tempfile
import zipfile


def align_up(n: int, page_size: int) -> int:
    return ((n + page_size - 1) // page_size) * page_size


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path: str, text: str) -> None:
    nl = "\r\n" if path.endswith(".cmd") else "\n"
    with open(path, "w", encoding="utf-8", newline=nl) as f:
        f.write(text)


def repack_boot_v2(boot_path: str, new_kernel: bytes) -> str:
    data = open(boot_path, "rb").read()
    assert data[:8] == b"ANDROID!", "Invalid boot magic"
    (
        kernel_size, kernel_addr,
        ramdisk_size, ramdisk_addr,
        second_size, second_addr,
        tags_addr, page_size,
        header_version, os_version,
    ) = struct.unpack_from("<10I", data, 8)
    assert header_version == 2, f"Expected boot header v2, got {header_version}"
    name = data[48:64]
    cmdline = data[64:576]
    extra_cmdline = data[608:1632]
    recovery_dtbo_size, _, header_size = struct.unpack_from("<IQI", data, 1632)
    dtb_size, dtb_addr = struct.unpack_from("<IQ", data, 1648)

    off = page_size + align_up(kernel_size, page_size)
    ramdisk = data[off:off + ramdisk_size]
    off += align_up(ramdisk_size, page_size)
    second = data[off:off + second_size]
    off += align_up(second_size, page_size)
    recovery_dtbo = data[off:off + recovery_dtbo_size]
    off += align_up(recovery_dtbo_size, page_size)
    dtb = data[off:off + dtb_size]

    dtb_sha = hashlib.sha256(dtb).hexdigest()
    assert dtb_size == 117767, f"Unexpected DTB size {dtb_size}"
    assert dtb_sha.startswith("4754302c"), f"Unexpected DTB sha256 {dtb_sha}"

    h = hashlib.sha1()
    for blob, sz in (
        (new_kernel, len(new_kernel)),
        (ramdisk, len(ramdisk)),
        (second, len(second)),
        (recovery_dtbo, len(recovery_dtbo)),
        (dtb, len(dtb)),
    ):
        h.update(blob)
        h.update(struct.pack("<I", sz))
    boot_id = h.digest() + b"\x00" * 12

    hdr = bytearray(page_size)
    hdr[0:8] = b"ANDROID!"
    struct.pack_into(
        "<10I", hdr, 8,
        len(new_kernel), kernel_addr,
        len(ramdisk), ramdisk_addr,
        len(second), second_addr,
        tags_addr, page_size,
        2, os_version,
    )
    hdr[48:64] = name
    hdr[64:576] = cmdline
    hdr[576:608] = boot_id
    hdr[608:1632] = extra_cmdline
    rec_off = 0 if not recovery_dtbo else (
        page_size + align_up(len(new_kernel), page_size)
        + align_up(len(ramdisk), page_size)
        + align_up(len(second), page_size)
    )
    struct.pack_into("<IQI", hdr, 1632, len(recovery_dtbo), rec_off, header_size)
    struct.pack_into("<IQ", hdr, 1648, len(dtb), dtb_addr)

    out = bytearray(hdr)
    for blob in (new_kernel, ramdisk, second, recovery_dtbo, dtb):
        if blob:
            out.extend(blob)
            pad = align_up(len(blob), page_size) - len(blob)
            if pad:
                out.extend(b"\x00" * pad)

    with open(boot_path, "wb") as f:
        f.write(out)
    return dtb_sha


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-kit", required=True, help="Existing 2-stage U-Boot kit dir")
    ap.add_argument("--kernel-gz", required=True, help="Path to built Image.gz")
    ap.add_argument("--out-zip", required=True, help="Output RAM zip path")
    args = ap.parse_args()

    new_kernel = open(args.kernel_gz, "rb").read()
    assert new_kernel[:2] == b"\x1f\x8b", "Image.gz must be gzip-compressed"
    decomp = gzip.decompress(new_kernel)
    assert b"6.18.39-4k-g3dd93d5f1d92-dirty" in decomp, "Unexpected vermagic"

    with tempfile.TemporaryDirectory() as stage:
        kit_dst = os.path.join(stage, "kit")
        shutil.copytree(os.path.join(args.base_kit, "kit"), kit_dst)
        repack_boot_v2(os.path.join(kit_dst, "2-ram.img"), new_kernel)

        write_text(
            os.path.join(stage, "01-Boot-F25.cmd"),
            "@echo off\n"
            "setlocal\n"
            "cd /d \"%~dp0\"\n"
            "set \"ANDROID_SERIAL=\"\n"
            "set \"PATH=%~dp0platform-tools;%~dp0kit;%~dp0;%PATH%\"\n"
            "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"%~dp0kit\\Probe.ps1\" -Boot\n"
            "set \"RC=%ERRORLEVEL%\"\n"
            "if not \"%RC%\"==\"0\" pause\n"
            "exit /b %RC%\n",
        )

        kit_files = sorted(f for f in os.listdir(kit_dst) if f != "SHA256SUMS")
        write_text(
            os.path.join(kit_dst, "SHA256SUMS"),
            "\n".join(f"{sha256_file(os.path.join(kit_dst, f))}  {f}" for f in kit_files) + "\n",
        )

        root_entries = []
        for root, dirs, files in os.walk(stage):
            dirs.sort()
            for f in sorted(files):
                rel = os.path.relpath(os.path.join(root, f), stage).replace("\\", "/")
                if rel != "SHA256SUMS":
                    root_entries.append((rel, sha256_file(os.path.join(root, f))))
        root_entries.sort()
        write_text(
            os.path.join(stage, "SHA256SUMS"),
            "\n".join(f"{h}  {rel}" for rel, h in root_entries) + "\n",
        )

        with zipfile.ZipFile(args.out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for root, dirs, files in os.walk(stage):
                dirs.sort()
                for f in sorted(files):
                    full = os.path.join(root, f)
                    zf.write(full, os.path.relpath(full, stage).replace("\\", "/"))

    print(f"Repacked {args.out_zip} ({os.path.getsize(args.out_zip):,} bytes, sha256={sha256_file(args.out_zip)})")


if __name__ == "__main__":
    main()
