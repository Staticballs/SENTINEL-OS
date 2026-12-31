"""Offline checks for version drift, unlisted kit inputs and broken documentation."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "sentinel-tester"


def verify():
    release = (KIT / "stage4/99-sentinel/files/release").read_text()
    version = re.search(r'^VERSION_ID="(\d+\.\d+\.\d+)"$', release, re.M)[1]
    name = f"sentinel-os-{version}-tester-arm64"
    for path, marker in [
        ("config/pi-gen.conf", f"IMG_NAME='{name}'"),
        ("scripts/build.sh", f"raw={name}.img"),
        ("TESTERS.txt", f"{name}.img.xz"),
        ("stage4/99-sentinel/files/sentinel.py", f'VERSION = "{version}"'),
        ("../README.md", version), ("../CHANGELOG.md", version),
    ]:
        if marker not in (KIT / path).read_text():
            raise ValueError(f"Version mismatch: {path}")

    listed = set()
    for entry in (KIT / "INPUTS.sha256").read_text().splitlines():
        _, path = entry.split("  ", 1)
        if path in listed:
            raise ValueError(f"Duplicate input: {path}")
        listed.add(path)
    actual = set()
    for file in KIT.rglob("*"):
        rel = file.relative_to(KIT)
        if rel.parts[0] == "builds" or "__pycache__" in rel.parts:
            continue
        if file.is_symlink():
            raise ValueError(f"Unexpected symlink: {rel}")
        if file.is_file() and rel.as_posix() != "INPUTS.sha256":
            actual.add(rel.as_posix())
    if listed != actual:
        raise ValueError(f"Kit files differ from manifest: {sorted(listed ^ actual)}")

    for doc in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]:
        for target in re.findall(r'\]\(([^)\s]+)\)', doc.read_text()):
            path = target.split("#")[0]
            if path and not path.startswith(("https://", "http://")):
                resolved = (doc.parent / path).resolve()
                if not resolved.is_relative_to(ROOT) or not resolved.exists():
                    raise ValueError(f"Invalid local link in {doc.name}: {path}")
    print(f"PASS | {version} • {len(actual)} manifest entries, version markers and local docs")


if __name__ == "__main__":
    try:
        verify()
    except (OSError, ValueError, TypeError) as err:
        sys.exit(f"Repository checks failed: {err}")
