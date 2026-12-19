#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Dedicated, disposable PixelOS checkout. Never edits an unrelated checkout.
set -euo pipefail
profile=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ $# != 1 ]]; then echo "usage: bash $0 NEW_OR_RESUMABLE_DIRECTORY" >&2; exit 2; fi
mkdir -p -- "$1"
top=$(realpath -- "$1")
cd "$top"
python3 "$profile/check-host.py" "$top"
tag=flame-v18-f6569165
if [[ ! -f .flame-source-owner ]]; then
    if [[ -n $(find . -maxdepth 1 -mindepth 1 -print -quit) ]]; then
        echo 'Use a new, empty directory' >&2; exit 2
    fi
    printf '%s\n' "$tag" > .flame-source-owner
fi
[[ $(cat .flame-source-owner) == "$tag" ]]
export FLAME_JOBS=${FLAME_JOBS:-4}
[[ $FLAME_JOBS =~ ^[1-9][0-9]*$ ]]
mkdir -p .flame-logs
exec > >(tee -a ".flame-logs/build-$(date -u +%Y%m%dT%H%M%SZ).log") 2>&1
if [[ ! -f .flame-logs/synced ]]; then
    repo init -u https://github.com/PixelOS-AOSP/android_manifest.git \
        -b f6569165434bab2e0e5b342d043aa873f66515c4 \
        --manifest-upstream-branch refs/heads/seventeen --git-lfs --partial-clone
    mkdir -p .repo/local_manifests
    curl -fsSL --retry 3 https://raw.githubusercontent.com/its-hecker/pixelos-flame-local-manifest/78114cf3aa3dc9d6f39a1174780fda8a22f1e784/floral.xml -o .flame-logs/floral.xml
    [[ $(git hash-object .flame-logs/floral.xml) == 1240db9a08b99c39aed51f0d533775b266975b3b ]]
    cp .flame-logs/floral.xml .repo/local_manifests/10-floral.xml
    cp "$profile/40-flame-v18-graphics.xml" .repo/local_manifests/
    repo manifest -o .flame-logs/resolved.xml
    bash "$profile/flame-targets.sh" manifest "$top"
    repo sync -c -j"$FLAME_JOBS" --fail-fast --no-clone-bundle
    touch .flame-logs/synced
fi
bash "$profile/flame-targets.sh" apply "$top"
bash "$profile/flame-targets.sh" build "$top"
out=out-flame-v18-graphics
cp "$profile"/../000{1,2}-*.patch "$profile"/0003-*.patch "$out/"
(cd "$out"; sha256sum source-lock.xml 000*.patch > inputs.sha256
 find target/product/flame/vendor -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum > vendor-files.sha256)
echo 'Targeted graphics build only. A full product, VINTF, services and physical display still need verification.'
