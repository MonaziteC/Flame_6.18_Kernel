#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
clang=$(realpath "${1:?clang}")
lld=$(realpath -s "${2:?ld.lld}")
objcopy=$(realpath -s "${3:?llvm-objcopy}")
dt=$(realpath "${4:?compiled safe DTB}")
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"
# Offline fixture only, intentionally includes no driver logic.
cat >stubs.S <<'EOF'
.section .head.text,"ax",%progbits
.space 56
.ascii "ARM\x64"
.space 4
.text
.global ab_register, identify_store, pmic_result_show, ab_endpoint_probe, start_kernel
.type ab_register,%function
ab_register: ret
.size ab_register, .-ab_register
.type identify_store,%function
identify_store: ret
.size identify_store, .-identify_store
.type pmic_result_show,%function
pmic_result_show: ret
.size pmic_result_show, .-pmic_result_show
.type ab_endpoint_probe,%function
ab_endpoint_probe: ret
.size ab_endpoint_probe, .-ab_endpoint_probe
.type start_kernel,%function
start_kernel: ret
.size start_kernel, .-start_kernel
.section .rodata,"a",%progbits
.global linux_banner
.type linux_banner,%object
linux_banner: .asciz "Linux version 6.18.39-fixture (builder@fixture)"
.size linux_banner, .-linux_banner
EOF
cat >kernel.ld <<'EOF'
ENTRY(_text)
SECTIONS {
 /DISCARD/ : { *(.interp .dynamic .dynsym .dynstr .hash .gnu.hash) }
 . = 0xffffffc080000000;
 .head.text : { _text = .; *(.head.text) }
 .text : { _stext = .; *(.text); _etext = .; }
 .notes : { __start_notes = .; *(.note.gnu.build-id) __stop_notes = .; }
 .rodata : { *(.rodata) }
 _end = .;
}
EOF
"$clang" --target=aarch64-linux-gnu -c stubs.S -o fixture.o
for mode in exec reloc; do
  flags=()
  if [[ $mode == reloc ]]; then flags=(-shared -Bsymbolic -z notext --no-apply-dynamic-relocs); fi
  "$lld" "${flags[@]}" --build-id=sha1 -T kernel.ld fixture.o -o "$mode.elf"
  "$objcopy" -O binary -R .note -R .note.gnu.build-id -R .comment -S "$mode.elf" "$mode.Image"
  gzip -c "$mode.Image" > "$mode.Image.gz"
  python3 "$here/Check-Airbrush-AfterBoot.py" --make-id-pin "$mode.elf" "$mode.Image.gz" "$dt" 6.18.39-fixture >fixture.json
  grep -q '"driver_built_in": true' fixture.json
done
reject() {
  if python3 "$here/Check-Airbrush-AfterBoot.py" --make-id-pin "$1" "$2" "$dt" "${3:-6.18.39-fixture}" >/dev/null 2>&1; then
    echo "FAIL accepted $*"; exit 1
  fi
}
reject fixture.o exec.Image
reject reloc.elf exec.Image
reject reloc.elf reloc.Image wrong-release
# A valid ET_DYN ordinary DSO with coincidentally matching driver labels must fail.
"$lld" -shared --build-id=sha1 fixture.o -o ordinary.so
reject ordinary.so reloc.Image
# A made-up label advertised as a function fails when it has no function type.
grep -vE '^ *\.(type|size)' stubs.S > notfunctions.S
"$clang" --target=aarch64-linux-gnu -c notfunctions.S -o notfunctions.o
"$lld" -shared --build-id=sha1 -T kernel.ld notfunctions.o -o notfunctions.elf
reject notfunctions.elf reloc.Image
# An altered shipped code byte is rejected even if notes/header match.
cp reloc.Image altered.Image
python3 - <<'PY'
from pathlib import Path
p=Path("altered.Image"); b=bytearray(p.read_bytes()); b[64]^=1;p.write_bytes(b)
PY
reject reloc.elf altered.Image
echo 'PASS ET_EXEC + real-layout ET_DYN + Image binding; object, DSO, labels, wrong release and Image mismatches refused (offline only)'
