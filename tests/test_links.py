"""Regression cases for broken links that a fresh clone must expose."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_links", Path(__file__).resolve().parents[1] / "tools/check_links.py"
)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, path, content):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content)

    def test_missing_release_fails_in_current_readme(self):
        self.write("README.md", "[download](releases/missing.zip)")
        self.assertEqual(checker.audit(self.root)["status"], "failed")

    def test_verification_copies_do_not_change_documentation_scope(self):
        self.write(
            ".verification/attempt/evidence/measurement.md", "[original context](observations.json)"
        )
        self.write("build/lib/template.md", "[build copy](missing.md)")
        self.write("README.md", "[broken source link](missing.md)")
        failures = checker.audit(self.root)["current_failures"]
        self.assertEqual([entry["source"] for entry in failures], ["README.md"])

    def test_images_fragments_and_duplicate_headings(self):
        self.write(
            "README.md", "![art](art.svg) [one](guide.md#first-pod) [two](guide.md#first-pod-1)"
        )
        self.write("art.svg", "<svg/>")
        self.write("guide.md", "# First pod\n# First pod\n")
        self.assertEqual(checker.audit(self.root)["current_failures"], [])
        self.write("guide.md", "# Changed heading")
        self.assertEqual(len(checker.audit(self.root)["current_failures"]), 2)

    def test_html_assets_and_anchors(self):
        self.write(
            "index.html",
            '<a href="#start">Start</a><img src="missing.svg"><h2 id="start">Start</h2>',
        )
        issues = checker.audit(self.root)["current_failures"]
        self.assertEqual([x["link"] for x in issues], ["missing.svg"])

    def test_all_product_documents_require_valid_links(self):
        self.write("docs/foundations/snapshot.md", "[old](original.md)")
        self.write("README.md", "[broken](missing.md)")
        result = checker.audit(self.root)
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("historical_unresolved", result, "no link category is exempt")
        self.assertEqual(len(result["current_failures"]), 2)

    def test_examples_external_urls_and_nonportable_paths(self):
        self.write(
            "README.md",
            "```md\n[example](placeholder.md)\n```\n[web](https://example.com)\n[local](/tmp/local.md)",
        )
        result = checker.audit(self.root)
        self.assertEqual(len(result["current_failures"]), 1)
        self.assertEqual(result["current_external_urls"], ["https://example.com"])

    def test_archive_index_and_new_examples_are_not_exempt(self):
        self.write("archive/mock-validation-20261113/README.md", "[original](missing.md)")
        self.write("archive/README.md", "[broken navigation](missing.md)")
        self.write("examples/README.md", "[stale](../beta/20261113/run-01/POD.md)")
        result = checker.audit(self.root)
        self.assertNotIn("historical_unresolved", result, "no link category is exempt")
        self.assertEqual(
            {x["source"] for x in result["current_failures"]},
            {
                "archive/mock-validation-20261113/README.md",
                "archive/README.md",
                "examples/README.md",
            },
        )

    def test_dashboard_assets_checked_against_shipped_root(self):
        self.write(
            "src/research_pods/web/assets/index.html", '<script src="/assets/app.js"></script>'
        )
        self.write("dashboard/node_modules/package/README.md", "[vendor](missing.md)")
        self.assertEqual(len(checker.audit(self.root)["current_failures"]), 1)
        self.write("src/research_pods/web/assets/assets/app.js", "/* shipped */")
        self.assertEqual(checker.audit(self.root)["current_failures"], [])


if __name__ == "__main__":
    unittest.main()
