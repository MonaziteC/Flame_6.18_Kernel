#!/usr/bin/env bash
# Public, immutable AOSP Git reference objects only.
# No checkout, product/vendor content, credentials or build outputs are cached.
set -euo pipefail
: "${RUNNER_TEMP:?}"
: "${GITHUB_OUTPUT:?}"
top="$RUNNER_TEMP/flame-selective-tree"
cache="$RUNNER_TEMP/flame-public-git-cache"
logs="$RUNNER_TEMP/flame-selective-logs"
mkdir -p "$cache" "$logs"
select_project() {
    case "$1" in
      clang) project=prebuilts/clang/host/linux-x86; expected=29182889399818f97baa65ea238c80e8117981eb;;
      rust) project=prebuilts/rust-toolchain/linux-x86; expected=fa2b1777b1f5c0471bb54ad4026feb1f6e94ea70;;
      sdk) project=prebuilts/sdk; expected=0f07e8d60ab0aba46129e427101f96ba459a95c1;;
      *) exit 2;;
    esac
    dst="$cache/platform/$project.git"
}
check_reference() {
    test "$(git --git-dir="$dst" rev-parse refs/heads/pinned)" = "$expected"
    git --git-dir="$dst" cat-file -e "$expected^{commit}"
}
if [[ "${1:-}" == check ]]; then
    for id in clang rust sdk; do
        select_project "$id"
        if [[ -d "$dst" ]]; then
            check_reference
            echo "$id=true" >> "$GITHUB_OUTPUT"
            printf 'Verified public reference %s %s\n' "$id" "$expected"
        else
            echo "$id=false" >> "$GITHUB_OUTPUT"
        fi
    done
    exit 0
fi
[[ "${1:-}" == prepare ]]
select_project "${2:?Which public toolchain}"
if [[ -d "$dst" ]]; then
    check_reference
    echo 'Existing reference will be reused; no duplicate cache upload.'
    exit 0
fi
[[ -d "$top/$project" ]] || exit 0
[[ $(git -C "$top/$project" rev-parse HEAD) == "$expected" ]] || exit 1
# Query only official aggregate cache metadata. No cache save when quota
# cannot be verified; do not change repository limits or paid settings.
usage=$(gh api "repos/$GITHUB_REPOSITORY/actions/cache/usage" --jq '.active_caches_size_in_bytes' 2>/dev/null) || { echo 'Cache usage unavailable; skip save.'; exit 0; }
[[ "$usage" =~ ^[0-9]+$ ]] || exit 0
basefile="$logs/cache-initial-usage"
plannedfile="$logs/cache-planned-bytes"
[[ -f "$basefile" ]] || printf '%s\n' "$usage" > "$basefile"
[[ -f "$plannedfile" ]] || printf '0\n' > "$plannedfile"
baseline=$(cat "$basefile")
planned=$(cat "$plannedfile")
effective=$(( baseline+planned ))
(( usage > effective )) && effective="$usage"
budget=$((9000000000-effective))
maximum=$((7000000000-planned))
(( budget > maximum )) && budget="$maximum"
if (( budget < 1048576 )); then echo 'Free-budget reservation exhausted; skip save.'; exit 0; fi
objectdir=$(git -C "$top/$project" rev-parse --path-format=absolute --git-path objects)
objectdir=$(readlink -f "$objectdir")
[[ -d "$objectdir" && ! -e "$objectdir/info/alternates" ]] || { echo 'Object store already relies on a reference; skip duplicate save.'; exit 0; }
bytes=$(du -sb "$objectdir" | cut -f1)
if (( bytes + 1048576 > budget )); then
    echo "Skip $project: raw object bytes=$bytes; remaining=$budget"
    exit 0
fi
git init --quiet --bare --template="" "$dst"
# Hardlink only immutable pack and loose object files into a fresh bare
# reference repo. No source remote configuration, hooks, LFS or alternates.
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
actual=$(du -sb "$dst" | cut -f1)
(( actual <= budget ))
printf '%s\n' "$((planned+actual))" > "$plannedfile"
printf 'Public cache staged %s %s raw bytes=%s; cumulative newly reserved=%s\n' "$project" "$expected" "$actual" "$((planned+actual))"
echo ready=true >> "$GITHUB_OUTPUT"
