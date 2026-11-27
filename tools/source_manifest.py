"""Refresh or verify the portable source inventory."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def inventory(root=ROOT):
    if (root / ".git").exists():
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            check=True,
        )
        names = sorted(
            set(os.fsdecode(result.stdout).strip("\0").split("\0")) - {"MANIFEST.json", ""}
        )
    else:
        names = [item["path"] for item in json.loads((root / "MANIFEST.json").read_text())["files"]]
    entries = []
    for name in names:
        path = root / name
        if not path.exists() and not path.is_symlink():
            raise ValueError(f"Missing source file: {name}")
        raw = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
        item = {
            "path": name,
            "kind": "symlink" if path.is_symlink() else "file",
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        if path.is_symlink():
            item["target"] = os.readlink(path)
        entries.append(item)
    return {"version": (root / "VERSION").read_text().strip(), "files": entries}


def fingerprint(root=ROOT):
    return hashlib.sha256(json.dumps(inventory(root), sort_keys=True).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    current = inventory()
    path = ROOT / "MANIFEST.json"
    if args.write:
        path.write_text(json.dumps(current, indent=2) + "\n")
    else:
        saved = json.loads(path.read_text())
        if saved.get("version") != current["version"] or saved["files"] != current["files"]:
            raise SystemExit(
                "Source inventory changed; run python3 tools/source_manifest.py --write"
            )
    print(f"Source inventory: {len(current['files'])} files verified")


if __name__ == "__main__":
    main()
