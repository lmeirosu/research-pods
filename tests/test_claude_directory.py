"""Skills-only Claude directory profile of the plugin, audited from its actual files.

Each adverse fixture is a concrete way the directory source could again carry what
Anthropic's portal refused from an unverified organization (hooks, scripts,
interpreter entry points), hide executable or dynamic content, or drift from the
full plugin it is derived from. The full marketplace plugin and the OpenAI upload
must stay as they are.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import claude_directory as profile
import plugin_bundle as full

DIRECTORY = profile.DIRECTORY
VARIANT = ROOT / DIRECTORY
SKILL = profile.SKILL


def source_tree(destination):
    """The files the audit reads: both plugin roots, catalogs, licence, version and guides."""
    for name in ("VERSION", "LICENSE", "SECURITY.md", *full.CATALOGS):
        (destination / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination / name)
    for folder in (full.PLUGIN, DIRECTORY):
        shutil.copytree(ROOT / folder, destination / folder, symlinks=True)
    shutil.copytree(ROOT / "docs", destination / "docs", ignore=shutil.ignore_patterns("assets"))
    return destination


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def append(path, text):
    with path.open("a") as stream:
        stream.write(text)


def edit_json(path, change):
    value = json.loads(path.read_text())
    change(value)
    path.write_text(json.dumps(value, indent=2) + "\n")


def replace(path, old, new):
    text = path.read_text()
    if old not in text:
        raise AssertionError(f"{old!r} not in {path}")
    path.write_text(text.replace(old, new, 1))


class DirectoryProfile(unittest.TestCase):
    def test_real_tree_is_seven_regular_files_with_accepted_listing_fields(self):
        self.assertEqual(profile.problems(ROOT), [])
        files = sorted(
            Path(folder, name).relative_to(VARIANT).as_posix()
            for folder, _, names in os.walk(VARIANT)
            for name in names
        )
        self.assertEqual(files, sorted(profile.FILES))
        manifest = json.loads((VARIANT / profile.MANIFEST).read_text())
        self.assertNotIn("hooks", manifest)
        self.assertEqual(manifest["name"], "research-pods")
        for key in ("documentationUrl", "supportUrl", "privacyPolicyUrl", "icon"):
            self.assertIn(key, manifest, "portal-accepted listing field was dropped")
        for name in profile.COPIED:
            self.assertEqual(
                (VARIANT / name).read_bytes(), (ROOT / full.PLUGIN / name).read_bytes()
            )

    def test_regeneration_reproduces_the_audited_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = source_tree(Path(temporary) / "tree")
            for name in (profile.MANIFEST, *profile.COPIED, *profile.PROFILE):
                (root / DIRECTORY / name).unlink()
            profile.write(root)
            for name in profile.FILES:
                self.assertEqual(
                    (root / DIRECTORY / name).read_bytes(), (VARIANT / name).read_bytes(), name
                )
            self.assertEqual(profile.problems(root), [])

    def test_rejected_link_targets_are_never_read(self):
        def link_manifest_folder(root, outside):
            folder = root / DIRECTORY / ".claude-plugin"
            shutil.move(str(folder / "plugin.json"), str(outside / "plugin.json"))
            folder.rmdir()
            folder.symlink_to(outside, target_is_directory=True)

        def link_references(root, outside):
            folder = root / DIRECTORY / SKILL / "references"
            for item in folder.iterdir():
                shutil.move(str(item), str(outside / item.name))
            folder.rmdir()
            folder.symlink_to(outside, target_is_directory=True)

        def link_readme(root, outside):
            readme = root / DIRECTORY / "README.md"
            shutil.move(str(readme), str(outside / "README.md"))
            readme.symlink_to(outside / "README.md")

        def link_plugins(root, outside):
            shutil.move(str(root / "plugins"), str(outside / "plugins"))
            (root / "plugins").symlink_to(outside / "plugins", target_is_directory=True)

        cases = {
            ".claude-plugin: symbolic links": link_manifest_folder,
            "references: symbolic links": link_references,
            "README.md: symbolic links": link_readme,
            "must be a real directory": link_plugins,
        }
        for expected, change in cases.items():
            with self.subTest(expected), tempfile.TemporaryDirectory() as temporary:
                root = source_tree(Path(temporary) / "tree")
                outside = Path(temporary, "outside").resolve()
                outside.mkdir()
                change(root, outside)
                opened = []
                with refuse_reads_under(outside, opened):
                    found = profile.problems(root)
                self.assertEqual(opened, [])
                self.assertTrue(any(expected in fault for fault in found), found)

    def test_regeneration_refuses_linked_targets_before_writing(self):
        def linked_manifest_folder(root, outside):
            folder = root / DIRECTORY / ".claude-plugin"
            (outside / "plugin.json").write_text("outside\n")
            shutil.rmtree(folder)
            folder.symlink_to(outside, target_is_directory=True)
            return outside / "plugin.json"

        def hard_linked_reference(root, outside):
            reference = root / DIRECTORY / SKILL / "references/harness.md"
            (outside / "harness.md").write_text("outside\n")
            reference.unlink()
            os.link(outside / "harness.md", reference)
            return outside / "harness.md"

        for change in (linked_manifest_folder, hard_linked_reference):
            with self.subTest(change.__name__), tempfile.TemporaryDirectory() as temporary:
                root = source_tree(Path(temporary) / "tree")
                outside = Path(temporary, "outside")
                outside.mkdir()
                sentinel = change(root, outside)
                (root / DIRECTORY / "LICENSE").unlink()
                with self.assertRaisesRegex(ValueError, "Refusing to write through"):
                    profile.write(root)
                self.assertEqual(sentinel.read_text(), "outside\n")
                self.assertFalse((root / DIRECTORY / "LICENSE").exists(), "wrote before refusing")

    def test_injected_components_files_links_and_drift_are_named(self):
        plugin = Path(DIRECTORY)
        runtime = plugin / SKILL / "references/runtime.md"
        cases = {
            "declares component hooks": lambda root: edit_json(
                root / plugin / profile.MANIFEST,
                lambda v: v.update(hooks="./hooks/claude-hooks.json"),
            ),
            "declares component mcpServers": lambda root: edit_json(
                root / plugin / profile.MANIFEST, lambda v: v.update(mcpServers={})
            ),
            "differs from plugins/research-pods/.claude-plugin/plugin.json": lambda root: edit_json(
                root / plugin / profile.MANIFEST, lambda v: v.update(license="BSD")
            ),
            "hooks/hooks.json: unreviewed component": lambda root: write(
                root / plugin / "hooks/hooks.json", "{}"
            ),
            "hooks: unreviewed component": lambda root: (root / plugin / "hooks").mkdir(),
            "scripts/observe.sh: unreviewed component": lambda root: write(
                root / plugin / "scripts/observe.sh", "exit 0\n"
            ),
            "bin/research-pods: unreviewed component": lambda root: write(
                root / plugin / "bin/research-pods", "exit 0\n"
            ),
            ".mcp.json: unreviewed component": lambda root: write(
                root / plugin / ".mcp.json", "{}"
            ),
            "settings.json: unreviewed component": lambda root: write(
                root / plugin / "settings.json", "{}"
            ),
            "skills/research-pod/notes.md: unexpected file": lambda root: write(
                root / plugin / SKILL / "notes.md", "# Notes\n"
            ),
            "references/harness.md: symbolic links are not accepted": lambda root: (
                (root / plugin / SKILL / "references/harness.md").unlink(),
                (root / plugin / SKILL / "references/harness.md").symlink_to(
                    root / full.SKILL / "references/harness.md"
                ),
            ),
            "skills/research-pod/references: symbolic links are not accepted": lambda root: (
                shutil.rmtree(root / plugin / SKILL / "references"),
                (root / plugin / SKILL / "references").symlink_to(root / full.SKILL / "references"),
            ),
            "README.md: required file is missing": lambda root: (
                root / plugin / "README.md"
            ).unlink(),
            "LICENSE: required file is missing": lambda root: (root / plugin / "LICENSE").unlink(),
            "assets/icon.png: required file is missing": lambda root: (
                root / plugin / full.ICON
            ).unlink(),
            "LICENSE: executable permission": lambda root: (root / plugin / "LICENSE").chmod(0o755),
            f"{profile.MANIFEST}: version is not": lambda root: edit_json(
                root / plugin / profile.MANIFEST, lambda v: v.update(version="0.2.2")
            ),
            "runtime.md: Runtime version is not": lambda root: replace(
                root / runtime, "Runtime version: `", "Runtime version: `9"
            ),
            "SKILL.md: not the reviewed profile of": lambda root: append(
                root / plugin / SKILL / "SKILL.md", "\nExtra unreviewed guidance.\n"
            ),
            "source drift at profile difference 2": lambda root: replace(
                root / full.SKILL / "references/runtime.md",
                "Claude Code sessions are\nobserved only",
                "Claude Code sessions are\nseen only",
            ),
            "harness.md: not the reviewed copy of": lambda root: append(
                root / full.SKILL / "references/harness.md", "\nA newer full-plugin note.\n"
            ),
            "dynamic shell context": lambda root: append(
                root / plugin / SKILL / "SKILL.md", "\nRuntime: !`research-pods --version`\n"
            ),
            "dynamic shell context is": lambda root: append(
                root / plugin / SKILL / "references/runtime.md",
                "\n```!\nresearch-pods --version\n```\n",
            ),
            "front matter must hold only name and description": lambda root: replace(
                root / plugin / SKILL / "SKILL.md",
                "name: research-pod\n",
                "name: research-pod\nallowed-tools: Bash\n",
            ),
            "permission skipping": lambda root: append(
                root / plugin / "README.md", "\nRun `claude --dangerously-skip-permissions`.\n"
            ),
            "hook instructions": lambda root: append(
                root / plugin / "README.md", "\nLaunch with `RESEARCH_PODS_POD=/pod claude`.\n"
            ),
            "README.md: executable header": lambda root: replace(
                root / plugin / "README.md",
                "# Research Pods plugin",
                "#!/bin/sh\n# Research Pods plugin",
            ),
            "README.md: http://example.com must be a credential-free https URL": lambda root: (
                append(root / plugin / "README.md", "\n[mirror](http://example.com)\n")
            ),
            "names a missing heading": lambda root: append(
                root / plugin / "README.md",
                "\n[gone](https://github.com/lmeirosu/research-pods/blob/main/docs/privacy.md#gone)\n",
            ),
            "names a missing repository file": lambda root: append(
                root / plugin / "README.md",
                "\n[gone](https://github.com/lmeirosu/research-pods/blob/main/docs/gone.md)\n",
            ),
            "needs at least 40 words": lambda root: write(
                root / plugin / "README.md", "# Research Pods\n"
            ),
            "bytes after IEND": lambda root: append_bytes(root / plugin / full.ICON, b"hidden"),
            "fails its CRC": lambda root: corrupt_crc(root / plugin / full.ICON),
            "full plugin: ": lambda root: edit_json(
                root / full.MANIFESTS[0], lambda v: v.update(hooks="./hooks/hooks.json")
            ),
        }
        with tempfile.TemporaryDirectory() as temporary:
            clean = source_tree(Path(temporary) / "clean")
            self.assertEqual(profile.problems(clean), [])
            for number, (expected, change) in enumerate(cases.items()):
                with self.subTest(expected):
                    root = Path(temporary) / str(number)
                    shutil.copytree(clean, root, symlinks=True)
                    change(root)
                    found = profile.problems(root)
                    self.assertTrue(any(expected in fault for fault in found), found)

    def test_report_names_its_portal_limits_and_preserved_deliveries(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/claude_directory.py")],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual((report["status"], report["problems"]), ("passed", []))
        for phrase in (
            "Organization verification, name collisions, security scanning and policy approval",
            "portal-only",
            "not a portal result, approval or certification",
        ):
            self.assertIn(phrase, report["scope"])
        _, members, marketplace = full.bundle()
        _, uploaded, upload = full.directory_bundle()
        names = [item["path"] for item in members]
        self.assertIn(full.PLUGIN + "/" + full.HOOK_FILE, names)
        self.assertIn(full.PLUGIN + "/" + full.WRAPPER, names)
        self.assertFalse([n for n in names if n.startswith(DIRECTORY)])
        self.assertFalse(
            [i for i in uploaded if i["path"].startswith((".claude-plugin/", "hooks/"))]
        )
        self.assertEqual(
            report["preserved"]["marketplace_archive_sha256"],
            full.hashlib.sha256(marketplace).hexdigest(),
        )
        self.assertEqual(
            report["preserved"]["openai_directory_upload_sha256"],
            full.hashlib.sha256(upload).hexdigest(),
        )


def refuse_reads_under(outside, opened):
    """Patch Path reads so any access below ``outside`` is recorded and fails."""
    stack = contextlib.ExitStack()
    for name in ("open", "read_text", "read_bytes"):
        original = getattr(Path, name)

        def read(path, *args, _original=original, **kwargs):
            if path.resolve().is_relative_to(outside):
                opened.append(str(path))
                raise AssertionError("validator followed a rejected link")
            return _original(path, *args, **kwargs)

        stack.enter_context(unittest.mock.patch.object(Path, name, read))
    return stack


def append_bytes(path, data):
    with path.open("ab") as stream:
        stream.write(data)


def corrupt_crc(path):
    data = bytearray(path.read_bytes())
    data[29] ^= 0xFF
    path.write_bytes(bytes(data))


if __name__ == "__main__":
    unittest.main()
