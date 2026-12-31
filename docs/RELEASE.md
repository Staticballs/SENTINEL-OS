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
