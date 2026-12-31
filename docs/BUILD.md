# Build from a checkout

Use the [original kit guide](../sentinel-tester/README.md) for the full procedure and [release checklist](RELEASE.md) before sharing a candidate. The commands here start from a Git checkout, not the original standalone ZIP.

## Preflight

For offline checks, use Linux with Bash, GNU coreutils, Python 3.11+ and system Pycairo. From the repository root, run `bash tools/verify.sh` without sudo. These checks never flash a card.

For a complete image, provision a **disposable Debian 13 VM** with at least 4 GB RAM, 50 GiB free on ext4 and working network access. Use your ordinary sudo-enabled account. Keep the path free of spaces. Take a snapshot. Do not attach your production Pi, SD card, home directory, personal backup or shared Windows drive.

1. Put a clean checkout in the guest. If you downloaded GitHub's source archive, extract it first and open the directory containing this project's top-level README.
2. Review the [dependency installer](../sentinel-tester/scripts/dependencies.sh) and [builder](../sentinel-tester/scripts/build.sh) before running either. The former installs packages, loads loop support, and can restart binary format support for ARM emulation.
3. From the repository root:

   ```bash
   cd sentinel-tester
   df -h .
   bash scripts/dependencies.sh
   bash scripts/build.sh --check
   bash scripts/build.sh
   ```

4. At the prompt, review the newly fetched pi-gen scripts, export stages and copied overlay in another terminal. Only type `BUILD` after that review. Never start the wrapper as root.

## Understand the output

A successful builder prints **Candidate:** followed by the directory. A raw file under `deploy/` alone is not a candidate. The wrapper inspects the mounted, unbooted image, then compares the raw bytes with the decompressed output and creates `SHA256SUMS`.

Keep the kit revision, upstream pi-gen commit and build date in a private build record. The builder follows a moving upstream branch and live packages; the same kit can produce different bytes on another day. Do not replace an old checksum with a new one just to clear a failed check.

| Where it stopped | What to check |
| --- | --- |
| Input hash mismatch | Restore the exact reviewed input. The shipped manifest covers the inner README too. |
| Preflight | Check free space, the guest filesystem, `sudo losetup -f` and `arch-test arm64`. A container or shared folder is not the reference VM. |
| Upstream layout or first-boot check | Compare the recorded upstream revision with the expected desktop and rename stages. Stop rather than skipping a check. |
| Audit or compression | Keep the rejected result private. Fix the inputs, restore a clean snapshot and rebuild. |

Next: [verify the candidate and record two-card acceptance](RELEASE.md).
