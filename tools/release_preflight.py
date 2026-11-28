"""Refuse a package-index release unless every publication condition holds.

Run by ``.github/workflows/release.yml`` after the complete verification and before any
job that can request a publishing token. It accepts only a manual dispatch from the
canonical, public, non-fork repository whose committed settings authorize package
publication. The dispatch ref must be the ``v<VERSION>`` tag of a commit on ``main``,
and the typed version must equal VERSION. The verification and package-index reports
must have passed on that exact clean commit. The tested wheel and sdist must be the
only distributions, with the recorded SHA-256. It prints the names and hashes the
publishing job must match. It uses only the standard library and reads no credential.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from verify_distribution import python_version

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("testpypi", "pypi")
HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


class Refused(ValueError):
    """A publication condition does not hold."""


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def authorize(context, settings, version):
    """Check who, where and what is being released, before artifacts are considered."""
    slug = settings["repository"]
    event = context["event"]
    repo = event.get("repository") or {}
    require(context["event_name"] == "workflow_dispatch", "Only a manual dispatch may release")
    require(context["repository"] == slug, f"Releases come only from {slug}")
    require(repo.get("full_name") == slug, "Event repository is not the canonical repository")
    require(repo.get("fork") is False, "Refusing to release from a fork")
    require(
        repo.get("private") is False and repo.get("visibility") == "public",
        "Refusing to release while the repository is private or not public",
    )
    require(
        settings.get("private") is False and settings.get("package_publication_authorized") is True,
        "repository-settings.json does not record a public repository with authorized publication",
    )
    require(context["target"] in TARGETS, f"Target must be one of {TARGETS}")
    require(context["typed_version"] == version, f"Typed version is not VERSION {version}")
    require(context["ref"] == f"refs/tags/v{version}", f"Dispatch ref must be refs/tags/v{version}")
    require(context["on_main"], "Tagged commit is not on main")


def tested(artifacts, sha, version):
    """Return the tested wheel and sdist names with hashes, after checking every report."""
    reports = {}
    for name in ("report.json", "package-index.json", "distribution/report.json"):
        path = artifacts / name
        require(path.is_file(), f"Verification evidence missing: {name}")
        reports[name] = json.loads(path.read_text())
    run = reports["report.json"]
    source = run.get("source", {})
    checks = run.get("checks", {})
    require(run.get("status") == "passed", "Distribution verification did not pass")
    require(source.get("commit") == sha, "Verification ran on another commit")
    require(
        source.get("git_dirty") is False and source.get("unchanged_during_checks") is True,
        "Verification source was dirty or changed during checks",
    )
    for check in ("distribution", "package-index"):
        require(checks.get(check, {}).get("status") == "passed", f"Check {check} did not pass")
    built = reports["distribution/report.json"]
    index = reports["package-index.json"]
    require(built.get("status") == "passed", "Distribution report did not pass")
    require(index.get("status") == "passed", "Package-index report did not pass")
    require(index.get("uploaded") is False, "Package-index check must not upload")
    require(built.get("version") == version == index.get("version"), "Report version mismatch")
    stem = f"research_pods-{python_version(version)}"
    wheel, sdist = f"{stem}-py3-none-any.whl", f"{stem}.tar.gz"
    first = (built.get("distributions") or [{}])[0]
    recorded = {first.get("wheel"): first.get("sha256")}
    recorded[built.get("sdist", {}).get("name")] = built.get("sdist", {}).get("sha256")
    require(set(recorded) == {wheel, sdist}, f"Reports do not record {wheel} and {sdist}")
    require(index.get("artifacts") == recorded, "Package-index check saw other artifacts")
    dist = artifacts / "distribution/dist"
    present = sorted(p.name for p in dist.iterdir()) if dist.is_dir() else []
    require(present == sorted(recorded), f"Expected only {wheel} and {sdist}; found {present}")
    for name, digest in recorded.items():
        require(isinstance(digest, str) and HEX.fullmatch(digest), f"Bad hash for {name}")
        actual = hashlib.sha256((dist / name).read_bytes()).hexdigest()
        require(actual == digest, f"{name} differs from the tested artifact")
    return {
        "wheel": wheel,
        "wheel_sha256": recorded[wheel],
        "sdist": sdist,
        "sdist_sha256": recorded[sdist],
    }


def on_main(sha):
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", sha, "origin/main"], cwd=ROOT, check=False
    )
    return result.returncode == 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", required=True)
    parser.add_argument("--version", required=True, help="Version typed by the operator")
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args(argv)
    version = (ROOT / "VERSION").read_text().strip()
    settings = json.loads((ROOT / "verification/repository-settings.json").read_text())
    sha = os.environ.get("GITHUB_SHA", "")
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        context = {
            "event": event,
            "event_name": os.environ.get("GITHUB_EVENT_NAME"),
            "repository": os.environ.get("GITHUB_REPOSITORY"),
            "ref": os.environ.get("GITHUB_REF"),
            "target": args.target,
            "typed_version": args.version,
            "on_main": COMMIT.fullmatch(sha) is not None and on_main(sha),
        }
        authorize(context, settings, version)
        result = tested(args.artifacts.resolve(), sha, version)
    except (Refused, OSError, KeyError, ValueError) as exc:
        print(f"Release refused: {exc}", file=sys.stderr)
        return 1
    lines = [f"{key}={value}" for key, value in result.items()]
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
