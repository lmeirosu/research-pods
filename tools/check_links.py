"""Check product documentation links offline.

Supports the inline Markdown links and HTML href/src attributes used in this repo.
External URLs are inventoried, not fetched. Exit 1 means a current local target or
fragment is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class HTMLLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list) -> None:
        for name, value in attrs:
            if value and name in ("href", "src"):
                self.links.append(value)
            if value and (name == "id" or tag == "a" and name == "name"):
                self.ids.add(value)


def prose(source: str) -> str:
    return re.sub(r"(?ms)^```[^\n]*\n.*?^```[^\n]*", "", source)


def links(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        source = prose(source)
    parser = HTMLLinks()
    parser.feed(source)
    found = parser.links
    if path.suffix == ".md":
        found += re.findall(r'!?\[[^\]\n]*\]\(<?([^\s)>]+)>?(?:\s+"[^"]*")?\)', source)
    return found


def anchors(path: Path) -> set[str]:
    source = path.read_text(encoding="utf-8")
    parser = HTMLLinks()
    parser.feed(source)
    found = parser.ids
    if path.suffix == ".md":
        counts: dict[str, int] = {}
        for heading in re.findall(r"(?m)^#{1,6}\s+(.+?)\s*#*$", prose(source)):
            heading = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", heading)
            slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
            count = counts.get(slug, 0)
            found.add(f"{slug}-{count}" if count else slug)
            counts[slug] = count + 1
    return found


def audit(root: Path) -> dict:
    root = root.resolve()
    current, external, files, checked = [], set(), 0, 0
    sources = []
    for folder, directories, names in os.walk(root):
        directories[:] = sorted(
            name
            for name in directories
            if name
            not in (
                ".git",
                ".pod",
                "node_modules",
                ".verification",
                ".venv",
                ".venv-science",
                "build",
                "dist",
                "__pycache__",
            )
        )
        sources.extend(Path(folder) / name for name in sorted(names))
    for source in sources:
        rel = source.relative_to(root).as_posix()
        if (
            source.suffix not in (".md", ".html")
            or any(part in (".git", ".pod", "node_modules") for part in source.parts)
            or rel.startswith((".verification/", "build/", "dist/", ".venv/", ".venv-science/"))
            or source.is_symlink()
        ):
            continue
        files += 1
        for href in links(source):
            url = urlsplit(href)
            if url.scheme or url.netloc:
                if url.scheme in ("http", "https"):
                    external.add(href)
                continue
            checked += 1
            if (
                rel.startswith(("dashboard/", "src/research_pods/web/assets/"))
                and source.suffix == ".html"
                and url.path.startswith("/")
            ):
                target = (
                    root / "src/research_pods/web/assets" / unquote(url.path).lstrip("/")
                ).resolve()
            else:
                target = (source.parent / unquote(url.path)).resolve() if url.path else source
            problem = None
            if not target.is_relative_to(root):
                problem = "outside checkout; not portable"
            elif not target.exists():
                problem = "missing target"
            elif (
                url.fragment
                and target.suffix in (".md", ".html", ".svg")
                and unquote(url.fragment) not in anchors(target)
            ):
                problem = "missing fragment"
            if problem:
                item = {"source": rel, "link": href, "problem": problem}
                current.append(item)
    return {
        "status": "failed" if current else "passed",
        "documents": files,
        "local_links_checked": checked,
        "current_failures": current,
        "current_external_urls": sorted(external),
        "scope": "All product documentation paths and fragments. External URLs are inventoried, not fetched.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the complete JSON inventory")
    args = parser.parse_args()
    result = audit(ROOT)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"{result['status']}: {result['local_links_checked']} local links in "
        f"{result['documents']} documents; {len(result['current_failures'])} current failures."
    )
    for item in result["current_failures"]:
        print(f"{item['source']}: {item['link']} ({item['problem']})")
    print("External URLs need a separate network check. See docs/development.md for scope.")
    return int(bool(result["current_failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
