#!/usr/bin/env bash
# Stage a single, unbooted tester candidate as draft assets. Never publish.
set -euo pipefail
umask 077
unset XZ_OPT XZ_DEFAULTS
export GH_HOST=github.com GH_PROMPT_DISABLED=1
repo=Staticballs/SENTINEL-OS
tag=v0.3.0-tester
image=sentinel-os-0.3.0-tester-arm64.img.xz
kit=$(cd -- "$(dirname -- "$0")/../sentinel-tester" && pwd -P)

fail() { printf 'Stopped: %s\n' "$*" >&2; exit 1; }
[[ $# == 2 ]] || fail "Usage: bash tools/stage-tester.sh IMAGE ORIGINAL_SHA256SUMS"
src=$1
[[ -f $src && -r $src && ! -L $src ]] || fail "Select a regular .img or .img.xz file."
[[ -f $2 && -r $2 ]] || fail "Missing original build checksum."
mapfile -t lines < "$2"
[[ ${#lines[@]} == 1 ]] || fail "Expected the builder's one-line SHA256SUMS."
expected=${lines[0]%% *}
[[ $expected =~ ^[a-f0-9]{64}$ && ${lines[0]%$'\r'} == "$expected  $image" ]] ||
    fail "Expected a SHA-256 for $image from the original build."
[[ -s $kit/TESTERS.txt ]] && grep -Fq "$image" "$kit/TESTERS.txt" ||
    fail 'Tester guide does not match the version.'
for cmd in gh xz sha256sum; do
    command -v "$cmd" >/dev/null || fail "Install $cmd first."
done

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
case $src in
    *.img.xz) cp -- "$src" "$tmp/$image" ;;
    *.img)
        echo 'Recreating the builder archive from the raw image. This may take several minutes.'
        xz -3 -T2 -c -- "$src" > "$tmp/$image"
        ;;
    *) fail 'Expected .img or .img.xz.' ;;
esac
cd "$tmp"
printf '%s  %s\n' "$expected" "$image" > SHA256SUMS
sha256sum --strict --status -c SHA256SUMS ||
    fail 'Archive differs from the build checksum. Use the original candidate .img.xz. Nothing uploaded.'
(( $(stat -c %s "$image") < 2147483648 )) || fail 'Archive exceeds the single-asset limit.'
xz -t -- "$image"
cp -- "$kit/TESTERS.txt" TESTERS.txt
echo 'Archive matches the original SHA-256 and passed the XZ test.'

# Do not replace existing release assets or change a published release.
if gh api "repos/$repo/releases?per_page=100" --paginate --jq '.[].tag_name' > releases; then
    if grep -Fxq "$tag" releases; then
        fail "Review the existing $tag release first. Nothing overwritten."
    fi
else
    fail 'Cannot read releases. Run gh auth login with a maintainer account.'
fi
printf 'Uploading to an unpublished draft in %s. If interrupted, check Releases for a partial draft.\n' "$repo"
gh release create "$tag" --repo "$repo" --draft --prerelease \
    --title 'SENTINEL OS 0.3.0 — ARM64 tester' \
    --notes 'Internal candidate for Raspberry Pi 3 Model B+. Download the .img.xz, SHA256SUMS and TESTERS.txt together. Do not flash the source ZIP. Before publishing, confirm the source revision, two-card checks and distribution approval in docs/RELEASE.md.' \
    "$image" SHA256SUMS TESTERS.txt

# Check the saved draft, not just the CLI exit code.
gh api "repos/$repo/releases?per_page=100" --paginate \
    --jq '.[] | select(.tag_name == "v0.3.0-tester" and .draft and .prerelease) |
          .assets[] | select(.state == "uploaded") | [.name,.size,.digest] | @tsv' > remote
for asset in "$image" SHA256SUMS TESTERS.txt; do
    sum=$(sha256sum "$asset" | cut -d' ' -f1)
    row=$(printf '%s\t%s\tsha256:%s' "$asset" "$(stat -c %s "$asset")" "$sum")
    grep -Fxq "$row" remote || fail 'Draft created but remote verification failed. Review the draft; do not publish.'
done
[[ $(wc -l < remote) == 3 ]] || fail 'Unexpected asset list. Review the draft.'
echo "Verified three draft assets. Review at https://github.com/$repo/releases — not published."
