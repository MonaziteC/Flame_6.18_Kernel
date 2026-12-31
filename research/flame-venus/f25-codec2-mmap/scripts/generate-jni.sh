#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Exact public libchrome source e121fd...; use its own generator, never shim.
set -euo pipefail
C=$(realpath "$1"); G=$(realpath -m "$2"); mkdir -p "$G/jni"
for name in BuildInfo ContentUriUtils JavaExceptionReporter PathUtils SysUtils ThreadUtils; do
 PYTHONPATH="$C" python3 "$C/base/android/jni_generator/jni_generator.py" --includes=base/android/jni_generator/jni_generator_helper.h --ptr_type=long --output_dir="$G/jni" --input_file="$C/base/android/java/src/org/chromium/base/$name.java"
done
