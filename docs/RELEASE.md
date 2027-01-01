# Release review · 0.3.0 tester

**Current state: source only.** The first target is a Raspberry Pi 3 Model B+ with desktop peripherals. No test result on an x86 runner is a hardware sign-off.

## Build record

Imported archive: `SENTINEL-OS-0.3.0-tester-build.zip`. The ZIP container is not checked in. Its extracted files and the original [manifest](../sentinel-tester/INPUTS.sha256) live inside `sentinel-tester/`.

| Item | SHA-256 at source import |
| --- | --- |
| Original tester kit ZIP | `bf987bf710fdb09e4605148d32e572eba9338d07455536965dbce0fe9290c990` |
| Original INPUTS.sha256 | `75590f2255289def191263a82b50c0427e87230ee3b8dfb85290cf674b164a67` |

These are **not** image hashes. GitHub's generated source archives have a different directory layout. Record the exact reviewed Git revision, pi-gen revision, image digest, build date and hardware results in a private record for each candidate. Never use a hash from a different build.

## Before first boot

- [ ] Start from a clean checkout, review the inputs and run `bash tools/verify.sh`.
- [ ] Follow the [builder guide](BUILD.md). Require a successful exit, a read-only inspection pass and the final `Candidate:` path. Do not select arbitrary output from the build tree.
- [ ] In that candidate directory run `sha256sum --strict -c SHA256SUMS`. Check the expected filename is `sentinel-os-0.3.0-tester-arm64.img.xz`. Keep the original compressed image untouched.
- [ ] Record the candidate digest privately. When receiving files from someone else, compare against a digest received independently as well.

## Stage an unpublished draft

Use only an inspected, unbooted build. Staging uploads files to GitHub, where
people with repository write access can see the draft. It does **not** authorize
publication or replace the checks below. Do not put a Drive link, an image or
a build checksum into a commit, an issue, a PR or a workflow log.

### From the build VM

Use Bash, GNU coreutils, XZ Utils, and the GitHub CLI on Debian. Sign into
GitHub.com as a maintainer with `gh auth login` if needed. Allow space in
`TMPDIR` for one copy of the compressed image. From the repository root:

```bash
candidate=/path/to/the/original/candidate
bash tools/stage-tester.sh "$candidate/sentinel-os-0.3.0-tester-arm64.img.xz" "$candidate/SHA256SUMS"
```

If you downloaded only the raw disk file, give it as the first argument
instead. Use **the same original archive checksum**, not the hash of the raw disk:

```bash
bash tools/stage-tester.sh "$HOME/Downloads/sentinel-os-0.3.0-tester-arm64.img" "$candidate/SHA256SUMS"
```

The helper uses the builder's `xz -3 -T2` settings only for raw input. Different
XZ versions or a different disk can produce a different digest. If it fails, use
the original `.img.xz`; never generate a substitute checksum to make it pass.
Files at or above 2 GiB are refused, not split. The helper does not mount, boot
or modify the input. Only the archive, matching checksum and kit tester guide
are attached to the draft. If an upload fails, check Releases for an incomplete
draft before retrying. Existing drafts are not overwritten.

Run `bash tools/test-stage-tester.sh` for offline fixtures with a fake GitHub CLI.

### From an individual Google Drive file

After reviewing and merging the manual workflow, a maintainer can stage a raw
disk without downloading it to their own computer. This is optional: use the VM
method if the file is private or the original archive is available.

1. Use only an approved, unbooted raw image that is already downloadable by
   link. Do **not** open access to a whole folder or share a backup. The
   maintainer must trust the build checksum independently of Drive.
2. In Settings → Secrets and variables → Actions, add two repository secrets:
   `SENTINEL_DRIVE_ID` (only the ID between `/d/` and `/view` in the image's
   file link) and `SENTINEL_XZ_SHA256` (only the 64 lowercase hex characters
   from the original candidate's `SHA256SUMS`). Do not use a Google password,
   GitHub token, folder ID, source hash or a hash of the raw disk.
3. Under Actions → Stage ARM64 tester draft → Run workflow, select `main`.
   The hosted runner uses gdown without a Google sign-in. Drive quota or
   access errors can interrupt the transfer. Check the job result and draft
   assets; remove the two temporary secrets when finished.
4. Before any publication, confirm the source revision and complete the hardware
   and distribution review below. A draft is not a private tester download.

## Acceptance record

Use **two different spare cards** written independently from the original, unbooted candidate. Writing erases the selected card. Follow [TESTERS.txt](../sentinel-tester/TESTERS.txt) on both; skip saved imaging customizations. Never inspect the second boot by copying the first card.

| Check | Card A | Card B |
| --- | --- | --- |
| Raspberry Pi setup prompts precede Home; distinct local users created | Pending | Pending |
| No prior account, device, event history, saved network or inherited preferences | Pending | Pending |
| Desktop and DHCP work; optional Internet and Pi-hole checks start off | Pending | Pending |
| [Dashboard, monitor and local CLI](OPERATIONS.md) work; SSH disabled, remote desktop and sudo policy reviewed | Pending | Pending |
| Full screen preference, Esc, health view and reboot checked | Pending | Pending |
| Machine ID stable across reboot of this card | Pending | Pending |

After the baseline, save a harmless device you own and a preference on card A only. Confirm both persist on A and neither appears on B. Compare machine IDs locally: they must differ **between** cards. If testing SSH, verify unique host keys locally. Record pass/fail only, never the identifiers.

## Distribution decision

Any failed gate stops distribution. Rebuild from a clean source tree rather than repairing a booted card. Do not tag or mark a release as stable based on a CI result.

Before external sharing, review the project license, bundled upstream notices and applicable source obligations. Record maintainer approval, recheck the original SHA-256 and distribute only the original compressed file, its matching checksum and tester instructions through the approved channel. Keep VM files, logs and both booted cards private.
