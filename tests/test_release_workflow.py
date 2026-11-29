"""Contracts for the manual package-index release, checked without credentials or upload.

The release workflow is the only place a publishing token can be requested. These tests
read its structure and run the preflight guard and the package-index checks against
local fixtures, so a weakened guard, an unpinned action, a rebuilt artifact or a
description link that would break on the index fails here first.
"""

import copy
import fnmatch
import hashlib
import io
import json
import re
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import release_preflight
import verify_package_index

RELEASE = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
VERIFY = (ROOT / ".github/workflows/verify.yml").read_text(encoding="utf-8")
SETTINGS = json.loads((ROOT / "verification/repository-settings.json").read_text())
VERSION = (ROOT / "VERSION").read_text().strip()
SLUG = SETTINGS["repository"]
SHA = "a" * 40
PUBLISHERS = {"publish-testpypi": "testpypi", "publish-pypi": "pypi"}


def jobs(text):
    body = text.split("\njobs:\n", 1)[1]
    names = re.findall(r"^  ([A-Za-z0-9_-]+):\s*$", body, re.MULTILINE)
    blocks = re.split(r"^  [A-Za-z0-9_-]+:\s*$", body, flags=re.MULTILINE)[1:]
    return dict(zip(names, blocks, strict=True))


def triggers(text):
    """Keys directly under the single top-level block-style ``on:`` section, in order."""
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines) if line == "on:"]
    if len(starts) != 1:
        raise ValueError(f"expected one top-level block 'on:' section, found {len(starts)}")
    keys = []
    for line in lines[starts[0] + 1 :]:
        if line.strip() and not line[0].isspace():
            break
        key = re.match(r"  ([^\s#][^:]*):", line)
        if key:
            keys.append(key.group(1))
    return keys


class ReleaseWorkflowStructure(unittest.TestCase):
    def test_only_a_manual_dispatch_starts_a_release(self):
        self.assertEqual(triggers(RELEASE), ["workflow_dispatch"])
        self.assertRegex(RELEASE, r"options: \[testpypi, pypi\]")
        self.assertRegex(VERIFY, r"\n  workflow_call:\n")

    def test_trigger_extraction_sees_every_trigger_and_stops_at_the_next_section(self):
        gap = "\n" * 50_000
        workflow = (
            "name: x\non:\n  workflow_dispatch:\n    inputs: {}\n"
            f"{gap}  # comment\n   \n  push:\n    tags: ['v*']\n\npermissions: {{}}\n"
            "jobs:\n  pull_request:\n"
        )
        self.assertEqual(triggers(workflow), ["workflow_dispatch", "push"])
        self.assertEqual(triggers("on:\n" + gap), [])
        for invalid in ("on: [push]\n", "name: x\n", "on:\n  push:\non:\n  push:\n"):
            with self.subTest(workflow=invalid), self.assertRaises(ValueError):
                triggers(invalid)

    def test_publishing_tokens_exist_only_in_index_specific_environments(self):
        found = jobs(RELEASE)
        self.assertRegex(RELEASE, r"\npermissions: \{\}\n")
        self.assertEqual(set(found), {"verify", "preflight", *PUBLISHERS})
        for name, block in found.items():
            with self.subTest(job=name):
                writes = re.findall(r"^      ([a-z-]+): write\b", block, re.MULTILINE)
                if name in PUBLISHERS:
                    self.assertEqual(writes, ["id-token"])
                    self.assertIn(f"    environment:\n      name: {PUBLISHERS[name]}\n", block)
                    self.assertIn(f"if: inputs.target == '{PUBLISHERS[name]}'", block)
                    self.assertIn("needs: [preflight]", block)
                else:
                    self.assertEqual(writes, [])
                    self.assertIn("      contents: read\n", block)
                    self.assertNotIn("environment:", block)
        self.assertIn("uses: $/.github/workflows/verify.yml", found["verify"])
        self.assertIn("needs: [verify]", found["preflight"])

    def test_publishers_never_build_and_use_the_tested_bytes(self):
        found = jobs(RELEASE)
        for name in PUBLISHERS:
            block = found[name]
            with self.subTest(job=name):
                for forbidden in ("actions/checkout", "pip install", "-m build", "setup-python"):
                    self.assertNotIn(forbidden, block)
                self.assertIn("name: tested-distributions", block)
                self.assertIn("sha256sum --check --strict", block)
                self.assertIn("packages-dir: ${{ runner.temp }}/tested/distribution/dist/", block)
        self.assertIn("repository-url: https://test.pypi.org/legacy/", found["publish-testpypi"])
        self.assertNotIn("test.pypi.org/legacy", found["publish-pypi"])
        self.assertIn("tools/release_preflight.py", found["preflight"])
        self.assertIn("name: tested-distributions", VERIFY)

    def test_actions_are_pinned_and_the_publisher_is_the_allowlisted_sha(self):
        uses = re.findall(r"uses: ([^\s#]+)", RELEASE)
        allowed = SETTINGS["desired"]["selected_actions"]["patterns_allowed"]
        third_party = [u for u in uses if not u.startswith(("actions/", "$/"))]
        self.assertEqual(set(third_party), set(allowed))
        self.assertEqual(len(third_party), 2)
        for action in uses:
            with self.subTest(action=action):
                if action != "$/.github/workflows/verify.yml":
                    self.assertRegex(action, r"^[a-z-]+/[a-z-]+@[0-9a-f]{40}$")
        self.assertEqual(
            RELEASE.count("persist-credentials: false"), RELEASE.count("actions/checkout@")
        )

    def test_environment_policy_gates_exactly_the_publishing_jobs(self):
        desired = SETTINGS["desired"]["release_environments"]
        observed = SETTINGS["observed"]["release_environments"]
        names = set(PUBLISHERS.values())
        self.assertEqual(set(desired) - {"note"}, names)
        self.assertEqual(set(observed), names)
        for name in names:
            policy, seen = desired[name], observed[name]
            with self.subTest(environment=name):
                self.assertEqual(policy["required_reviewers"], [SLUG.split("/")[0]])
                self.assertIs(policy["can_admins_bypass"], False)
                self.assertEqual(policy["secrets"], [])
                rule = policy["deployment_policy"]
                self.assertIs(rule["protected_branches"], False)
                self.assertIs(rule["custom_branch_policies"], True)
                self.assertEqual(rule["custom_branches"], [])
                self.assertTrue(rule["custom_tags"])
                for tag in rule["custom_tags"]:
                    self.assertTrue(fnmatch.fnmatchcase(f"v{VERSION}", tag), tag)
                    self.assertFalse(fnmatch.fnmatchcase(VERSION, tag), tag)
                if seen["applied"]:
                    self.assertTrue(seen["protection_rules"])
                    self.assertIs(seen["can_admins_bypass"], False)
                    self.assertIsNotNone(seen["deployment_branch_policy"])

    def test_no_stored_credentials_dangerous_triggers_or_silent_failure(self):
        for forbidden in (
            "secrets.",
            "password:",
            "skip-existing",
            "pull_request",
            "continue-on-error",
            "|| true",
            "attestations: false",
        ):
            self.assertNotIn(forbidden, RELEASE)
        for line in RELEASE.splitlines():
            if "${{ inputs." in line:
                with self.subTest(line=line):
                    self.assertRegex(line, r"^\s+(?:[A-Z_]+:|if:) ")


def fixture(folder, version=VERSION, sha=SHA):
    """A downloaded tested-distributions artifact as release.yml lays it out."""
    root = Path(folder) / "tested"
    dist = root / "distribution/dist"
    dist.mkdir(parents=True)
    stem = f"research_pods-{release_preflight.python_version(version)}"
    files = {f"{stem}-py3-none-any.whl": b"wheel bytes", f"{stem}.tar.gz": b"sdist bytes"}
    digests = {}
    for name, data in files.items():
        (dist / name).write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
    wheel, sdist = files
    reports = {
        "report.json": {
            "status": "passed",
            "source": {"commit": sha, "git_dirty": False, "unchanged_during_checks": True},
            "checks": {"distribution": {"status": "passed"}, "package-index": {"status": "passed"}},
        },
        "distribution/report.json": {
            "status": "passed",
            "version": version,
            "distributions": [{"wheel": wheel, "sha256": digests[wheel]}],
            "sdist": {"name": sdist, "sha256": digests[sdist]},
        },
        "package-index.json": {
            "status": "passed",
            "version": version,
            "uploaded": False,
            "artifacts": digests,
        },
    }
    for name, value in reports.items():
        (root / name).write_text(json.dumps(value))
    return root


def context(**changes):
    value = {
        "event": {
            "repository": {
                "full_name": SLUG,
                "fork": False,
                "private": False,
                "visibility": "public",
            }
        },
        "event_name": "workflow_dispatch",
        "repository": SLUG,
        "ref": f"refs/tags/v{VERSION}",
        "target": "pypi",
        "typed_version": VERSION,
        "on_main": True,
    }
    value.update(changes)
    return value


def authorized_settings():
    settings = copy.deepcopy(SETTINGS)
    settings.update(private=False, package_publication_authorized=True)
    return settings


class ReleasePreflight(unittest.TestCase):
    def test_settings_require_public_visibility_and_explicit_authorization(self):
        for private in (False, True):
            for authorized in (False, True):
                settings = copy.deepcopy(SETTINGS)
                settings.update(private=private, package_publication_authorized=authorized)
                with self.subTest(private=private, authorized=authorized):
                    if not private and authorized:
                        release_preflight.authorize(context(), settings, VERSION)
                    else:
                        with self.assertRaisesRegex(
                            release_preflight.Refused, "authorized publication"
                        ):
                            release_preflight.authorize(context(), settings, VERSION)

    def test_complete_authorized_release_is_accepted(self):
        release_preflight.authorize(context(), authorized_settings(), VERSION)
        with tempfile.TemporaryDirectory() as folder:
            result = release_preflight.tested(fixture(folder), SHA, VERSION)
        self.assertEqual(set(result), {"wheel", "wheel_sha256", "sdist", "sdist_sha256"})

    def test_each_wrong_origin_or_intent_is_refused(self):
        repo = context()["event"]["repository"]
        cases = {
            "manual dispatch": context(event_name="push"),
            "Releases come only": context(repository="someone/research-pods"),
            "canonical repository": context(event={"repository": {**repo, "full_name": "x/y"}}),
            "from a fork": context(event={"repository": {**repo, "fork": True}}),
            "private or not public": context(event={"repository": {**repo, "private": True}}),
            "not public": context(event={"repository": {**repo, "visibility": "internal"}}),
            "Target must be": context(target="upload.example"),
            "Typed version": context(typed_version="9.9.9"),
            "Dispatch ref": context(ref="refs/heads/main"),
            "on main": context(on_main=False),
        }
        cases["Dispatch ref "] = context(ref=f"refs/tags/v{VERSION}-rc.1")
        for expected, value in cases.items():
            with (
                self.subTest(expected),
                self.assertRaisesRegex(release_preflight.Refused, expected.strip()),
            ):
                release_preflight.authorize(value, authorized_settings(), VERSION)
        unauthorized = {**authorized_settings(), "package_publication_authorized": False}
        with self.assertRaisesRegex(release_preflight.Refused, "authorized publication"):
            release_preflight.authorize(context(), unauthorized, VERSION)

    def test_failed_absent_or_foreign_evidence_is_refused(self):
        def edit(name, change):
            def apply(root):
                path = root / name
                value = json.loads(path.read_text())
                change(value)
                path.write_text(json.dumps(value))

            return apply

        cases = {
            "did not pass": edit("report.json", lambda v: v.update(status="incomplete")),
            "another commit": edit("report.json", lambda v: v["source"].update(commit="b" * 40)),
            "dirty": edit("report.json", lambda v: v["source"].update(git_dirty=True)),
            "Check package-index": edit("report.json", lambda v: v["checks"].pop("package-index")),
            "Distribution report": edit("distribution/report.json", lambda v: v.update(status="x")),
            "Package-index report": edit("package-index.json", lambda v: v.update(status="x")),
            "must not upload": edit("package-index.json", lambda v: v.update(uploaded=True)),
            "version mismatch": edit("package-index.json", lambda v: v.update(version="0.0.1")),
            "other artifacts": edit("package-index.json", lambda v: v.update(artifacts={})),
            "evidence missing": lambda root: (root / "package-index.json").unlink(),
            "found": lambda root: (root / "distribution/dist/extra.whl").write_bytes(b"x"),
            "differs from the tested": lambda root: next(
                (root / "distribution/dist").glob("*.whl")
            ).write_bytes(b"rebuilt"),
        }
        for expected, damage in cases.items():
            with tempfile.TemporaryDirectory() as folder:
                root = fixture(folder)
                damage(root)
                with (
                    self.subTest(expected),
                    self.assertRaisesRegex(release_preflight.Refused, expected),
                ):
                    release_preflight.tested(root, SHA, VERSION)


def wheel_and_sdist(folder, description, license="MIT"):
    version = release_preflight.python_version(VERSION)
    stem = f"research_pods-{version}"
    header = (
        f"Metadata-Version: 2.4\nName: research-pods\nVersion: {version}\n"
        f"Requires-Python: >=3.10\nLicense-Expression: {license}\n"
        "Description-Content-Type: text/markdown\n"
        + "".join(
            f"Project-URL: {label}, https://github.com/{SLUG}\n"
            for label in ("Repository", "Issues", "Documentation", "Security")
        )
        + "\n"
    ).encode()
    wheel = Path(folder) / f"{stem}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"{stem}.dist-info/METADATA", header + description.encode())
    sdist = Path(folder) / f"{stem}.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        data = header + description.encode()
        member = tarfile.TarInfo(f"{stem}/PKG-INFO")
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))
    return {wheel.name: wheel, sdist.name: sdist}


class PackageDescription(unittest.TestCase):
    def test_shipped_description_links_are_absolute_and_pinned_to_version(self):
        text = (ROOT / verify_package_index.DESCRIPTION).read_text(encoding="utf-8")
        self.assertEqual(verify_package_index.link_problems(text, VERSION), [])
        self.assertIn("beta", text)
        self.assertNotIn("](docs/", text)
        pyproject = (ROOT / "pyproject.toml").read_text()
        self.assertIn('readme = {file = "PYPI.md", content-type = "text/markdown"}', pyproject)

    def test_links_that_break_or_drift_on_the_index_are_named(self):
        tag = f"https://github.com/{SLUG}/blob/v{VERSION}"
        cases = {
            "[guide](docs/user-guide.md)": "not an absolute link",
            f"[guide](https://github.com/{SLUG}/blob/main/README.md)": "not an absolute link",
            f"[guide](https://github.com/{SLUG}/blob/v0.0.1/README.md)": "not an absolute link",
            "[guide](https://github.com/other/research-pods)": "not an absolute link",
            f"[guide](http://github.com/{SLUG}/blob/v{VERSION}/README.md)": "not an absolute",
            f"[gone]({tag}/docs/missing.md)": "names no product file",
            f"[up]({tag}/../outside.md)": "names no product file",
            f"[anchor]({tag}/README.md#no-such-heading)": "missing heading",
            f'<img src="https://raw.githubusercontent.com/{SLUG}/main/x.png">': "pinned to",
            "No links at all.": "has no links",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                problems = verify_package_index.link_problems(text, VERSION)
                self.assertTrue(any(expected in p for p in problems), problems)
        good = f"[readme]({tag}/README.md#get-started)\n\n```\n[x](relative.md)\n```\n"
        self.assertEqual(verify_package_index.link_problems(good, VERSION), [])

    def test_artifact_metadata_must_match_the_release_contract(self):
        text = (ROOT / verify_package_index.DESCRIPTION).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            artifacts = wheel_and_sdist(folder, text)
            self.assertEqual(verify_package_index.descriptions(artifacts, VERSION), text)
        with tempfile.TemporaryDirectory() as folder:
            artifacts = wheel_and_sdist(folder, text, license="GPL-3.0-only")
            with self.assertRaisesRegex(ValueError, "License-Expression"):
                verify_package_index.descriptions(artifacts, VERSION)
        with tempfile.TemporaryDirectory() as folder:
            artifacts = wheel_and_sdist(folder, "# Another description\n")
            with self.assertRaisesRegex(ValueError, "differ from PYPI.md"):
                verify_package_index.descriptions(artifacts, VERSION)

    def test_index_check_reads_only_the_recorded_tested_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            distribution = fixture(folder) / "distribution"
            artifacts, hashes = verify_package_index.tested_artifacts(distribution, VERSION)
            self.assertEqual(set(artifacts), set(hashes))
            next((distribution / "dist").glob("*.tar.gz")).write_bytes(b"rebuilt")
            with self.assertRaisesRegex(ValueError, "differs from the tested artifact"):
                verify_package_index.tested_artifacts(distribution, VERSION)


if __name__ == "__main__":
    unittest.main()
