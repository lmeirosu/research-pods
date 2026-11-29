"""Adverse fixtures for the compiled Zig repository linter and its Python facts collector.

Run through ``tools/verify_repository.py``, which supplies ``REPOSITORY_LINTER``.
Without that compiled binary the linter tests fail instead of skipping.
"""

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "repository_facts", ROOT / "tools/repository_facts.py"
)
FACTS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FACTS)

GUIDES = [
    f"docs/{name}.md"
    for name in (
        "architecture",
        "development",
        "getting-started",
        "harness",
        "observer",
        "practice",
        "records",
        "science",
        "feature-map",
        "index",
        "user-guide",
        "troubleshooting",
        "team-memory",
        "publishing",
        "privacy",
    )
]
BRAND_ASSETS = [
    "docs/assets/README.md",
    *(
        f"docs/assets/research-pods-{name}"
        for name in (
            "collaboration.gif",
            "collaboration.mp4",
            "poster.png",
            "question-to-plan.png",
            "evidence-to-decision.png",
            "dashboard.mp4",
            "dashboard.jpg",
            "dashboard.html",
        )
    ),
]
DECISIONS = [
    "adrs/0001-product-boundary.md",
    "adrs/0002-state-and-authority.md",
    "adrs/0003-scientific-revisions.md",
    "adrs/0004-persistence-and-publication.md",
    "adrs/0005-files-and-processes.md",
    "adrs/0006-scientific-contracts.md",
    "adrs/0007-verification-and-preservation.md",
    "adrs/0008-host-integration.md",
]
REQUIRED = [
    "README.md",
    "LICENSE",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "pyproject.toml",
    "MANIFEST.in",
    "VERSION",
    ".github/workflows/verify.yml",
    "src/research_pods/__main__.py",
    "src/research_pods/cli/__init__.py",
    "src/research_pods/resources/VERSION",
    "src/research_pods/web/assets/index.html",
    "src/research_pods/web/assets/THIRD-PARTY-LICENSES.txt",
    "verification/repository.zig",
    "tools/repository_facts.py",
    ".claude-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
    "plugins/research-pods/.claude-plugin/plugin.json",
    "plugins/research-pods/.codex-plugin/plugin.json",
    "plugins/research-pods/skills/research-pod/SKILL.md",
    *GUIDES,
    *BRAND_ASSETS,
    *DECISIONS,
]
PLUGIN_SURFACES = [
    ".agents/skills/research-pod",
    "plugins/research-pods/LICENSE",
    "plugins/research-pods/README.md",
    "plugins/research-pods/assets/icon.png",
    "plugins/research-pods/hooks/claude-hooks.json",
    "plugins/research-pods/hooks/claude-observe.sh",
    "plugins/research-pods/skills/research-pod/references/harness.md",
    "plugins/research-pods/skills/research-pod/references/runtime.md",
]
VERSIONS = [
    {"path": "VERSION", "value": "0.2.0-rc.1"},
    {"path": "src/research_pods/resources/VERSION", "value": "0.2.0-rc.1"},
    {"path": "dashboard/package.json", "value": "0.2.0-rc.1"},
]


def edge(source, target, module_level=True):
    path = "src/" + source.replace(".", "/") + ".py"
    return {
        "path": path,
        "line": 1,
        "source": source,
        "target": target,
        "module_level": module_level,
    }


def comment(path, text, line=3):
    return {"path": path, "line": line, "text": text}


CLEAN = {
    "schema_version": 1,
    "files": [*REQUIRED, *PLUGIN_SURFACES],
    "imports": [
        edge("research_pods.research.ledger", "research_pods.pod.registry"),
        edge("research_pods.science.paired", "numpy"),
        edge("research_pods.cli.science", "pandas", module_level=False),
    ],
    "comments": [
        comment("tools/pod_status.py", "#!/usr/bin/env python3", line=1),
        comment("src/research_pods/pod/runner.py", "# noqa: E402"),
        *(comment("tests/test_x.py", f"# reason {n}") for n in range(5)),
        *(comment("src/research_pods/pod/runner.py", f"# reason {n}") for n in range(2)),
    ],
    "path_mutations": [],
    "host_paths": [],
    "versions": VERSIONS,
}
HOST = "/" + "Users" + "/someone/"


class CompiledLinter(unittest.TestCase):
    def lint(self, value):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "facts.json"
            source.write_text(json.dumps(value))
            return subprocess.run(
                [os.environ["REPOSITORY_LINTER"], str(source)],
                capture_output=True,
                text=True,
                timeout=30,
            )

    def test_clean_contract_passes(self):
        result = self.lint(CLEAN)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 violation(s)", result.stdout)

    def test_each_independent_violation_is_named(self):
        cases = {
            "facts": {"schema_version": 2},
            "required product file": {"files": [f for f in REQUIRED if f != "MANIFEST.in"]},
            "required guide": {"files": [f for f in REQUIRED if f != "docs/records.md"]},
            "required decision record": {"files": REQUIRED[:-1]},
            "product boundary: archive/old-run.json": {
                "files": [*REQUIRED, "archive/old-run.json"]
            },
            "product boundary: .env": {"files": [*REQUIRED, ".env"]},
            "product boundary: examples/live-inquiries/recorded/A.md.txt": {
                "files": [*REQUIRED, "examples/live-inquiries/recorded/A.md.txt"]
            },
            "product boundary: START.md": {"files": [*REQUIRED, "START.md"]},
            "documentation surface: docs/VERIFICATION.md": {
                "files": [*REQUIRED, "docs/VERIFICATION.md"]
            },
            "documentation surface: adrs/0008-draft.md": {
                "files": [*REQUIRED, "adrs/0008-draft.md"]
            },
            "required guide: docs/user-guide.md": {
                "files": [f for f in REQUIRED if f != "docs/user-guide.md"]
            },
            "required brand asset: docs/assets/research-pods-collaboration.gif": {
                "files": [f for f in REQUIRED if not f.endswith("collaboration.gif")]
            },
            "required brand asset: docs/assets/README.md": {
                "files": [f for f in REQUIRED if f != "docs/assets/README.md"]
            },
            "documentation surface: docs/assets/research-pods-team.png": {
                "files": [*REQUIRED, "docs/assets/research-pods-team.png"]
            },
            "documentation surface: docs/assets/render_hive.swift": {
                "files": [*REQUIRED, "docs/assets/render_hive.swift"]
            },
            "documentation surface: docs/assets/hooks/hooks.json": {
                "files": [*REQUIRED, "docs/assets/hooks/hooks.json"]
            },
            "documentation surface: docs/drawings/research-pods-poster.png": {
                "files": [*REQUIRED, "docs/drawings/research-pods-poster.png"]
            },
            "documentation surface: docs/research-pods-poster.png": {
                "files": [*REQUIRED, "docs/research-pods-poster.png"]
            },
            "documentation surface: docs/user-guide/notes.md": {
                "files": [*REQUIRED, "docs/user-guide/notes.md"]
            },
            "product boundary: docs/assets/HANDOFF.md": {
                "files": [*REQUIRED, "docs/assets/HANDOFF.md"]
            },
            "agent surface: plugins/research-pods/hooks/hooks.json": {
                "files": [*REQUIRED, "plugins/research-pods/hooks/hooks.json"]
            },
            "agent surface: plugins/research-pods/assets/banner.png": {
                "files": [*REQUIRED, "plugins/research-pods/assets/banner.png"]
            },
            "agent surface: plugins/research-pods/.mcp.json": {
                "files": [*REQUIRED, "plugins/research-pods/.mcp.json"]
            },
            "agent surface: plugins/research-pods-claude-directory/hooks/hooks.json": {
                "files": [*REQUIRED, "plugins/research-pods-claude-directory/hooks/hooks.json"]
            },
            "agent surface: skills/research-pod/SKILL.md": {
                "files": [*REQUIRED, "skills/research-pod/SKILL.md"]
            },
            "agent surface: .claude/settings.json": {"files": [*REQUIRED, ".claude/settings.json"]},
            "required product file: plugins/research-pods/.codex-plugin/plugin.json": {
                "files": [f for f in REQUIRED if not f.endswith(".codex-plugin/plugin.json")]
            },
            "required product file: .agents/plugins/marketplace.json": {
                "files": [f for f in REQUIRED if f != ".agents/plugins/marketplace.json"]
            },
            "version disagreement: plugins/research-pods/.codex-plugin/plugin.json": {
                "versions": [
                    *VERSIONS,
                    {"path": "plugins/research-pods/.codex-plugin/plugin.json", "value": "0.1.0"},
                ]
            },
            "dependency direction": {
                "imports": [edge("research_pods.pod.runner", "research_pods.cli.pod")]
            },
            "tools.pod_dashboard": {
                "imports": [edge("research_pods.harness.execution", "tools.pod_dashboard")]
            },
            "-> research_pods.science": {
                "imports": [edge("research_pods.research.reading", "research_pods.science")]
            },
            "-> pandas": {
                "imports": [edge("research_pods.pod.registry", "pandas", module_level=False)]
            },
            "import-time sys.path mutation": {
                "path_mutations": [{"path": "src/research_pods/web/server.py", "line": 4}]
            },
            "host-specific absolute path": {"host_paths": [{"path": "docs/records.md", "line": 9}]},
            "version disagreement: dashboard/package.json": {
                "versions": [
                    *VERSIONS[:2],
                    {"path": "dashboard/package.json", "value": "0.1.0-beta.13"},
                ]
            },
            "canonical VERSION missing": {
                "versions": [{"path": "VERSION", "value": ""}, VERSIONS[1]]
            },
            "version sources": {"versions": VERSIONS[:1]},
            "comment budget: product 8/7": {
                "comments": [*CLEAN["comments"], comment("tests/test_y.py", "# one more")]
            },
            "runtime 3/2": {
                "comments": [
                    *CLEAN["comments"][:-3],
                    *(comment("src/research_pods/web/server.py", "# r") for _ in range(3)),
                ]
            },
        }
        for expected, change in cases.items():
            with self.subTest(expected=expected):
                result = self.lint({**CLEAN, **change})
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(expected, result.stdout)
                self.assertNotIn("0 violation(s)", result.stdout)

    def test_incomplete_or_unknown_facts_are_rejected(self):
        incomplete = {key: value for key, value in CLEAN.items() if key != "host_paths"}
        for value in (incomplete, {**CLEAN, "unreviewed": True}, {**CLEAN, "files": "README.md"}):
            with self.subTest(keys=sorted(value)):
                result = self.lint(value)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("0 violation(s)", result.stdout)


class FactsCollector(unittest.TestCase):
    def test_tokens_relative_imports_and_import_time_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = root / "src/research_pods/harness/task.py"
            module.parent.mkdir(parents=True)
            module.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "from ..pod import registry\n"
                'message = "# not a comment"\n'
                "# one ordinary comment\n"
                "sys.path.insert(0, 'x')\n"
                "def later():\n"
                "    import pandas\n"
                "    sys.path.append('y')\n"
            )
            notes = root / "docs/notes.md"
            notes.parent.mkdir(parents=True)
            notes.write_text("Portable /absolute/project path\nLeaked " + HOST + "work\n")
            (root / "VERSION").write_text("0.2.0-rc.1\n")
            names = [module.relative_to(root).as_posix(), "docs/notes.md", "VERSION"]
            (root / "MANIFEST.json").write_text(
                json.dumps({"files": [{"path": name} for name in names]})
            )
            value = FACTS.facts(root)
        self.assertEqual(
            [c["text"] for c in value["comments"]],
            ["#!/usr/bin/env python3", "# one ordinary comment"],
        )
        self.assertIn(
            {
                "path": "src/research_pods/harness/task.py",
                "line": 3,
                "source": "research_pods.harness.task",
                "target": "research_pods.pod.registry",
                "module_level": True,
            },
            value["imports"],
        )
        lazy = [item for item in value["imports"] if item["target"] == "pandas"]
        self.assertEqual([item["module_level"] for item in lazy], [False])
        self.assertEqual(
            value["path_mutations"], [{"path": "src/research_pods/harness/task.py", "line": 6}]
        )
        self.assertEqual(value["host_paths"], [{"path": "docs/notes.md", "line": 2}])
        self.assertEqual(value["versions"][0], {"path": "VERSION", "value": "0.2.0-rc.1"})
        self.assertEqual({item["value"] for item in value["versions"][1:]}, {""})

    def test_markdown_version_copy_needs_exactly_one_marker(self):
        name = "plugins/research-pods/skills/research-pod/references/runtime.md"
        marker = "Runtime version: `0.2.0-rc.1`\n"
        cases = {
            "one": (marker, "0.2.0-rc.1"),
            "absent": ("Version 0.2.0-rc.1 without the marker\n", ""),
            "repeated": (marker + "\n" + marker.replace("rc.1", "rc.2"), ""),
            "inline": ("See Runtime version: `0.2.0-rc.1` in prose\n", ""),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / name).parent.mkdir(parents=True)
                (root / name).write_text(text)
                (root / "VERSION").write_text("0.2.0-rc.1\n")
                (root / "MANIFEST.json").write_text(json.dumps({"files": [{"path": name}]}))
                found = {item["path"]: item["value"] for item in FACTS.facts(root)["versions"]}
                self.assertEqual(found[name], expected)

    def test_package_init_resolves_relative_imports_from_itself(self):
        self.assertEqual(
            FACTS.module_name("src/research_pods/pod/__init__.py"),
            ("research_pods.pod", "research_pods.pod"),
        )
        self.assertEqual(
            FACTS.module_name("src/research_pods/pod/runner.py"),
            ("research_pods.pod.runner", "research_pods.pod"),
        )


if __name__ == "__main__":
    unittest.main()
