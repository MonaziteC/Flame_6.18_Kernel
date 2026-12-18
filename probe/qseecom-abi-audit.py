#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare public QSEECom transfer/listener headers and source. Never open a device."""
import argparse
import re
import shlex
import struct
import subprocess
import tempfile
from pathlib import Path

# Listener and trusted-application transport ABI only. These are not commands
# issued to hardware. The C compiler checks the encoded size and field layout.
REQUESTS = (
    "REGISTER_LISTENER_REQ", "UNREGISTER_LISTENER_REQ", "RECEIVE_REQ",
    "SEND_RESP_REQ", "SEND_MODFD_RESP", "SEND_MODFD_RESP_64",
    "LOAD_APP_REQ", "UNLOAD_APP_REQ", "APP_LOADED_QUERY_REQ",
    "SET_MEM_PARAM_REQ", "GET_QSEOS_VERSION_REQ", "SEND_CMD_REQ",
    "SEND_MODFD_CMD_REQ", "SEND_MODFD_CMD_64_REQ",
)
STRUCTS = {
    "register_listener_req": "listener_id ifd_data_fd virt_sb_base sb_size",
    "send_modfd_listener_resp": "resp_buf_ptr resp_len ifd_data",
    "load_img_req": "mdt_len img_len ifd_data_fd img_name app_arch app_id",
    "qseos_app_load_query": "app_name app_id app_arch",
    "set_sb_mem_param_req": "ifd_data_fd virt_sb_base sb_len",
    "qseos_version_req": "qseos_version",
    "send_cmd_req": "cmd_req_buf cmd_req_len resp_buf resp_len",
    "send_modfd_cmd_req": "cmd_req_buf cmd_req_len resp_buf resp_len ifd_data",
    "ion_fd_info": "fd cmd_buf_offset",
}
# Linux UAPI scalar widths (same for AArch64 and AArch32); ioctl encoding is
# taken directly from the toolchain's asm-generic subheader. No target libc.
SCALAR_TYPES = """#include <stdint.h>
typedef __UINT8_TYPE__ __u8;
typedef __INT8_TYPE__ __s8;
typedef __UINT16_TYPE__ __u16;
typedef __INT16_TYPE__ __s16;
typedef __UINT32_TYPE__ __u32;
typedef __INT32_TYPE__ __s32;
typedef __UINT64_TYPE__ __u64;
typedef __INT64_TYPE__ __s64;
"""
HEADERS = ("linux/ion.h", "linux/msm_ion.h", "soc/qcom/qseecom_scm.h",
           "soc/qcom/qseecomi.h", "linux/qtee_shmbridge.h", "linux/mem-buf.h")


def evaluate(header, cc, readelf):
    names = [f"QSEECOM_IOCTL_{s}" for s in REQUESTS]
    expressions = names.copy()
    for suffix, fields in STRUCTS.items():
        name = f"qseecom_{suffix}"
        names += [f"{name} size", f"{name} alignment"]
        expressions += [f"sizeof(struct {name})", f"_Alignof(struct {name})"]
        for field in fields.split():
            names += [f"{name}.{field} offset", f"{name}.{field} size"]
            expressions += [f"__builtin_offsetof(struct {name}, {field})",
                            f"sizeof(((struct {name} *)0)->{field})"]
    with tempfile.TemporaryDirectory() as d:
        directory = Path(d)
        (directory / "linux").mkdir()
        (directory / "linux/types.h").write_text(SCALAR_TYPES)
        (directory / "linux/ioctl.h").write_text("#include <asm-generic/ioctl.h>\n")
        source = ('#include ' + str('"' + header.resolve().as_posix() + '"') + '\n'
                  + '__attribute__((section(".qsee_abi"),used))\n'
                  + 'const unsigned int entries[] = {\n'
                  + ',\n'.join(expressions) + '\n};\n')
        obj = directory / "abi.o"
        subprocess.run(shlex.split(cc) + ["-ffreestanding", "-std=gnu11", "-Werror",
                       "-I", d, "-x", "c", "-", "-c", "-o", str(obj)], input=source,
                       text=True, check=True)
        info = subprocess.check_output(shlex.split(readelf) + ["-h", "-x", ".qsee_abi",
                                       str(obj)], text=True)
        match = re.search(r'Machine:\s*(.+)', info)
        assert match
        endian = "<" if "little endian" in info else ">"
        rows = re.findall(r'^\s+0x[0-9a-f]+\s+((?:[0-9a-f]{8}(?:\s+|$)){1,4})',
                          info, flags=re.M)
        values = struct.unpack(endian + str(len(names)) + "I", bytes.fromhex("".join(rows)))
        return match[1].strip(), dict(zip(names, values))


def dtb_has_qseecom(path):
    # FDT header followed by tokens. Check the actual compiled board rather
    # than an unused declaration in an include or a reserved memory block.
    buf = path.read_bytes()
    magic, total, off_dt, off_str, _, version, _, _, str_len, dt_len = struct.unpack_from(
        ">10I", buf)
    if magic != 0xD00DFEED or version < 17 or total > len(buf) or (
        max(off_dt + dt_len, off_str + str_len) > total
    ):
        raise ValueError(f"invalid flattened device tree: {path}")
    tokens = buf[off_dt:off_dt + dt_len]
    names = buf[off_str:off_str + str_len]
    stack = []
    while tokens:
        tag, = struct.unpack_from(">I", tokens)
        tokens = tokens[4:]
        if tag == 1:
            end = tokens.index(0)
            tokens = tokens[(end + 4) & ~3:]
            stack.append({})
        elif tag == 2:
            node = stack.pop()
            enabled = all(parent.get(b"status", b"okay") in (b"ok", b"okay")
                          for parent in [*stack, node])
            if enabled and b"qcom,qseecom" in node.get(b"compatible", b"").split(b"\0"):
                return True
        elif tag == 3:
            count, name = struct.unpack_from(">II", tokens)
            name = names[name:names.index(0, name)]
            if name in (b"status", b"compatible"):
                stack[-1][name] = tokens[8:8+count].rstrip(b"\0")
            tokens = tokens[8 + ((count + 3) & ~3):]
        elif tag == 9:
            return False
        elif tag != 4:
            break
    raise ValueError(f"malformed FDT token stream: {path}")


def driver_checks(driver, kernel, symvers, dtb, expect_compat):
    source = driver.read_text()
    failures = []
    for label, regex in (
        ("qseecom character device", r"\bQSEECOM_DEV\s+\"qseecom\"|\.name\s*=\s*\"qseecom\""),
        ("unlocked ioctl dispatcher", r"\.unlocked_ioctl\s*="),
        ("listener registration dispatch", r"case\s+QSEECOM_IOCTL_REGISTER_LISTENER_REQ\s*:"),
        ("board match", r"\.compatible\s*=\s*\"qcom,qseecom\""),
    ):
        if not re.search(regex, source):
            failures.append(f"driver: missing source evidence for {label}")
    if expect_compat and not re.search(r"\.compat_ioctl\s*=", source):
        failures.append("driver: no compat_ioctl despite enabled AArch32 compatibility")
    if kernel:
        for path in HEADERS:
            include_pattern = r'^\s*#\s*include\s*[<"]' + re.escape(path) + r'[>"]'
            if re.search(include_pattern, source, re.M) and not (kernel / "include" / path).is_file():
                failures.append(f"kernel: candidate includes unavailable {path}")
        if "qcom_scm_qseecom_call(" in source and not any(
            re.search(r"EXPORT_SYMBOL(?:_GPL|_NS_GPL|_NS)?\(qcom_scm_qseecom_call\b",
                      p.read_text())
            for p in (kernel / "drivers/firmware/qcom").glob("*.c")
        ):
            failures.append("kernel: Qualcomm downstream qcom_scm_qseecom_call is not exported")
    if symvers:
        exported = {line.split()[1] for line in symvers.read_text().splitlines()
                    if len(line.split()) >= 4}
        references = set(re.findall(
            r"\b((?:qtee_shmbridge_|mem_buf_dma_buf_|dma_heap_)[a-z0-9_]+|"
            r"qcom_scm_qseecom_call|ion_alloc|msm_ion_alloc)\s*\(", source))
        for name in sorted(references - exported):
            failures.append(f"kernel: Module.symvers lacks candidate reference {name}")
    if dtb and not dtb_has_qseecom(dtb):
        failures.append("device tree: no enabled qcom,qseecom node in target DTB")
    return failures


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--legacy", type=Path, required=True, help="Pixel 4 downstream qseecom.h")
    p.add_argument("--candidate", type=Path, required=True, help="candidate qseecom.h or qseecom_api.h")
    p.add_argument("--cc64", default="aarch64-linux-gnu-gcc")
    p.add_argument("--cc32", default="arm-linux-gnueabihf-gcc")
    p.add_argument("--readelf", default="readelf")
    p.add_argument("--allow-non-arm", action="store_true",
                   help="host width smoke test only, never counts as an ARM validation")
    p.add_argument("--driver", type=Path, help="candidate qseecom.c")
    p.add_argument("--kernel", type=Path, help="target kernel tree for candidate dependency checks")
    p.add_argument("--symvers", type=Path, help="exact target Module.symvers for provider exports")
    p.add_argument("--dtb", type=Path, help="target compiled DTB for driver matching")
    p.add_argument("--config", type=Path, help="target .config to detect AArch32 requirement")
    a = p.parse_args()
    failures = []
    for tag, cc, expected in (("ARM64", a.cc64, "AArch64"), ("ARM32", a.cc32, "ARM")):
        m1, baseline = evaluate(a.legacy, cc, a.readelf)
        m2, candidate = evaluate(a.candidate, cc, a.readelf)
        if (m1, m2) != (expected, expected) and not a.allow_non_arm:
            p.error(f"{tag} compiler emitted {m1}/{m2}, expected {expected}")
        differences = [name for name in baseline if baseline[name] != candidate[name]]
        print(f"{tag} ({m1}/{m2}): {len(baseline) - len(differences)}/{len(baseline)} ABI checks match")
        failures.extend(f"{tag}: {name} differs" for name in differences)
    if a.driver:
        compat = not a.config or bool(re.search(r"^CONFIG_COMPAT=y$", a.config.read_text(), re.M))
        failures.extend(driver_checks(a.driver, a.kernel, a.symvers, a.dtb, compat))
    elif a.kernel or a.symvers or a.dtb or a.config:
        p.error("--kernel, --symvers, --dtb and --config require --driver")
    for item in failures:
        print(f"BLOCKED: {item}")
    if not failures:
        print("Checked source-level contracts only; no proof of kernel build or hardware readiness.")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
