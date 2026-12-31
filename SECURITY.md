# Security and privacy

**Scope:** the 0.3.0 private tester source, its build scripts, desktop overlay, session monitor and loopback dashboard. Hardware and image acceptance are separate from source checks.

## Report a sensitive issue

Contact the repository owner directly through an existing private channel. If you do not have one, ask for a private contact without describing the vulnerability. Do not put sensitive details into an issue, pull request, Actions log or screenshot. No public reporting address is configured by this project.

Include the affected version, component, impact, and the smallest reproduction using synthetic data. For a suspected image leak or shared login, stop testing and withhold the candidate. If a credential may have leaked, revoke or rotate it with its provider before sharing a redacted report.

## Keep private information out of the project

- Never share keys, passwords, accounts, SSIDs, addresses, device names, host identifiers, raw logs or a dump of the status API.
- A first boot creates account and machine state. Never use a personal SD card, VM export or booted card as a distribution image.
- Use [synthetic previews](tools/preview.py), not an unredacted capture of the desktop. Report hardware model, version and pass/fail without unique identifiers.
- Check [traffic and storage](docs/ARCHITECTURE.md) before enabling optional diagnostics. Keep the dashboard on loopback.

## Trust boundaries

The input manifest detects file changes relative to a reviewed copy. It does not authenticate its own contents. The [image audit](sentinel-tester/scripts/audit.py) checks specific account, identity, network, service and overlay rules. It does not prove that an arbitrary disk is clean. Do not mount downloaded images with the privileged build scripts.

Review changes to CI, pi-gen inputs, service privileges and first boot before running a full build. Do not bypass the audit. Only use isolated build VMs. No release is published by the source checks.
