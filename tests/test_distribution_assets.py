"""Brand artwork ships, unchanged, in the sdist and never in the runtime wheel."""

import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "verify_distribution", ROOT / "tools/verify_distribution.py"
)
distribution = importlib.util.module_from_spec(spec)
spec.loader.exec_module(distribution)

VERSION = "0.2.0"
PROJECT = "research_pods-0.2.0"


def listed(files):
    entries = [
        {
            "path": name,
            "kind": "file",
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for name, data in files.items()
    ]
    return json.dumps({"version": VERSION, "files": entries}).encode()


def sdist(folder, files, inventory):
    path = Path(folder) / f"{PROJECT}.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        for name, data in {"MANIFEST.json": inventory, **files}.items():
            member = tarfile.TarInfo(f"{PROJECT}/{name}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return path


class DocumentationAssets(unittest.TestCase):
    def setUp(self):
        self.files = {name: (ROOT / name).read_bytes() for name in distribution.DOCUMENTATION_MEDIA}
        self.inventory = listed(self.files)

    def inspect(self, files, inventory=None):
        with tempfile.TemporaryDirectory() as folder:
            source = sdist(folder, files, inventory or self.inventory)
            return distribution.inspect_sdist(source, VERSION, None)

    def test_unchanged_listed_assets_pass(self):
        self.assertEqual(
            self.inspect(self.files)["documentation_assets"], len(distribution.DOCUMENTATION_MEDIA)
        )

    def test_missing_or_altered_shipped_asset_is_rejected(self):
        gif = "docs/assets/research-pods-collaboration.gif"
        missing = {k: v for k, v in self.files.items() if k != gif}
        altered = {**self.files, gif: self.files[gif][:-1] + b"\0"}
        for expected, files in (
            ("Sdist lacks documentation asset", missing),
            ("differs from MANIFEST.json", altered),
        ):
            with self.subTest(expected), self.assertRaisesRegex(ValueError, expected):
                self.inspect(files)

    def test_asset_absent_from_source_inventory_is_rejected(self):
        poster = "docs/assets/research-pods-poster.png"
        inventory = listed({k: v for k, v in self.files.items() if k != poster})
        with self.assertRaisesRegex(ValueError, "MANIFEST.json does not list"):
            self.inspect(self.files, inventory)

    def test_brand_artwork_in_the_wheel_is_rejected_before_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            wheel = Path(folder) / "research_pods-0.2.0-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("research_pods-0.2.0.dist-info/METADATA", "Version: 0.2.0\n")
                archive.writestr("research_pods/web/assets/research-pods-poster.png", b"\x89PNG")
            with self.assertRaisesRegex(ValueError, "documentation artwork"):
                distribution.inspect_wheel(wheel, VERSION, None)


if __name__ == "__main__":
    unittest.main()
