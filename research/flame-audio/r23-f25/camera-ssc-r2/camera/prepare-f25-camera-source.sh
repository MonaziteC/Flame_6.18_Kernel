#!/usr/bin/env bash
# Run once in an empty engineering tools directory with the 0006 patch and
# Build/Audit helper. REPO is an authorized checkout containing 0001..0005.
set -euo pipefail
W=$(cd "$(dirname "$0")" && pwd); cd "$W"
REPO=${REPO:?set REPO to Flame_6.18_Kernel checkout}
S="$REPO/research/camera-vendor"
for x in libcamera-0.5.2 deps-src py; do test ! -e "$x" || { echo "refusing to overwrite $x"; exit 2; }; done
mkdir -p deps-src/{boring,yaml}
fetch(){ curl --fail --location --retry 3 -o "$2" "$1"; printf '%s  %s\n' "$3" "$2" | sha256sum -c -; }
fetch https://codeload.github.com/libcamera-org/libcamera/tar.gz/refs/tags/v0.5.2 upstream.tar.gz cab2196b55487cfc27a1cbf0f83eb420194d280bb44cc6c88a1311ff154844d1
fetch https://codeload.github.com/yaml/libyaml/tar.gz/refs/tags/0.2.5 deps-src/yaml.tgz fa240dbf262be053f3898006d502d514936c818e422afdcf33921c63bed9bf2e
fetch https://android.googlesource.com/platform/external/boringssl/+archive/refs/tags/android-16.0.0_r1/src/include.tar.gz deps-src/boring.tar.gz e341b64b61f6e030521b2c313c72cd6537f39a65839771ee88c41cb8d8034bcb
tar xzf upstream.tar.gz; tar xzf deps-src/yaml.tgz -C deps-src/yaml --strip-components=1; tar xzf deps-src/boring.tar.gz -C deps-src/boring
series=("$S"/libcamera-experiment/000{1,2,3}-*.patch "$S"/libcamera-integrity-followup/0004-*.patch "$S"/libcamera-experiment/0005-*.patch "$W"/0006-*.patch)
expected=(ba4252dc80ae2b0597e87890bd736bf9ea568b12ddbe7c71c22e43350689aa27 f79d97f0e41849f0c2d5665d70f27c162baa62fdaeafc921423151551785995b f6549b81fc8d8e93672bd809d88e31443292c8e00b29b72609f0a65e26987dc8 604e1be8cdfb2814bf32c62ba140afbc0b7ce0a8fff34bdf973cc0148939df1a fc908f1d2bc78bd48dc09b550a500c124fcc5ea5ea29c65cf2e213889478fedb 7b73f827a22a4bd94400bae3cad568dd5d58db0b26bd661116da7b91c4ca4229)
if [ "${#series[@]}" != "${#expected[@]}" ]; then echo 'invalid patch series' >&2; exit 3; fi
for i in "${!series[@]}"; do
 p=$(realpath "${series[i]}"); printf '%s  %s\n' "${expected[i]}" "$p" | sha256sum -c -
 (cd libcamera-0.5.2; git apply --no-index --check "$p"; git apply --no-index "$p")
done
python3 -m pip install --disable-pip-version-check --target "$W/py" meson==1.7.2 Jinja2==3.1.6 ply==3.11 PyYAML==6.0.3 MarkupSafe==3.0.4
