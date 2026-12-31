# Contributing to SENTINEL OS

For invited contributors. Use a short-lived branch from `main` and a focused pull request. Do not push candidate images, tester data or VM output. For sensitive findings, follow [SECURITY.md](SECURITY.md).

1. Describe the symptom, the expected result and a way to reproduce it without real device identifiers.
2. Change the smallest relevant component. Keep the build kit in `sentinel-tester/` and repository tooling outside it. Treat the native UI, system dashboard and per-user service as separate processes.
3. Add a fixture to [the offline suite](sentinel-tester/tests/test.py) for behavior changes. Use invented devices, simulated DNS responses and temporary homes. Never probe a real device from CI.
4. Review kit changes before updating `sentinel-tester/INPUTS.sha256`. Hash only the inputs you intentionally changed. For an existing entry, print the new digest with `sha256sum path/to/changed-file` from inside the kit, then edit just that row. Review deletions and additions explicitly. Never regenerate the manifest to silence a failure.
5. From the root, run `bash tools/verify.sh` and `git diff --check`. Review staged files with `git diff --cached --stat`. Include the test results and what was **not** tested in the PR.

## Version changes

Update the release file, CLI version, Home labels, image name in the build wrapper and pi-gen configuration, audit expectations, tester instructions, release notes, tests and docs together. Keep channel and architecture explicit. Review every changed manifest entry. Source changes do not imply an image release.

## Review priorities

- First login must never inherit a saved network or enable optional remote checks without consent.
- Changes to root operations, mounts, stager paths or audit policy need an isolated build review in addition to fixtures.
- Run the [two-card procedure](docs/RELEASE.md) again for changes to first boot, credentials or the base image.
- No blanket relicensing or external distribution without the owner's decision and upstream review.
