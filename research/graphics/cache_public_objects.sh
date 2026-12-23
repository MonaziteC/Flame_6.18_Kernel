#!/usr/bin/env bash
# Preserve only immutable, public AOSP Git object data for Repo --reference.
# Never preserve credentials/config from the source checkout, user data,
# proprietary vendor files, built images, or the whole worktree.
set -euo pipefail
: "${RUNNER_TEMP:?}"
: "${CACHE_ALLOWANCE_BYTES:?}"
: "${GITHUB_OUTPUT:?}"
top="$RUNNER_TEMP/flame-selective-tree"
cache="$RUNNER_TEMP/flame-public-git-cache"
mkdir -p "$cache"
# Cap raw cache payload even if repository settings allow paid overages.
budget="$CACHE_ALLOWANCE_BYTES"
(( budget > 7000000000 )) && budget=7000000000
used=0
selected=0
# Exact AOSP tag revisions measured in 51424082087; no floating source cache.
while read -r project expected; do
    [[ -d "$top/$project" ]] || continue
    [[ $(git -C "$top/$project" rev-parse HEAD) == "$expected" ]] || continue
    objectdir=$(git -C "$top/$project" rev-parse --path-format=absolute --git-path objects)
    objectdir=$(readlink -f "$objectdir")
    [[ -d "$objectdir" && ! -e "$objectdir/info/alternates" ]] || continue
    bytes=$(du -sb "$objectdir" | cut -f1)
    if (( used + bytes + 1048576 > budget )); then
        echo "Skip $project: object bytes=$bytes; remaining=$((budget-used))"
        continue
    fi
    dst="$cache/platform/$project.git"
    [[ ! -e "$dst" ]]
    git init --quiet --bare --template="" "$dst"
    # Hardlink only actual Git pack/loose object files into a fresh bare repo.
    # No remote settings, hooks, index, worktree, LFS or alternates are copied.
    shopt -s nullglob
    for obj in "$objectdir"/pack/*.pack "$objectdir"/pack/*.idx "$objectdir"/pack/*.rev; do
        [[ -f "$obj" && ! -L "$obj" ]] || exit 1
        ln "$obj" "$dst/objects/pack/"
    done
    for dir in "$objectdir"/[0-9a-f][0-9a-f]; do
        [[ -d "$dir" && ! -L "$dir" ]] || exit 1
        mkdir "$dst/objects/$(basename "$dir")"
        for obj in "$dir"/*; do
            [[ -f "$obj" && ! -L "$obj" ]] || exit 1
            ln "$obj" "$dst/objects/$(basename "$dir")/"
        done
    done
    shopt -u nullglob
    shallow=$(git -C "$top/$project" rev-parse --path-format=absolute --git-path shallow)
    if [[ -f "$shallow" ]]; then cp "$shallow" "$dst/shallow"; fi
    git --git-dir="$dst" cat-file -e "$expected^{commit}"
    git --git-dir="$dst" update-ref refs/heads/pinned "$expected"
    git --git-dir="$dst" fsck --connectivity-only --no-dangling
    used=$(du -sb "$cache" | cut -f1)
    (( used <= budget ))
    selected=$((selected+1))
    printf 'Cache reference %s %s; cumulative bytes=%s\n' "$project" "$expected" "$used"
done <<'PROJECTS'
prebuilts/clang/host/linux-x86 29182889399818f97baa65ea238c80e8117981eb
prebuilts/rust-toolchain/linux-x86 fa2b1777b1f5c0471bb54ad4026feb1f6e94ea70
prebuilts/sdk 0f07e8d60ab0aba46129e427101f96ba459a95c1
prebuilts/build-tools 9b6c8c6a2f582a9d7817fd8275c8014959c60cc4
prebuilts/jdk/jdk21 ef5bcc92586b839ae3dbacc154127092fa4002ec
prebuilts/go/linux-x86 05bc4bad6bdd9e5615c147c54e6f1a53bf04c375
PROJECTS
if (( selected > 0 )); then echo "ready=true" >> "$GITHUB_OUTPUT"; fi
