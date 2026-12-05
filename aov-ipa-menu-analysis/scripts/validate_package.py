#!/usr/bin/env python3
"""Read-only verification of the skill file inventory against its manifest."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath


def included(path):
    return "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}


def verify(root):
    manifest_name = "references/evidence-manifest.json"
    manifest_path = root / manifest_name
    if manifest_path.is_symlink():
        raise ValueError("Manifest must not be a symlink")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    records = manifest["files_except_this_manifest"]
    failures = []
    for name, record in records.items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts or "\\" in name or name == manifest_name:
            raise ValueError("Unsafe manifest entry: " + name)
        path = root / name
        if any(parent.is_symlink() for parent in [path, *path.parents] if parent != root.parent):
            raise ValueError("Symlink in manifest entry: " + name)
        if not path.is_file():
            failures.append({"file": name, "reason": "missing"})
            continue
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if path.stat().st_size != record["bytes"] or digest != record["sha256"]:
            failures.append({"file": name, "reason": "size_or_sha256_mismatch"})
    inventory = list(root.rglob("*"))
    for path in inventory:
        if path.is_symlink():
            failures.append({"file": path.relative_to(root).as_posix(), "reason": "symlink_not_allowed"})
    actual = {p.relative_to(root).as_posix() for p in inventory if p.is_file() and included(p.relative_to(root))}
    expected = set(records) | {manifest_name}
    for name in sorted(actual - expected):
        failures.append({"file": name, "reason": "not_in_manifest"})
    return {"valid": not failures, "checked_files": len(records), "failures": failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        result = verify(args.skill_dir.resolve(strict=True))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, "Package verification failed: " + str(error) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
