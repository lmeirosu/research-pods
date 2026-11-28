"""Structural contracts for the CI workflow, checked without a YAML library.

The workflow is the only automated release gate, so silent drift matters: a new
check that CI never runs, an aggregate that accepts a skipped job, an unpinned
action or a write permission would all pass unnoticed otherwise.
"""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
from verify_features import CHECKS

WORKFLOW = (ROOT / ".github/workflows/verify.yml").read_text(encoding="utf-8")
AGGREGATE = "release-checks"
PRIVATE_EXCLUSION = "!.verification/**/*-private/**"


def jobs(text):
    body = text.split("\njobs:\n", 1)[1]
    names = re.findall(r"^  ([A-Za-z0-9_-]+):\s*$", body, re.MULTILINE)
    blocks = re.split(r"^  [A-Za-z0-9_-]+:\s*$", body, flags=re.MULTILINE)[1:]
    return dict(zip(names, blocks, strict=True))


def upload_paths(block):
    """Return the `path` lines of each upload-artifact step in one job, or None if unparsed."""
    uploads = []
    for step in re.split(r"^      - ", block, flags=re.MULTILINE)[1:]:
        if not step.startswith("uses: actions/upload-artifact@"):
            continue
        match = re.search(
            r"^          path: (?:\|\n((?:            \S.*\n)+)|(\S.*)\n)", step, re.MULTILINE
        )
        if match is None:
            uploads.append(None)
        elif match.group(1):
            uploads.append([line.strip() for line in match.group(1).splitlines()])
        else:
            uploads.append([match.group(2).strip()])
    return uploads


class WorkflowContract(unittest.TestCase):
    def test_aggregate_requires_every_job(self):
        found = jobs(WORKFLOW)
        aggregate = found.pop(AGGREGATE)
        needs = re.search(r"needs: \[([^\]]+)\]", aggregate).group(1)
        self.assertEqual({name.strip() for name in needs.split(",")}, set(found))
        self.assertIn("if: always()", aggregate)
        expected = re.search(r"expected = \{([^}]+)\}", aggregate).group(1)
        self.assertEqual(set(re.findall(r'"([^"]+)"', expected)), set(found))
        self.assertIn('result != "success"', aggregate)
        settings = json.loads((ROOT / "verification/repository-settings.json").read_text())
        contexts = settings["desired"]["main_protection"]["required_status_checks"]["contexts"]
        self.assertEqual(contexts, [AGGREGATE])

    def test_ci_runs_every_defined_check_through_the_verifier(self):
        selected = set(re.findall(r"--check ([a-z0-9-]+)", WORKFLOW))
        self.assertEqual(selected - set(CHECKS), set(), "CI names an undefined check")
        self.assertEqual(set(CHECKS) - selected, set(), "a defined check never runs in CI")

    def test_actions_are_pinned_and_permissions_read_only(self):
        uses = re.findall(r"uses: ([^\s#]+)", WORKFLOW)
        self.assertTrue(uses)
        for action in uses:
            with self.subTest(action=action):
                self.assertRegex(action, r"^actions/[a-z-]+@[0-9a-f]{40}$")
        self.assertRegex(WORKFLOW, r"\npermissions:\n  contents: read\n")
        self.assertNotRegex(WORKFLOW, r":\s*write\b")
        for forbidden in (
            "pull_request_target",
            "secrets.",
            "id-token",
            "pypi",
            "twine",
            "gh release",
        ):
            self.assertNotIn(forbidden, WORKFLOW)
        self.assertEqual(
            WORKFLOW.count("persist-credentials: false"), WORKFLOW.count("actions/checkout@")
        )

    def test_downloaded_tools_are_checksum_verified(self):
        for url in re.findall(r"https://\S+", WORKFLOW):
            with self.subTest(url=url):
                self.assertTrue(url.endswith((".tar.xz", ".tar.gz", ".jar")), url)
        self.assertEqual(WORKFLOW.count("| sha256sum --check"), 3)
        self.assertIn(
            "gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz", WORKFLOW
        )
        self.assertIn("zig-x86_64-linux-0.17.1.tar.xz", WORKFLOW)
        self.assertIn("tlaplus/releases/download/v1.7.4/tla2tools.jar", WORKFLOW)
        verifier = (ROOT / "verification/tla/verify.py").read_text(encoding="utf-8")
        tlc = re.search(r"([0-9a-f]{64})  \$RUNNER_TEMP/tla2tools\.jar", WORKFLOW).group(1)
        self.assertIn(tlc, verifier)

    def test_security_scans_cover_history_and_locked_dependencies(self):
        security = jobs(WORKFLOW)["security"]
        self.assertIn("fetch-depth: 0", security)
        self.assertRegex(security, r"gitleaks\" git --redact")
        self.assertIn("--log-opts=--all", security)
        for recipe in (
            "environments/science/requirements.txt",
            "environments/quality/requirements.txt",
        ):
            self.assertIn(recipe, security)
        self.assertIn("pip-audit --strict", security)
        self.assertIn("npm --prefix dashboard audit --audit-level=low", security)
        for weakening in ("--ignore-vuln", "--baseline-path", "continue-on-error", "|| true"):
            self.assertNotIn(weakening, WORKFLOW)
        self.assertFalse((ROOT / ".gitleaksignore").exists())

    def test_every_artifact_upload_excludes_private_diagnostics(self):
        found = jobs(WORKFLOW)
        found.pop(AGGREGATE)
        parsed = 0
        for name, block in found.items():
            uploads = upload_paths(block)
            with self.subTest(job=name):
                self.assertTrue(uploads, "a verification job no longer uploads its evidence")
            for paths in uploads:
                with self.subTest(job=name, paths=paths):
                    self.assertIsNotNone(paths, "upload path is not in the reviewed format")
                    parsed += 1
                    *included, last = paths
                    self.assertEqual(last, PRIVATE_EXCLUSION, "exclusion must be the last path")
                    self.assertTrue(included, "upload selects nothing before the exclusion")
                    self.assertTrue(
                        all(p.startswith(".verification/") for p in included),
                        "every path before the exclusion selects under .verification/",
                    )
        self.assertEqual(parsed, WORKFLOW.count("uses: actions/upload-artifact@"))

    def test_supported_python_matrix(self):
        core = jobs(WORKFLOW)["core"]
        pairs = set(re.findall(r"- os: (\S+)\n\s+python: '([0-9.]+)'", core))
        self.assertEqual(
            pairs, {("ubuntu-24.04", "3.10"), ("ubuntu-24.04", "3.14"), ("macos-15", "3.12")}
        )
        requires = re.search(
            r'requires-python = ">=([0-9.]+)"', (ROOT / "pyproject.toml").read_text()
        )
        self.assertEqual(requires.group(1), "3.10")

    def test_tool_versions_have_one_pinned_source(self):
        pins = dict(
            line.split("==")
            for line in (ROOT / "environments/quality/requirements.txt").read_text().splitlines()
            if line and not line.startswith("#")
        )
        self.assertEqual(set(pins), {"build", "pip-audit", "ruff", "zizmor"})
        pyproject = (ROOT / "pyproject.toml").read_text()
        self.assertIn(f'required-version = "=={pins["ruff"]}"', pyproject)
        self.assertEqual(WORKFLOW.count("pip install -r environments/quality/requirements.txt"), 3)


if __name__ == "__main__":
    unittest.main()
