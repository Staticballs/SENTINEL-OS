#!/usr/bin/env bash
# Never contact GitHub or use a real disk image.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
export PATH="$tmp:$PATH" CALLS="$tmp/calls"
name=sentinel-os-0.3.0-tester-arm64.img.xz
cat > gh <<'MOCK'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$CALLS"
case "$*" in
    *'.[].tag_name'*) if [[ -n ${DUP:-} ]]; then echo v0.3.0-tester; fi ;;
    'release create '*)
        [[ " $* " == *' --draft '* && " $* " == *' --prerelease '* ]]
        [[ " $* " == *' --repo Staticballs/SENTINEL-OS '* ]]
        [[ $# == 14 && ${12} == sentinel-os-0.3.0-tester-arm64.img.xz && ${13} == SHA256SUMS && ${14} == TESTERS.txt ]]
        sha256sum --strict --status -c SHA256SUMS
        ;;
    'api '*)
        for f in *.xz SHA256SUMS TESTERS.txt; do
            digest=$(sha256sum "$f" | cut -d' ' -f1)
            printf '%s\t%s\tsha256:%s\n' "$f" "$(stat -c %s "$f")" "${BAD:-$digest}"
        done ;;
    *) exit 10 ;;
esac
MOCK
chmod +x gh
stage() { bash "$here/stage-tester.sh" "$1" SHA256SUMS; }
reject() {
    rm -f calls
    if stage "$1" >log 2>&1; then echo "Unexpected success: $1"; exit 1; fi
    [[ ! -e calls ]] || { echo 'Unexpected network call'; exit 1; }
}

echo "synthetic data" > 'disk image.img'
xz -3 -T2 -c 'disk image.img' > "$name"
sha256sum "$name" > SHA256SUMS
stage 'disk image.img'
stage "$name"
DUP=yes stage "$name" >log 2>&1 && exit 1
grep -q 'Nothing overwritten' log
BAD=incorrect stage "$name" >log 2>&1 && exit 1
grep -q 'remote verification failed' log
echo 'wrong bytes' > broken.img
reject broken.img
echo broken >> "$name"
reject "$name"
echo 'bad' > SHA256SUMS
reject "$name"
sha256sum 'disk image.img' > SHA256SUMS
reject 'disk image.img'
sha256sum "$name" > SHA256SUMS
reject "$name"
echo 'PASS | synthetic raw and XZ input, duplicate draft, remote digest mismatch, bad or mismatched inputs'
