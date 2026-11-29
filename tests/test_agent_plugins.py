"""Portable research-pod skill, native plugin metadata and the restored plugin archive.

Checks use the real tree, real CLI subprocesses and archives restored outside the
checkout. Each adverse case is a concrete way a copied skill, plugin or archive
could break; engineered wrong task implementations are labelled as controls.
"""

import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import plugin_bundle as bundle

SKILL = ROOT / bundle.SKILL
VERSION = (ROOT / "VERSION").read_text().strip()
ENVIRONMENT = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
TASK = """import csv, json, math, sys
from pathlib import Path


def difference(rows):
    groups = {"A": [], "B": []}
    for row in rows:
        value = float(row["outcome"])
        if not math.isfinite(value):
            raise ValueError("nonfinite outcome")
        groups[row["group"]].append(value)
    if not all(groups.values()):
        raise ValueError("empty group")
    return sum(groups["B"]) / len(groups["B"]) - sum(groups["A"]) / len(groups["A"])


if __name__ == "__main__":
    with open(sys.argv[1], newline="") as stream:
        value = difference(list(csv.DictReader(stream)))
    Path(sys.argv[2], "result.json").write_text(json.dumps({"difference": value}))
"""
CHECK = """import json, sys
from pathlib import Path

from task import difference


def rows(a, b):
    return [{"group": "A", "outcome": str(v)} for v in a] + [
        {"group": "B", "outcome": str(v)} for v in b
    ]


failures = []
for a, b, expected in [([1, 3], [4, 6], 3.0), ([4, 6], [1, 3], -3.0), ([0], [1, 2, 3], 2.0)]:
    if difference(rows(a, b)) != expected:
        failures.append(f"expected {expected} for A={a}, B={b}")
try:
    difference(rows([1], ["nan"]))
    failures.append("nonfinite outcome accepted")
except ValueError:
    pass
Path(sys.argv[2], "check.json").write_text(json.dumps({
    "status": "fail" if failures else "pass",
    "summary": "; ".join(failures) or "Hand-derived differences, reversal and invalid row",
    "limitations": ["Arithmetic contract only"],
}))
"""
DATA = "id,group,outcome\np1,A,1\np2,A,3\np3,B,4\np4,B,6\n"
CORRECT = 'return sum(groups["B"]) / len(groups["B"]) - sum(groups["A"]) / len(groups["A"])'
REVERSED = TASK.replace(
    CORRECT, 'return sum(groups["A"]) / len(groups["A"]) - sum(groups["B"]) / len(groups["B"])'
)


def cli(*args, cwd, expected=0):
    result = subprocess.run(
        [sys.executable, "-m", "research_pods", *map(str, args)],
        cwd=cwd,
        env=ENVIRONMENT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != expected:
        raise AssertionError(f"{args[:2]} exited {result.returncode}: {result.stderr}")
    return result.stdout


def marketplace(destination):
    """Copy only the bundled catalogs and plugin root, as a restored archive holds them."""
    for name in [
        *bundle.CATALOGS,
        *(p.relative_to(ROOT).as_posix() for p in (ROOT / bundle.PLUGIN).rglob("*") if p.is_file()),
    ]:
        (destination / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination / name)
    return destination


def rewrite(source, target, change):
    """Write a copy of an archive whose members pass through ``change(info, data)``."""
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for info in old.infolist():
            for item in change(info, old.read(info)):
                new.writestr(*item)


def undocumented(reference):
    """``group subcommand`` pairs named by a runtime reference but absent from the real CLI."""
    named = []
    for group, cell in re.findall(r"^\| [^|\n]+ \| `([a-z]+)` \| ([^|\n]+) \|$", reference, re.M):
        named += [(group, sub) for sub in re.findall(r"`([a-z-]+)`", cell)]
    named += re.findall(r"^research-pods ([a-z]+) ([a-z-]+) ", reference, re.M)
    missing, choices = [], {}
    with tempfile.TemporaryDirectory() as temporary:
        for group, sub in named:
            if group not in choices:
                usage = cli(group, "--help", cwd=temporary)
                found = re.search(r"positional arguments:\n\s+\{([a-z,-]+)\}", usage)
                choices[group] = set(found.group(1).split(","))
            if sub not in choices[group]:
                missing.append(f"{group} {sub}")
    return named, missing


class RestoredArchive(unittest.TestCase):
    def test_restored_archive_is_byte_identical_and_portable(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            first, second = bundle.build(base / "one"), bundle.build(base / "two")
            self.assertEqual(first["sha256"], second["sha256"], "archive is not reproducible")
            archive = base / "one" / first["archive"]
            self.assertEqual(bundle.verify(archive)["status"], "passed")
            restored = bundle.restore(io.BytesIO(archive.read_bytes()), base / "restored")
            self.assertFalse(restored.resolve().is_relative_to(ROOT))
            files = sorted(p.relative_to(restored).as_posix() for p in restored.rglob("*"))
            files = [name for name in files if (restored / name).is_file()]
            self.assertEqual(files, [item["path"] for item in first["files"]])
            for name in files:
                self.assertEqual((restored / name).read_bytes(), (ROOT / name).read_bytes())
            moved = restored.rename(base / "moved-elsewhere")
            self.assertEqual(bundle.problems(moved, VERSION), [])
            standalone = shutil.copytree(moved / bundle.SKILL, base / "only-skill/research-pod")
            self.assertEqual(bundle.skill_problems(standalone), [])

    def test_mismatched_archive_is_refused_before_extraction(self):
        real = subprocess.run

        def git_only(argv, *args, **kwargs):
            if argv[:1] != ["git"]:
                raise AssertionError(f"host command ran for an unaudited archive: {argv[0]}")
            return real(argv, *args, **kwargs)

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            archive = base / "good" / bundle.build(base / "good")["archive"]

            def edited(info, data):
                yield (
                    info,
                    data.replace(b"measurement", b"measurement!")
                    if info.filename.endswith("SKILL.md")
                    else data,
                )

            def extra(info, data):
                yield info, data
                if info.filename.endswith("LICENSE"):
                    yield info.filename.replace("LICENSE", "hooks/hooks.json"), b"{}"

            def deflated(info, data):
                info.compress_type = zipfile.ZIP_DEFLATED
                yield info, data

            for label, change in {"edited": edited, "extra": extra, "deflated": deflated}.items():
                with self.subTest(label):
                    variant = base / f"{label}.zip"
                    rewrite(archive, variant, change)
                    with patch.object(bundle, "restore", side_effect=AssertionError("extracted")):
                        result = bundle.verify(variant)
                        self.assertEqual((result["status"], result["restored"]), ("failed", False))
                        with (
                            patch.object(bundle.subprocess, "run", side_effect=git_only) as run,
                            self.assertRaises(bundle.Unaudited),
                        ):
                            bundle.native(variant, base / label, "claude", "codex")
                        self.assertEqual({call.args[0][0] for call in run.call_args_list}, {"git"})
                    self.assertFalse((base / label).exists(), "native created output first")

    def test_unsafe_members_are_refused_by_restoration(self):
        regular = (stat.S_IFREG | 0o644) << 16
        cases = {
            "parent": [("root/../escape", regular)],
            "absolute": [("/root/escape", regular)],
            "backslash": [("root\\..\\escape", regular)],
            "symlink": [("root/link", (stat.S_IFLNK | 0o777) << 16)],
            "directory": [("root/folder/", (stat.S_IFDIR | 0o755) << 16)],
            "top-level file": [("escape", regular)],
            "two roots": [("one/a", regular), ("two/b", regular)],
            "duplicate": [("root/a", regular), ("root/a", regular)],
        }
        for label, members in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as temporary:
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w") as archive, warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    for name, mode in members:
                        info = zipfile.ZipInfo(name)
                        info.external_attr = mode
                        archive.writestr(info, b"")
                with self.assertRaises(ValueError):
                    bundle.restore(buffer, Path(temporary) / "restored")
                self.assertEqual(list(Path(temporary).iterdir()), [])


class PortableSkill(unittest.TestCase):
    def test_checkout_has_one_skill_source_a_portable_tree_and_identical_licence(self):
        self.assertEqual((ROOT / ".agents/skills/research-pod").resolve(), SKILL.resolve())
        names = [item["path"] for item in bundle.inventory(ROOT)["files"]]
        derived = "plugins/research-pods-claude-directory/skills/research-pod/SKILL.md"
        self.assertEqual(
            sorted(n for n in names if n.endswith("SKILL.md")),
            sorted([bundle.SKILL + "/SKILL.md", derived]),
            "a skill outside the full plugin and its audited directory profile",
        )
        self.assertEqual(
            (ROOT / bundle.PLUGIN / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes()
        )
        self.assertEqual(bundle.problems(ROOT, VERSION), [])

    def test_references_outside_the_skill_or_missing_are_rejected(self):
        leaves, missing = "leaves the skill directory", "is missing"
        cases = {
            "[practice](../../../../docs/practice.md)": ("../../../../docs/practice.md", leaves),
            "[note](../../../../templates/POD.md)": ("../../../../templates/POD.md", leaves),
            "[guide](https://example.com/guide)": ("https://example.com/guide", leaves),
            "[gone](references/missing.md)": ("references/missing.md", missing),
            "[runtime](references/runtime.md#no-such-heading)": (
                "references/runtime.md#no-such-heading",
                "names a missing heading",
            ),
        }

        def checkout(base):
            """A source-like tree where escaping targets exist, as in the old checkout."""
            for name in ("docs/practice.md", "docs/development.md", "templates/POD.md"):
                (base / name).parent.mkdir(parents=True, exist_ok=True)
                (base / name).write_text("# Present only in a checkout\n")
            return shutil.copytree(SKILL, base / bundle.SKILL)

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            self.assertEqual(bundle.skill_problems(checkout(base / "clean")), [])
            for number, (link, (target, problem)) in enumerate(cases.items()):
                with self.subTest(link):
                    skill = checkout(base / str(number))
                    with (skill / "SKILL.md").open("a") as note:
                        note.write("\n" + link + "\n")
                    self.assertEqual(
                        bundle.skill_problems(skill), [f"SKILL.md: {target} {problem}"]
                    )
            nested = checkout(base / "nested")
            with (nested / "references/harness.md").open("a") as reference:
                reference.write("\n[development](../../../../../docs/development.md)\n")
                reference.write("\n```md\n[example only](../../docs/example.md)\n```\n")
            self.assertEqual(
                bundle.skill_problems(nested),
                [f"references/harness.md: ../../../../../docs/development.md {leaves}"],
            )
            linked = checkout(base / "linked")
            (linked / "references/practice.md").symlink_to(base / "linked/docs/practice.md")
            self.assertEqual(
                bundle.skill_problems(linked),
                ["references/practice.md: symbolic links are not portable"],
            )

    def test_manifest_catalog_and_version_drift_is_named(self):
        def json_edit(name, change):
            def apply(root):
                value = json.loads((root / name).read_text())
                change(value)
                (root / name).write_text(json.dumps(value))

            return apply

        claude, codex = bundle.MANIFESTS
        claude_catalog, codex_catalog = bundle.CATALOGS
        runtime = bundle.SKILL + "/references/runtime.md"
        cases = {
            f"{codex}: version is not": json_edit(codex, lambda v: v.update(version="0.2.0-rc.9")),
            "disagree on shared metadata": json_edit(claude, lambda v: v.update(license="BSD")),
            "must declare ./skills/": json_edit(codex, lambda v: v.pop("skills")),
            f"{claude_catalog}: needs one": json_edit(
                claude_catalog, lambda v: v["plugins"][0].update(source="./plugins/other")
            ),
            f"{codex_catalog}: needs one": json_edit(
                codex_catalog, lambda v: v["plugins"][0].update(version=VERSION)
            ),
            "both catalogs must be named": json_edit(codex_catalog, lambda v: v.update(name="x")),
            f"{runtime}: version is not": lambda root: (root / runtime).write_text(
                (root / runtime).read_text() + "\nRuntime version: `0.1.0`\n"
            ),
            "hooks/hooks.json: not a warranted surface": lambda root: (
                root / bundle.PLUGIN / "hooks/hooks.json"
            ).write_text("{}"),
            "hooks/x.json: not a reviewed plugin file": lambda root: (
                root / bundle.PLUGIN / "hooks/x.json"
            ).write_text("{}"),
            "unreadable manifest": lambda root: (root / claude).write_text("{"),
        }
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(bundle.problems(marketplace(Path(temporary) / "clean"), VERSION), [])
            for number, (expected, change) in enumerate(cases.items()):
                with self.subTest(expected):
                    root = marketplace(Path(temporary) / str(number))
                    change(root)
                    found = bundle.problems(root, VERSION)
                    self.assertTrue(any(expected in fault for fault in found), found)


class DirectoryUpload(unittest.TestCase):
    def test_upload_is_reproducible_codex_only_and_the_marketplace_keeps_claude_hooks(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            first = bundle.build_directory(base / "one")
            second = bundle.build_directory(base / "two")
            self.assertEqual(first["sha256"], second["sha256"], "upload is not reproducible")
            archive = base / "one" / first["archive"]
            self.assertEqual(bundle.verify_directory(archive)["status"], "passed")
            with zipfile.ZipFile(archive) as upload:
                names = sorted(upload.namelist())
            plugin = ROOT / bundle.PLUGIN
            expected = sorted(
                p.relative_to(plugin).as_posix()
                for p in plugin.rglob("*")
                if p.is_file()
                and not p.relative_to(plugin).as_posix().startswith(bundle.CLAUDE_ONLY)
            )
            self.assertEqual(names, expected)
            self.assertIn(".codex-plugin/plugin.json", names)
            self.assertIn(bundle.ICON, names)
            self.assertFalse([n for n in names if n.startswith(("hooks/", ".claude-plugin/"))])
            for name in names:
                with zipfile.ZipFile(archive) as upload:
                    self.assertEqual(upload.read(name), (plugin / name).read_bytes())
            market = bundle.build(base / "market")
            paths = [item["path"] for item in market["files"]]
            for kept in (bundle.HOOK_FILE, bundle.WRAPPER, ".claude-plugin/plugin.json"):
                self.assertIn(f"{bundle.PLUGIN}/{kept}", paths)

    def test_altered_wrapped_or_claude_bearing_upload_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            archive = base / "good" / bundle.build_directory(base / "good")["archive"]

            def hooks(info, data):
                yield info, data
                if info.filename == "LICENSE":
                    yield "hooks/claude-hooks.json", b"{}"

            def wrapped(info, data):
                info.filename = "research-pods/" + info.filename
                yield info, data

            def edited(info, data):
                yield info, data.replace(b"Desktop only", b"Works anywhere")

            for label, change in {"hooks": hooks, "wrapped": wrapped, "edited": edited}.items():
                with self.subTest(label):
                    variant = base / f"{label}.zip"
                    rewrite(archive, variant, change)
                    with patch.object(bundle, "restore", side_effect=AssertionError("extracted")):
                        result = bundle.verify_directory(variant)
                    self.assertEqual((result["status"], result["restored"]), ("failed", False))
        codex = json.loads((ROOT / bundle.MANIFESTS[1]).read_text())
        listed = ["LICENSE", "README.md", bundle.ICON, "skills/research-pod/SKILL.md"]
        self.assertEqual(bundle.upload_problems([*listed, ".codex-plugin/plugin.json"], codex), [])
        faults = bundle.upload_problems([*listed, "hooks/claude-hooks.json", ".mcp.json"], codex)
        for expected in (
            ".codex-plugin/plugin.json: required",
            "hooks/claude-hooks.json: not accepted",
            ".mcp.json: not accepted",
        ):
            self.assertTrue(any(expected in fault for fault in faults), faults)

    def test_listing_omissions_limits_and_icon_faults_are_named(self):
        claude, codex = bundle.MANIFESTS

        def json_edit(name, change):
            def apply(root):
                value = json.loads((root / name).read_text())
                change(value)
                (root / name).write_text(json.dumps(value))

            return apply

        def interface(change):
            return json_edit(codex, lambda v: change(v["interface"]))

        def icon(width, height, size=0):
            header = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR"
            data = header + width.to_bytes(4, "big") + height.to_bytes(4, "big")
            return lambda root: (root / bundle.PLUGIN / bundle.ICON).write_bytes(
                data + b"\0" * size
            )

        cases = {
            "interface.shortDescription must be text of at most 30": interface(
                lambda i: i.update(shortDescription="Measurement-first research pods")
            ),
            "interface.privacyPolicyURL must be a credential-free https": interface(
                lambda i: i.update(privacyPolicyURL="http://example.com/privacy")
            ),
            "interface.supportURL must be a credential-free https": interface(
                lambda i: i.update(supportURL="https://user:secret@example.com/support")
            ),
            "supportUrl differs from Codex interface.supportURL": json_edit(
                claude, lambda v: v.update(supportUrl="https://example.com/elsewhere")
            ),
            "interface.logo must be ./assets/icon.png": interface(
                lambda i: i.update(logo="../outside.png")
            ),
            "interface.composerIcon is missing": interface(lambda i: i.pop("composerIcon")),
            "interface.brandColor is unreviewed": interface(
                lambda i: i.update(brandColor="#10A37F")
            ),
            "interface.defaultPrompt needs 1-3 unique": interface(
                lambda i: i.update(defaultPrompt=["a", "b", "c", "d"])
            ),
            "requires_local_executor must be true": json_edit(
                codex, lambda v: v.pop("requires_local_executor")
            ),
            "icon is not a reviewed manifest field": json_edit(
                codex, lambda v: v.update(icon="./assets/icon.png")
            ),
            "icon must be ./assets/icon.png": json_edit(claude, lambda v: v.pop("icon")),
            "not square": icon(600, 400),
            "outside 512-2048": icon(48, 48),
            "exceeds": icon(600, 600, bundle.ICON_BYTES),
            "is not a PNG": lambda root: (root / bundle.PLUGIN / bundle.ICON).write_bytes(b"GIF8"),
            "README.md: needs at least 40 words": lambda root: (
                root / bundle.PLUGIN / bundle.README
            ).write_text("# Plugin\n\n```sh\n" + "word " * 80 + "\n```\nToo short.\n"),
            "assets/extra.png: not a reviewed plugin file": lambda root: (
                root / bundle.PLUGIN / "assets/extra.png"
            ).write_bytes(b"x"),
        }
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(bundle.problems(marketplace(Path(temporary) / "clean"), VERSION), [])
            for number, (expected, change) in enumerate(cases.items()):
                with self.subTest(expected):
                    root = marketplace(Path(temporary) / str(number))
                    change(root)
                    found = bundle.problems(root, VERSION)
                    self.assertTrue(any(expected in fault for fault in found), found)


class RuntimeGuidance(unittest.TestCase):
    def test_runtime_reference_matches_the_real_command(self):
        reference = (SKILL / "references/runtime.md").read_text()
        printed = re.findall(r"must print `([^`]+)`", reference)
        self.assertEqual(printed, [f"research-pods {VERSION}"])
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(cli("--version", cwd=temporary), printed[0] + "\n")
        named, missing = undocumented(reference)
        self.assertEqual(missing, [])
        self.assertEqual(
            {group for group, _ in named}, {"pod", "dashboard", "harness", "research", "science"}
        )
        fabricated = reference + "\n| Send a heartbeat | `dashboard` | `heartbeat` |\n"
        self.assertEqual(undocumented(fabricated)[1], ["dashboard heartbeat"])

    def test_harness_reference_runs_against_the_real_runtime(self):
        reference = (SKILL / "references/harness.md").read_text()
        spec = json.loads(re.search(r"```json\n(.*?)\n```", reference, re.S).group(1))
        commands = [
            shlex.split(line)
            for line in re.search(r"```sh\n(.*?)\n```", reference, re.S)
            .group(1)
            .replace("\\\n", " ")
            .splitlines()
        ]
        self.assertEqual(
            [argv[:3] for argv in commands],
            [["research-pods", "harness", a] for a in ("create", "check", "run")],
        )

        def attempt(base, label, task, science=None):
            project, pod = base / label / "task", base / label / "pod"
            project.mkdir(parents=True)
            value = json.loads(json.dumps(spec))
            value["science"].update(science or {})
            (project / "spec.json").write_text(json.dumps(value))
            for name, text in {"task.py": task, "check.py": CHECK, "data.csv": DATA}.items():
                (project / name).write_text(text)
            cli("pod", "init", pod, "--name", label, "--no-dashboard", cwd=base)
            exits = {"create": 0, "check": None, "run": None}
            results = {}
            for argv in commands:
                argv = [
                    str(pod) if a == "POD" else a.replace("/absolute/project/task", str(project))
                    for a in argv[1:]
                ]
                outcome = subprocess.run(
                    [sys.executable, "-m", "research_pods", *argv],
                    cwd=base,
                    env=ENVIRONMENT,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                self.assertIn(outcome.returncode, (0, 1, 3), outcome.stderr)
                exits[argv[1]] = outcome.returncode
                results[argv[1]] = json.loads(outcome.stdout)
            produced = list((pod / "runs").rglob("result.json"))
            return exits, results, produced

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            exits, results, produced = attempt(base, "documented", TASK)
            self.assertEqual((exits["check"], exits["run"]), (0, 0), results)
            self.assertEqual(results["run"]["status"], "pass")
            self.assertEqual([json.loads(p.read_text()) for p in produced], [{"difference": 3.0}])

            self.assertNotEqual(REVERSED, TASK)
            exits, results, produced = attempt(base, "control-reversed-groups", REVERSED)
            self.assertEqual((exits["check"], exits["run"], produced), (1, 1, []), results)
            self.assertIn("expected 3.0", json.dumps(results["check"]))

            exits, results, produced = attempt(base, "unknown-splits", TASK, {"splits": None})
            self.assertEqual((exits["check"], exits["run"], produced), (3, 3, []), results)
            self.assertEqual(results["run"]["status"], "not-assessed")


if __name__ == "__main__":
    unittest.main()
