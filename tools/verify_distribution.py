"""Verify installed workflows from a wheel, optionally rebuilding from an sdist.

Every artifact is inspected before installation: the wheel may contain only the
packaged runtime and its metadata, without the brand artwork; the sdist only
tracked product files plus generated build metadata, including every brand asset
with the bytes listed in its ``MANIFEST.json``. Both must carry the canonical
VERSION. Exit 2 means the ``build`` frontend is unavailable, so the check is
reported as blocked.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_RESOURCES = (
    "research_pods/web/assets/index.html",
    "research_pods/resources/VERSION",
    "research_pods/web/assets/THIRD-PARTY-LICENSES.txt",
    "research_pods/resources/templates/POD.md",
)
PRIVATE_PARTS = {
    ".env",
    "__pycache__",
    ".DS_Store",
    "node_modules",
    ".verification",
    ".git",
    ".pod",
    "recorded",
}
PRIVATE_PREFIXES = (
    "archive/",
    "reviews/",
    "releases/",
    "framework/",
    "examples/science/runs/",
    "build/",
    "dist/",
)
SDIST_GENERATED = {"PKG-INFO", "setup.cfg"}
DOCUMENTATION_MEDIA = tuple(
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
)
PRERELEASE = {"alpha": "a", "beta": "b", "rc": "rc"}


def python_version(version):
    """Normalize the repository's semantic prerelease form, e.g. 0.2.0-rc.1 -> 0.2.0rc1."""
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:-(alpha|beta|rc)\.(\d+))?", version)
    if not match:
        raise ValueError(f"Unsupported VERSION form: {version!r}")
    release, label, number = match.groups()
    return release + (PRERELEASE[label] + number if label else "")


def private(name):
    parts = Path(name).parts
    return (
        bool(PRIVATE_PARTS.intersection(parts))
        or any(part.startswith(".env.") for part in parts)
        or name.endswith((".pyc", ".pyo"))
        or name.startswith(PRIVATE_PREFIXES)
    )


def committed_paths(root):
    """Paths in Git's index; untracked files, even unignored ones, are not product source."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached"], cwd=root, check=True, capture_output=True
    ).stdout
    return {os.fsdecode(name) for name in listed.split(b"\0") if name}


def command(argv, log, cwd):
    with log.open("wb") as stream:
        subprocess.run(
            argv,
            cwd=cwd,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            check=True,
            timeout=600,
        )


def science_recipe():
    """Exact tested transitive pins; the wheel's direct science extra must agree with them."""
    lines = (ROOT / "environments/science/requirements.txt").read_text().splitlines()
    return dict(line.lower().split("==", 1) for line in lines if line and not line.startswith("#"))


def inspect_wheel(wheel, version, tracked):
    expected = python_version(version)
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        metadata = next((n for n in names if n.endswith(".dist-info/METADATA")), None)
        if metadata is None:
            raise ValueError("Wheel has no METADATA")
        text = archive.read(metadata).decode()
        declared = re.search(r"^Version: (.+)$", text, re.MULTILINE)
        resource = (
            archive.read("research_pods/resources/VERSION").decode().strip()
            if ("research_pods/resources/VERSION" in names)
            else None
        )
    outside = [n for n in names if not n.startswith("research_pods/") and ".dist-info/" not in n]
    if outside or any(private(n) for n in names):
        raise ValueError(
            f"Wheel contains material outside the runtime contract: {outside or names}"
        )
    branding = {Path(n).name for n in DOCUMENTATION_MEDIA}
    media = [n for n in names if Path(n).name in branding]
    if media:
        raise ValueError(f"Wheel contains documentation artwork: {media}")
    untracked = [
        n
        for n in names
        if tracked is not None and n.startswith("research_pods/") and "src/" + n not in tracked
    ]
    if untracked:
        raise ValueError(f"Wheel contains files absent from the tracked source: {untracked[:20]}")
    missing = [n for n in REQUIRED_RESOURCES if n not in names]
    if missing:
        raise ValueError(f"Missing installed resources: {missing}")
    extras = dict(
        re.findall(
            r'^Requires-Dist: ([A-Za-z0-9_.-]+)==([^;\s]+); extra == "science"$', text, re.MULTILINE
        )
    )
    recipe = science_recipe()
    if not extras or any(recipe.get(name.lower()) != pin for name, pin in extras.items()):
        raise ValueError(
            f"Wheel science extra {extras} disagrees with environments/science/requirements.txt"
        )
    if not declared or declared.group(1) != expected or resource != version:
        found = declared.group(1) if declared else None
        raise ValueError(f"Wheel version {found}/{resource} does not match VERSION {version}")
    return {"files": len(names), "version": expected}


def documentation_assets(read):
    """Each brand file must ship with the exact bytes the sdist's source inventory lists."""
    listed = {
        item["path"]: item for item in json.loads(read("MANIFEST.json") or b"{}").get("files", [])
    }
    for name in DOCUMENTATION_MEDIA:
        data, item = read(name), listed.get(name)
        if item is None:
            raise ValueError(f"MANIFEST.json does not list documentation asset {name}")
        if data is None:
            raise ValueError(f"Sdist lacks documentation asset {name}")
        if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Documentation asset {name} differs from MANIFEST.json")
    return {"documentation_assets": len(DOCUMENTATION_MEDIA)}


def sdist_member(archive, name):
    try:
        member = archive.getmember(name)
    except KeyError:
        return None
    return archive.extractfile(member).read() if member.isfile() else None


def inspect_sdist(source, version, tracked):
    with tarfile.open(source) as archive:
        members = archive.getmembers()
    roots = {m.name.split("/", 1)[0] for m in members}
    if len(roots) != 1:
        raise ValueError("Expected one sdist project root")
    root = roots.pop()
    names = [m.name.split("/", 1)[1] for m in members if m.isfile()]
    if any(not (m.isdir() or m.isfile()) for m in members):
        raise ValueError("Unsupported sdist member type")
    extra = [
        n
        for n in names
        if n not in SDIST_GENERATED
        and ".egg-info/" not in n
        and (tracked is not None and n not in tracked)
    ]
    leaked = [n for n in names if private(n)]
    if extra or leaked:
        raise ValueError(
            f"Sdist contains untracked or private files: {sorted(set(extra + leaked))[:20]}"
        )
    if root != f"research_pods-{python_version(version)}":
        raise ValueError(f"Sdist root {root} does not match VERSION {version}")
    with tarfile.open(source) as archive:
        assets = documentation_assets(lambda name: sdist_member(archive, f"{root}/{name}"))
    return {"files": len(names), **assets}


def exercise(wheel, output, label, version, tracked):
    destination = output / label
    destination.mkdir()
    contents = inspect_wheel(wheel, version, tracked)
    environment = destination / "env"
    venv.EnvBuilder(with_pip=True).create(environment)
    python = environment / "bin/python"
    command(
        [str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)],
        destination / "install.log",
        destination,
    )
    probe = destination / "probe.py"
    shutil.copyfile(ROOT / "verification/installed_probe.py", probe)
    work = destination / "work"
    work.mkdir()
    command([str(python), "-I", str(probe)], destination / "workflows.log", work)
    result = json.loads((destination / "workflows.log").read_text().strip().splitlines()[-1])
    if result.get("installed_workflows") != "passed":
        raise ValueError("Installed workflow evidence missing")
    if result.get("runtime_version") != version:
        raise ValueError(
            f"Installed command reports {result.get('runtime_version')}, not {version}"
        )
    return {
        "wheel": wheel.name,
        "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
        **contents,
        **result,
    }


def extract_source(source, destination):
    destination.mkdir()
    with tarfile.open(source) as archive:
        for member in archive.getmembers():
            target = destination / member.name
            if not target.resolve().is_relative_to(destination.resolve()) or not (
                member.isdir() or member.isfile()
            ):
                raise ValueError("Unsupported or unsafe sdist member")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
    roots = list(destination.iterdir())
    if len(roots) != 1 or not (roots[0] / "pyproject.toml").is_file():
        raise ValueError("Expected one sdist project root")
    return roots[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--sdist", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--no-isolation", action="store_true", help="Build with installed setuptools (offline use)"
    )
    args = parser.parse_args(argv)
    if (args.wheel is None or args.sdist) and importlib.util.find_spec("build") is None:
        print("blocked: the 'build' package is unavailable; install build==1.6.1", file=sys.stderr)
        return 2
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    version = (ROOT / "VERSION").read_text().strip()
    tracked = committed_paths(ROOT) if (ROOT / ".git").exists() else None
    isolation = ["--no-isolation"] if args.no_isolation else []
    result = {"status": "incomplete", "version": version, "distributions": []}
    try:
        wheel = args.wheel.resolve() if args.wheel else None
        if wheel is None or args.sdist:
            build = output / "dist"
            kinds = [] if args.sdist else ["--wheel"]
            command(
                [
                    sys.executable,
                    "-m",
                    "build",
                    *isolation,
                    "--outdir",
                    str(build),
                    *kinds,
                    str(ROOT),
                ],
                output / "build.log",
                output,
            )
            wheel = next(build.glob("*.whl")) if wheel is None else wheel
        result["distributions"].append(exercise(wheel, output, "wheel", version, tracked))
        if args.sdist:
            source = next((output / "dist").glob("*.tar.gz"))
            result["sdist"] = {
                "name": source.name,
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "tracked_inventory_checked": tracked is not None,
                **inspect_sdist(source, version, tracked),
            }
            extracted = extract_source(source, output / "sdist-source")
            rebuilt = output / "rebuilt"
            command(
                [
                    sys.executable,
                    "-m",
                    "build",
                    *isolation,
                    "--wheel",
                    "--outdir",
                    str(rebuilt),
                    str(extracted),
                ],
                output / "sdist-build.log",
                output,
            )
            result["distributions"].append(
                exercise(next(rebuilt.glob("*.whl")), output, "sdist-wheel", version, tracked)
            )
        result["status"] = "passed"
    except (
        ValueError,
        OSError,
        StopIteration,
        subprocess.SubprocessError,
        tarfile.TarError,
        zipfile.BadZipFile,
    ) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        (output / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Installed distributions: {result['status']}; {output / 'report.json'}")
    if "error" in result:
        print(result["error"], file=sys.stderr)
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
