"""Generate and audit the skills-only Claude plugin-directory source of Research Pods.

``plugins/research-pods-claude-directory`` delivers the same ``research-pods``
plugin to Anthropic's directory, whose portal accepts no hooks or scripts from an
unverified organization. It holds exactly seven regular files: the full plugin's
Claude manifest without ``hooks``; its licence, icon and harness reference
byte for byte; the skill and runtime reference derived from the full plugin by
the reviewed ``PROFILE`` replacements; and its own README. ``--write`` regenerates
the derived files. The default audits the actual files and checks that the full
marketplace plugin and the OpenAI directory upload still build. A pass is a local
source audit, not portal validation, approval or certification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit

import plugin_bundle as full
from check_links import anchors, links
from repository_facts import RUNTIME_VERSION, version_value
from source_manifest import ROOT

DIRECTORY = "plugins/research-pods-claude-directory"
MANIFEST = ".claude-plugin/plugin.json"
SKILL = "skills/research-pod"
FILES = (
    MANIFEST,
    "LICENSE",
    full.README,
    full.ICON,
    SKILL + "/SKILL.md",
    SKILL + "/references/harness.md",
    SKILL + "/references/runtime.md",
)
COPIED = ("LICENSE", full.ICON, SKILL + "/references/harness.md")
OMITTED_KEYS = ("hooks",)
COMPONENT_KEYS = (
    "hooks",
    "mcpServers",
    "lspServers",
    "commands",
    "agents",
    "skills",
    "outputStyles",
    "monitors",
    "settings",
    "userConfig",
    "channels",
    "dependencies",
)
COMPONENTS = (
    "hooks",
    "commands",
    "agents",
    "monitors",
    "mods",
    "bin",
    "scripts",
    "output-styles",
    ".mcp.json",
    "mcp.json",
    ".lsp.json",
    ".app.json",
    "settings.json",
    "package.json",
    "requirements.txt",
    "pyproject.toml",
)
FORBIDDEN_TEXT = {
    "dynamic shell context": re.compile(r"!`|^\s*```!", re.M),
    "permission skipping": re.compile(
        r"allowed-tools|dangerously-skip-permissions|bypassPermissions|--permission-mode"
    ),
    "hook instructions": re.compile(
        r"RESEARCH_PODS_(?:POD|AGENT|EXECUTABLE)|dashboard hook|CLAUDE_PLUGIN_ROOT"
        r"|claude-observe|claude-hooks"
    ),
}
REPOSITORY_DOCS = "https://github.com/lmeirosu/research-pods/blob/main/"
SKILL_OBSERVATION = (
    "the host you run in; Claude Code observation also needs the launch opt-in in\n"
    "[runtime](references/runtime.md#register-and-observe-a-session).",
    "the host you run in. This delivery has no hooks, so nothing observes a Claude\n"
    "Code session's lifecycle; see\n"
    "[runtime](references/runtime.md#register-and-observe-a-session).",
)
RUNTIME_CONTENTS = (
    "This skill and its plugins contain guidance and, for Claude Code only, the opt-in\n"
    "observation hook [below](#register-and-observe-a-session). Installing a plugin\n"
    "installs no Python package; without the opt-in the hook exits at once and starts\n"
    "no runtime.",
    "This skill and its Claude directory plugin contain guidance only: no hooks,\n"
    "scripts, servers or commands. Installing the plugin installs no Python package\n"
    "and starts no runtime.",
)
RUNTIME_OBSERVATION = (
    """Codex threads are observed by a running dashboard. Claude Code sessions are
observed only through the plugin's hooks, and only when the environment that
launches `claude` opts in for that one launch (not a shell profile):

```sh
RESEARCH_PODS_POD=/absolute/project/pod RESEARCH_PODS_AGENT=methods \\
RESEARCH_PODS_EXECUTABLE=/absolute/workspace/environments/pods/bin/research-pods claude
```

Hooks inherit the running `claude` process's environment: exporting these
variables in a Bash tool call does not opt the current session in, so start or
resume `claude` with them. Registration alone is not an opt-in.
`RESEARCH_PODS_EXECUTABLE` is the checked absolute path above; when unset the
hook uses `research-pods` from that environment's `PATH`. Without
`RESEARCH_PODS_POD` the hook exits quietly. With it, each event runs
`research-pods dashboard hook claude`, which keeps only the event kind,
session/prompt IDs and local receipt time for the registered session. It stores
no prompts or tool data, adds no context, approves nothing and never blocks work;
a missing runtime or rejected event is a short non-blocking notice.

`Stop` ends a turn (idle), `StopFailure` ends it with an API error and
`SessionEnd` ends the session (ended, never idle). Tool events refresh a running
turn. A receipt older than the pod's `max_age_seconds` (300 s by default) reads
unknown, and so does a session whose hooks never ran: plugin disabled, opt-in
absent, runtime missing or session unregistered. Check with
`research-pods dashboard snapshot /absolute/project/pod`. Receipts are same-user
observations, not consent, review or scientific acceptance.
""",
    """Codex threads are observed by a running dashboard. This Claude directory
delivery has no hooks, so nothing observes a Claude Code session's lifecycle.
Without hook receipts a registered Claude Code session reads unknown, and
`research-pods dashboard snapshot /absolute/project/pod` names
`hook_evidence_missing` for it. Receipts left in a reused pod by an earlier
full-plugin installation are history, not evidence that this delivery observed
the current session. Unknown is expected here, not a fault to repair: do not
report or simulate a session state, and do not add records only to change the
display.

What you record explicitly stays real. `dashboard run --owner` keeps a receipt of
each process you run through it, and `dashboard report` records a consequential
focus change you report. They show what ran and what was reported, not what the
session is doing. Receipts are same-user records, not consent, review or
scientific acceptance.
""",
)
PROFILE = {
    SKILL + "/SKILL.md": (SKILL_OBSERVATION,),
    SKILL + "/references/runtime.md": (RUNTIME_CONTENTS, RUNTIME_OBSERVATION),
}
SCOPE = (
    "Local source audit of the Claude directory profile: exact seven-file inventory, "
    "no symbolic links, executables or unreviewed components, manifest equal to the "
    "full plugin's without hooks, derived guidance, links, PNG icon and versions; the "
    "full marketplace plugin and the OpenAI directory upload still build. Organization "
    "verification, name collisions, security scanning and policy approval remain "
    "portal-only. This is not a portal result, approval or certification."
)


def expected_manifest(root=ROOT):
    """The full plugin's Claude manifest without the components this profile omits."""
    value = json.loads((root / full.MANIFESTS[0]).read_text())
    return {key: item for key, item in value.items() if key not in OMITTED_KEYS}


def derived(root, name):
    """Bytes ``name`` must have, or a drift message when a reviewed difference no longer applies."""
    source = (root / full.PLUGIN / name).read_bytes()
    if name not in PROFILE:
        return source, None
    text = source.decode()
    for number, (old, new) in enumerate(PROFILE[name], 1):
        if text.count(old) != 1:
            return None, (
                f"{full.PLUGIN}/{name}: source drift at profile difference {number}; "
                "review PROFILE in tools/claude_directory.py"
            )
        text = text.replace(old, new)
    return text.encode(), None


def png_problems(data):
    """Ways ``data`` is not one well-formed PNG: signature, chunk CRCs, IHDR first, IEND last."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return ["is not a PNG"]
    offset, kinds = 8, []
    while offset < len(data):
        if offset + 12 > len(data):
            return ["has a truncated chunk"]
        size = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8]
        end = offset + 12 + size
        if end > len(data):
            return ["has a truncated chunk"]
        if zlib.crc32(data[offset + 4 : end - 4]) != int.from_bytes(data[end - 4 : end], "big"):
            return [f"chunk {kind!r} fails its CRC"]
        kinds.append(kind)
        offset = end
        if kind == b"IEND":
            break
    if not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND":
        return ["needs IHDR first and IEND last"]
    if offset != len(data):
        return [f"carries {len(data) - offset} bytes after IEND"]
    return []


def inventory_problems(plugin):
    """Symbolic links, special files, unexpected or missing entries in the actual tree."""
    found, seen = [], set()
    folders = {parent.as_posix() for name in FILES for parent in Path(name).parents}
    if plugin.is_symlink() or not plugin.is_dir() or plugin.resolve() != plugin:
        return [f"{DIRECTORY}: must be a real directory"]
    entries = []
    for folder, directories, names in os.walk(plugin):
        entries += [Path(folder, item) for item in (*directories, *names)]
    for path in sorted(entries):
        name = path.relative_to(plugin).as_posix()
        where = f"{DIRECTORY}/{name}"
        component = name.split("/", 1)[0] in COMPONENTS or path.name in COMPONENTS
        if path.is_symlink():
            found.append(f"{where}: symbolic links are not accepted")
        elif path.is_dir():
            if name not in folders:
                kind = "unreviewed component" if component else "unexpected directory"
                found.append(f"{where}: {kind}")
        elif not path.is_file():
            found.append(f"{where}: not a regular file")
        elif name not in FILES:
            found.append(f"{where}: {'unreviewed component' if component else 'unexpected file'}")
        else:
            seen.add(name)
            if path.stat().st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH):
                found.append(f"{where}: executable permission is not accepted")
    for name in FILES:
        if name not in seen and not (plugin / name).is_symlink():
            found.append(f"{DIRECTORY}/{name}: required file is missing")
    return found


def text_problems(plugin):
    """Inline shell, permission skipping, hook instructions and executable headers in text."""
    found = []
    for name in FILES:
        path = plugin / name
        if name == full.ICON or path.is_symlink() or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            found.append(f"{DIRECTORY}/{name}: not UTF-8 text")
            continue
        if text.startswith("#!"):
            found.append(f"{DIRECTORY}/{name}: executable header is not accepted")
        for label, pattern in FORBIDDEN_TEXT.items():
            if pattern.search(text):
                found.append(f"{DIRECTORY}/{name}: {label} is not accepted")
    skill = plugin / SKILL / "SKILL.md"
    if skill.is_file() and not skill.is_symlink():
        head = skill.read_text().split("\n---\n", 1)[0].splitlines()[1:]
        keys = {line.split(":", 1)[0] for line in head}
        if keys != {"name", "description"}:
            found.append(
                f"{DIRECTORY}/{SKILL}/SKILL.md: front matter must hold only name and description"
            )
    return found


def readme_problems(root, plugin):
    """README length and links: credential-free HTTPS, repository documents and headings present."""
    path = plugin / full.README
    if path.is_symlink() or not path.is_file():
        return []
    found, where = [], f"{DIRECTORY}/{full.README}"
    if full.readme_words(path.read_text()) < full.README_WORDS:
        found.append(f"{where}: needs at least {full.README_WORDS} words outside code")
    for href in links(path):
        if not full.https(href):
            found.append(f"{where}: {href} must be a credential-free https URL")
        elif href.startswith(REPOSITORY_DOCS):
            url = urlsplit(href)
            target = root / unquote(url.path.removeprefix(urlsplit(REPOSITORY_DOCS).path))
            if not target.resolve().is_relative_to(root.resolve()) or not target.is_file():
                found.append(f"{where}: {href} names a missing repository file")
            elif url.fragment and unquote(url.fragment) not in anchors(target):
                found.append(f"{where}: {href} names a missing heading")
    return found


def manifest_problems(root, plugin, version):
    """Ways the directory manifest is unreadable, declares components or drifts from the full one."""
    where = f"{DIRECTORY}/{MANIFEST}"
    try:
        manifest = json.loads((plugin / MANIFEST).read_text())
        expected = expected_manifest(root)
    except (OSError, ValueError) as exc:
        return [f"{where}: unreadable manifest: {exc}"]
    if not isinstance(manifest, dict):
        return [f"{where}: must be a JSON object"]
    found = [f"{where}: declares component {key}" for key in COMPONENT_KEYS if key in manifest]
    if manifest != expected:
        found.append(f"{where}: differs from {full.MANIFESTS[0]} without hooks")
    if manifest.get("version") != version:
        found.append(f"{where}: version is not {version}")
    for key in full.CLAUDE_LINKS:
        if not full.https(manifest.get(key)):
            found.append(f"{where}: {key} must be a credential-free https URL")
    if manifest.get("icon") != "./" + full.ICON:
        found.append(f"{where}: icon must be ./{full.ICON}")
    return found


def problems(root=ROOT):
    """Every fault in the directory profile and the preserved full plugin; empty means none.

    Inventory faults end the audit before any profile file is read, so a rejected
    link or special file is never followed."""
    root, plugin = root.resolve(), root.resolve() / DIRECTORY
    version = (root / "VERSION").read_text().strip()
    found = inventory_problems(plugin)
    if found:
        return found
    found += text_problems(plugin) + readme_problems(root, plugin)
    found += manifest_problems(root, plugin, version)
    for name in [*COPIED, *PROFILE]:
        path = plugin / name
        expected, drift = derived(root, name)
        if drift:
            found.append(drift)
        elif path.is_file() and not path.is_symlink() and path.read_bytes() != expected:
            kind = "copy of" if name in COPIED else "profile of"
            found.append(f"{DIRECTORY}/{name}: not the reviewed {kind} the full plugin's file")
    if (plugin / "LICENSE").is_file() and (plugin / "LICENSE").read_bytes() != (
        root / "LICENSE"
    ).read_bytes():
        found.append(f"{DIRECTORY}/LICENSE: differs from the repository licence")
    icon = plugin / full.ICON
    if icon.is_file() and not icon.is_symlink():
        faults = png_problems(icon.read_bytes()) + full.icon_problems(icon)
        found += [f"{DIRECTORY}/{full.ICON} {fault}" for fault in faults]
    runtime = f"{DIRECTORY}/{SKILL}/references/runtime.md"
    if (root / runtime).is_file() and version_value(root, runtime, RUNTIME_VERSION) != version:
        found.append(f"{runtime}: Runtime version is not {version}")
    skill = plugin / SKILL
    if (skill / "SKILL.md").is_file():
        found += [f"{DIRECTORY}/{SKILL}/{fault}" for fault in full.skill_problems(skill)]
    found += [f"full plugin: {fault}" for fault in full.problems(root, version)]
    return found


def unsafe_targets(root):
    """Generated paths that are or pass through a link or non-directory, or share an inode."""
    found = []
    for name in (MANIFEST, *COPIED, *PROFILE):
        current, target = root, root / DIRECTORY / name
        for part in Path(DIRECTORY, name).parts:
            current = current / part
            where = current.relative_to(root).as_posix()
            if current.is_symlink():
                found.append(f"{where}: symbolic link")
                break
            if current != target and current.exists() and not current.is_dir():
                found.append(f"{where}: not a directory")
                break
        else:
            if target.exists() and (not target.is_file() or target.stat().st_nlink > 1):
                found.append(f"{target.relative_to(root).as_posix()}: not a single regular file")
    return sorted(set(found))


def write(root=ROOT):
    """Regenerate the manifest, copies and profile guidance from the full plugin; README is authored.

    Every output is computed and every target checked before the first write."""
    root = root.resolve()
    outputs = {MANIFEST: (json.dumps(expected_manifest(root), indent=2) + "\n").encode()}
    for name in [*COPIED, *PROFILE]:
        data, drift = derived(root, name)
        if drift:
            raise ValueError(drift)
        outputs[name] = data
    unsafe = unsafe_targets(root)
    if unsafe:
        raise ValueError("Refusing to write through " + "; ".join(unsafe))
    for name, data in outputs.items():
        (root / DIRECTORY / name).parent.mkdir(parents=True, exist_ok=True)
        (root / DIRECTORY / name).write_bytes(data)
    return [f"{DIRECTORY}/{name}" for name in outputs]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="regenerate the derived files")
    args = parser.parse_args(argv)
    try:
        if args.write:
            print("\n".join(f"wrote {name}" for name in write()))
        found = problems()
        preserved = {}
        if not found:
            _, _, marketplace = full.bundle()
            _, _, upload = full.directory_bundle()
            preserved = {
                "marketplace_archive_sha256": hashlib.sha256(marketplace).hexdigest(),
                "openai_directory_upload_sha256": hashlib.sha256(upload).hexdigest(),
            }
    except (OSError, ValueError, KeyError) as exc:
        found, preserved = [f"audit could not complete: {exc}"], {}
    report = {
        "schema_version": 1,
        "status": "failed" if found else "passed",
        "source": DIRECTORY,
        "files": list(FILES),
        "problems": found,
        "preserved": preserved,
        "scope": SCOPE,
    }
    print(json.dumps(report, indent=2))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
