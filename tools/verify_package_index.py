"""Check the tested wheel and sdist as a package index will read them.

Reads only the artifacts that ``verify_distribution.py --sdist`` built, exercised and
hashed; nothing is rebuilt. Requires exactly that wheel and sdist with the recorded
SHA-256, the expected core metadata, a project description whose links are absolute
and pinned to the ``v<VERSION>`` tag, rendering by PyPI's renderer with every link
intact, and ``twine check --strict``. Nothing is uploaded. Exit 2 means twine or
readme-renderer is unavailable (install ``environments/release/requirements.txt``).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from email import message_from_bytes
from pathlib import Path
from urllib.parse import urlsplit

from check_links import HTMLLinks, anchors, prose
from verify_distribution import python_version

ROOT = Path(__file__).resolve().parents[1]
NAME = "research-pods"
DESCRIPTION = "PYPI.md"
LICENSE = "MIT"
MARKDOWN_LINK = re.compile(r'!?\[[^\]\n]*\]\(<?([^\s)>]+)>?(?:\s+"[^"]*")?\)')


def repository():
    settings = json.loads((ROOT / "verification/repository-settings.json").read_text())
    return settings["repository"]


def description_links(text):
    """Markdown and HTML link and image targets outside code blocks, in order."""
    source = prose(text)
    parser = HTMLLinks()
    parser.feed(source)
    return MARKDOWN_LINK.findall(source) + parser.links


def link_problems(text, version, root=ROOT, slug=None):
    """Return why each description link would break or drift on the package index."""
    slug = slug or repository()
    tag = f"v{version}"
    pinned = (
        f"https://github.com/{slug}/blob/{tag}/",
        f"https://raw.githubusercontent.com/{slug}/{tag}/",
    )
    found = description_links(text)
    problems = [] if found else ["description has no links"]
    for link in found:
        parts = urlsplit(link)
        if link == f"https://github.com/{slug}":
            continue
        prefix = next((p for p in pinned if link.startswith(p)), None)
        if parts.scheme != "https" or prefix is None:
            problems.append(f"not an absolute link pinned to {tag} in {slug}: {link}")
            continue
        path = parts.path.removeprefix(urlsplit(prefix).path)
        target = root / path
        if not path or ".." in Path(path).parts or not target.is_file():
            problems.append(f"pinned link names no product file: {link}")
        elif parts.fragment and parts.fragment not in anchors(target):
            problems.append(f"pinned link names a missing heading: {link}")
    return problems


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tested_artifacts(distribution, version):
    """The wheel and sdist recorded by a passed distribution report, with hashes rechecked."""
    report = json.loads((distribution / "report.json").read_text())
    if report.get("status") != "passed" or report.get("version") != version:
        raise ValueError("Distribution report did not pass for this VERSION")
    stem = f"research_pods-{python_version(version)}"
    first = (report.get("distributions") or [{}])[0]
    sdist = report.get("sdist", {})
    expected = {
        f"{stem}-py3-none-any.whl": first.get("sha256"),
        f"{stem}.tar.gz": sdist.get("sha256"),
    }
    recorded = {first.get("wheel"), sdist.get("name")}
    present = {p.name for p in (distribution / "dist").iterdir()}
    if present != set(expected) or recorded != set(expected):
        raise ValueError(f"Expected exactly {sorted(expected)}; found {sorted(present)}")
    for name, digest in expected.items():
        if not digest or sha256(distribution / "dist" / name) != digest:
            raise ValueError(f"{name} differs from the tested artifact recorded in report.json")
    return {name: distribution / "dist" / name for name in expected}, expected


def core_metadata(raw, version):
    message = message_from_bytes(raw)
    expected = {
        "Name": NAME,
        "Version": python_version(version),
        "License-Expression": LICENSE,
        "Description-Content-Type": "text/markdown",
    }
    pyproject = (ROOT / "pyproject.toml").read_text()
    expected["Requires-Python"] = re.search(r'requires-python = "([^"]+)"', pyproject).group(1)
    wrong = {k: message.get(k) for k, v in expected.items() if message.get(k) != v}
    if wrong:
        raise ValueError(f"Core metadata differs from the release contract: {wrong}")
    labels = {url.split(",", 1)[0] for url in message.get_all("Project-URL") or []}
    if not {"Repository", "Issues", "Documentation", "Security"} <= labels:
        raise ValueError(f"Missing project URLs: {sorted(labels)}")
    return message.get_payload(decode=True).decode("utf-8")


def descriptions(artifacts, version):
    wheel, sdist = (artifacts[n] for n in sorted(artifacts, key=lambda n: not n.endswith(".whl")))
    with zipfile.ZipFile(wheel) as archive:
        metadata = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        from_wheel = core_metadata(archive.read(metadata), version)
    with tarfile.open(sdist) as archive:
        member = archive.getmember(f"{sdist.name.removesuffix('.tar.gz')}/PKG-INFO")
        from_sdist = core_metadata(archive.extractfile(member).read(), version)
    source = (ROOT / DESCRIPTION).read_text(encoding="utf-8")
    if from_wheel.strip() != source.strip() or from_sdist.strip() != source.strip():
        raise ValueError(f"Artifact descriptions differ from {DESCRIPTION}")
    return source


def render(text):
    from readme_renderer.markdown import render as markdown

    html = markdown(text, variant="GFM")
    if html is None:
        raise ValueError("readme-renderer could not render the description")
    parser = HTMLLinks()
    parser.feed(html)
    lost = [link for link in description_links(text) if link not in parser.links]
    if lost:
        raise ValueError(f"Links removed by PyPI's renderer: {lost}")
    return len(parser.links)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, required=True, help="JSON report to create")
    parser.add_argument(
        "--distribution",
        type=Path,
        help="Output directory of verify_distribution.py --sdist (default: sibling distribution/)",
    )
    args = parser.parse_args(argv)
    if not all(importlib.util.find_spec(m) for m in ("twine", "readme_renderer", "comrak")):
        print(
            "blocked: install environments/release/requirements.txt (twine, readme-renderer[md])",
            file=sys.stderr,
        )
        return 2
    output = args.output.resolve()
    distribution = (args.distribution or output.parent / "distribution").resolve()
    version = (ROOT / "VERSION").read_text().strip()
    result = {"status": "incomplete", "version": version, "uploaded": False}
    try:
        artifacts, hashes = tested_artifacts(distribution, version)
        result["artifacts"] = hashes
        text = descriptions(artifacts, version)
        problems = link_problems(text, version)
        if problems:
            raise ValueError("; ".join(problems))
        result["rendered_links"] = render(text)
        twine = subprocess.run(
            [sys.executable, "-m", "twine", "check", "--strict", *map(str, artifacts.values())],
            capture_output=True,
            text=True,
            timeout=120,
        )
        result["twine_check"] = twine.stdout.strip().splitlines()
        if twine.returncode != 0:
            raise ValueError("twine check --strict failed: " + (twine.stdout + twine.stderr))
        if any(sha256(path) != hashes[name] for name, path in artifacts.items()):
            raise ValueError("An artifact changed during the check")
        result["status"] = "passed"
    except (
        ValueError,
        OSError,
        KeyError,
        StopIteration,
        tarfile.TarError,
        zipfile.BadZipFile,
    ) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Package index checks: {result['status']}; {output}")
    if "error" in result:
        print(result["error"], file=sys.stderr)
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
