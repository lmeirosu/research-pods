"""Build, verify and natively exercise the reproducible Research Pods agent-plugin archives.

The marketplace archive is one local marketplace for Claude Code and Codex: both
catalogs and the plugin root, byte-identical to the audited source inventory
(MANIFEST.json) with the canonical VERSION. It holds guidance, listing metadata and
icon, one Claude-only hook file named by the Claude manifest and its POSIX wrapper;
no Python runtime, servers or other executables. The directory archive is the
OpenAI plugin-directory upload: the same plugin root at the archive root without
the Claude manifest and hooks, which that directory does not accept. ``native``
drives the installed host CLIs in isolated homes and exits 2 (blocked) when either
host is unavailable; it is a maintainer check, not CI.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

from check_links import anchors, links
from repository_facts import VERSION_COPIES, version_value
from source_manifest import ROOT, inventory

PLUGIN = "plugins/research-pods"
SKILL = PLUGIN + "/skills/research-pod"
CATALOGS = (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json")
MANIFESTS = (PLUGIN + "/.claude-plugin/plugin.json", PLUGIN + "/.codex-plugin/plugin.json")
SHARED = ("name", "version", "description", "author", "homepage", "repository", "license")
ICON, README = "assets/icon.png", "README.md"
CLAUDE_LINKS = {
    "documentationUrl": None,
    "supportUrl": "supportURL",
    "privacyPolicyUrl": "privacyPolicyURL",
}
FIELDS = (
    {*SHARED, "displayName", "keywords", "hooks", "icon", *CLAUDE_LINKS},
    {*SHARED, "keywords", "skills", "interface", "requires_local_executor"},
)
INTERFACE_LIMITS = {
    "displayName": 30,
    "shortDescription": 30,
    "longDescription": 4000,
    "developerName": 80,
    "category": 80,
    "websiteURL": 1024,
    "supportURL": 1024,
    "privacyPolicyURL": 1024,
    "composerIcon": 1024,
    "logo": 1024,
}
INTERFACE = {*INTERFACE_LIMITS, "capabilities", "defaultPrompt"}
ICON_SIDES, ICON_BYTES = (512, 2048), 2 * 1024 * 1024
README_WORDS = 40
HOOK_FILE, WRAPPER = "hooks/claude-hooks.json", "hooks/claude-observe.sh"
REVIEWED = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    "LICENSE",
    HOOK_FILE,
    WRAPPER,
    README,
    ICON,
)
CLAUDE_ONLY = (".claude-plugin/", "hooks/")
UNWARRANTED = (
    "hooks/hooks.json",
    "bin",
    "agents",
    "commands",
    "monitors",
    ".mcp.json",
    "mcp.json",
    ".app.json",
    ".lsp.json",
)
HOOK_HANDLER = {
    "type": "command",
    "command": "/bin/sh",
    "args": ["${CLAUDE_PLUGIN_ROOT}/" + WRAPPER],
}
HOOK_TIMEOUTS = {
    "SessionStart": 5,
    "UserPromptSubmit": 5,
    "PostToolUse": 5,
    "PostToolUseFailure": 5,
    "Stop": 5,
    "StopFailure": 5,
    "SessionEnd": 1,
}
BACKGROUND = ("PostToolUse", "PostToolUseFailure")
PLUGIN_ID = "research-pods@research-pods"
STAMP = (1980, 1, 1, 0, 0, 0)
OVERRIDES = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
)


def bundled(path):
    return path in CATALOGS or path.startswith(PLUGIN + "/")


def audited(root=ROOT):
    """VERSION and bundle entries, refusing drift between MANIFEST.json and the tree."""
    saved = json.loads((root / "MANIFEST.json").read_text())
    current = inventory(root)
    version = (root / "VERSION").read_text().strip()
    members = [item for item in current["files"] if bundled(item["path"])]
    if (
        saved.get("version") != version
        or [item for item in saved["files"] if bundled(item["path"])] != members
    ):
        raise ValueError("Bundle sources differ from MANIFEST.json; review and refresh it first")
    if any(item["kind"] != "file" for item in members):
        raise ValueError("Bundle sources must be regular files, not symlinks")
    return version, members


def skill_problems(skill):
    """Escaping or missing links, symbolic links and bad front matter in a standalone skill."""
    skill, found = skill.resolve(), []
    if not (skill / "SKILL.md").is_file():
        return ["SKILL.md is missing"]
    for path in sorted(skill.rglob("*")):
        if path.is_symlink():
            found.append(f"{path.relative_to(skill)}: symbolic links are not portable")
    for document in sorted(skill.rglob("*.md")):
        where = document.relative_to(skill)
        for href in links(document):
            url = urlsplit(href)
            target = (document.parent / unquote(url.path)).resolve() if url.path else document
            if url.scheme or url.netloc or not target.is_relative_to(skill):
                found.append(f"{where}: {href} leaves the skill directory")
            elif not target.is_file():
                found.append(f"{where}: {href} is missing")
            elif url.fragment and unquote(url.fragment) not in anchors(target):
                found.append(f"{where}: {href} names a missing heading")
    head = (skill / "SKILL.md").read_text().split("\n---\n", 1)[0].splitlines()
    if head[:2] != ["---", "name: research-pod"] or not any(
        line.startswith("description: ") and len(line) > 13 for line in head
    ):
        found.append("SKILL.md: front matter must name research-pod and describe it")
    return found


def hook_problems(root, claude, codex):
    """Ways the manifests or native hooks could block, run something else, widen or reach Codex."""
    found, where = [], f"{PLUGIN}/{HOOK_FILE}"
    for name, manifest, fields in zip(MANIFESTS, (claude, codex), FIELDS, strict=True):
        for key in sorted(set(manifest) - fields):
            found.append(f"{name}: {key} is not a reviewed manifest field")
    if claude.get("hooks") != "./" + HOOK_FILE:
        found.append(f"Claude manifest must name only ./{HOOK_FILE} as hooks")
    try:
        config = json.loads((root / where).read_text())
        events = config["hooks"]
        groups = {event: list(value) for event, value in events.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [*found, f"{where}: unreadable hook configuration"]
    if set(config) - {"description", "hooks"}:
        found.append(f"{where}: only description and hooks are reviewed")
    for event in sorted(set(groups) ^ set(HOOK_TIMEOUTS)):
        found.append(f"{where}: {event} is {'missing' if event in HOOK_TIMEOUTS else 'unreviewed'}")
    for event in sorted(set(groups) & set(HOOK_TIMEOUTS)):
        entries = groups[event]
        if len(entries) != 1 or not isinstance(entries[0], dict) or set(entries[0]) != {"hooks"}:
            found.append(f"{where}: {event} needs one handler group without a matcher")
            continue
        handlers = entries[0]["hooks"]
        if (
            not isinstance(handlers, list)
            or len(handlers) != 1
            or not isinstance(handlers[0], dict)
        ):
            found.append(f"{where}: {event} needs exactly one handler")
            continue
        handler, limit = handlers[0], HOOK_TIMEOUTS[event]
        for key in sorted(set(handler) - {*HOOK_HANDLER, "timeout", "async"}):
            found.append(f"{where}: {event} sets unreviewed field {key}")
        if any(handler.get(key) != value for key, value in HOOK_HANDLER.items()):
            found.append(f"{where}: {event} must run only the bundled wrapper through /bin/sh")
        if handler.get("async", False) is not (event in BACKGROUND):
            found.append(f"{where}: {event} must {'' if event in BACKGROUND else 'not '}be async")
        timeout = handler.get("timeout")
        if type(timeout) not in (int, float) or not 0 < timeout <= limit:
            found.append(f"{where}: {event} timeout must be within {limit} s")
    return found


def https(value):
    """Whether ``value`` is a credential-free HTTPS URL within the listing limit."""
    if not isinstance(value, str) or len(value) > 1024:
        return False
    url = urlsplit(value)
    return url.scheme == "https" and bool(url.hostname) and "@" not in url.netloc


def icon_problems(path):
    """Ways an icon misses both directories' rules: square PNG, 512-2048 px, under 2 MiB."""
    try:
        data = path.read_bytes()
    except OSError:
        return ["is missing"]
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return ["is not a PNG"]
    width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    found = [] if width == height else [f"is {width} x {height}, not square"]
    if not ICON_SIDES[0] <= width <= ICON_SIDES[1]:
        found.append(f"side {width} px is outside {ICON_SIDES[0]}-{ICON_SIDES[1]}")
    if len(data) > ICON_BYTES:
        found.append(f"{len(data)} bytes exceeds {ICON_BYTES}")
    return found


def readme_words(text):
    """Words outside fenced code blocks, as the Claude directory counts them."""
    prose = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    return len(re.findall(r"[A-Za-z0-9][\w'-]*", prose))


def listing_problems(root, claude, codex):
    """Directory listing metadata that is missing, too long, unsafe or inconsistent."""
    found, plugin = [], root / PLUGIN
    claude_name, codex_name = MANIFESTS
    name = codex.get("name")
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)
        or (len(name) > 64)
    ):
        found.append(f"{codex_name}: name must be lowercase words joined by single hyphens")
    if not re.fullmatch(r"\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?", str(codex.get("version"))):
        found.append(f"{codex_name}: version must be an explicit semantic version")
    if codex.get("requires_local_executor") is not True:
        found.append(f"{codex_name}: requires_local_executor must be true (desktop only)")
    interface = codex.get("interface")
    if not isinstance(interface, dict):
        return [*found, f"{codex_name}: interface is missing"]
    for key in sorted(INTERFACE ^ set(interface)):
        found.append(
            f"{codex_name}: interface.{key} is {'missing' if key in INTERFACE else 'unreviewed'}"
        )
    for key, limit in INTERFACE_LIMITS.items():
        value = interface.get(key)
        if key in interface and (not isinstance(value, str) or not value or len(value) > limit):
            found.append(
                f"{codex_name}: interface.{key} must be text of at most {limit} characters"
            )
    capabilities, prompts = interface.get("capabilities"), interface.get("defaultPrompt")
    if (
        not isinstance(capabilities, list)
        or len(capabilities) > 20
        or not all(isinstance(item, str) and 0 < len(item) <= 120 for item in capabilities)
    ):
        found.append(f"{codex_name}: interface.capabilities needs at most 20 short labels")
    if (
        not isinstance(prompts, list)
        or not 0 < len(prompts) <= 3
        or len(set(map(str, prompts))) != len(prompts)
        or not all(isinstance(item, str) and 0 < len(item) <= 128 for item in prompts)
        or any("@" in item for item in prompts)
    ):
        found.append(f"{codex_name}: interface.defaultPrompt needs 1-3 unique prompts of 128")
    links = [(claude_name, key, claude.get(key)) for key in CLAUDE_LINKS]
    links += [
        (codex_name, f"interface.{key}", interface.get(key))
        for key in ("websiteURL", "supportURL", "privacyPolicyURL")
    ]
    for where, key, value in links:
        if not https(value):
            found.append(f"{where}: {key} must be a credential-free https URL")
    for key, twin in CLAUDE_LINKS.items():
        if twin and claude.get(key) != interface.get(twin):
            found.append(f"{claude_name}: {key} differs from Codex interface.{twin}")
    for where, key, value in (
        (claude_name, "icon", claude.get("icon")),
        (codex_name, "interface.composerIcon", interface.get("composerIcon")),
        (codex_name, "interface.logo", interface.get("logo")),
    ):
        if value != "./" + ICON:
            found.append(f"{where}: {key} must be ./{ICON}")
    found += [f"{PLUGIN}/{ICON} {fault}" for fault in icon_problems(plugin / ICON)]
    try:
        words = readme_words((plugin / README).read_text())
    except (OSError, UnicodeDecodeError):
        words = 0
    if words < README_WORDS:
        found.append(f"{PLUGIN}/{README}: needs at least {README_WORDS} words outside code")
    return found


def problems(root, version):
    """Portability faults in a marketplace tree; an empty list means none were found."""
    found = [f"{SKILL}/{fault}" for fault in skill_problems(root / SKILL)]
    for path in sorted((root / PLUGIN).rglob("*")):
        name = path.relative_to(root / PLUGIN).as_posix()
        guidance = path.is_relative_to(root / SKILL) and path.suffix == ".md"
        named = any(name == item or name.startswith(item + "/") for item in UNWARRANTED)
        if path.is_symlink() and not path.is_relative_to(root / SKILL):
            found.append(f"{path.relative_to(root)}: symbolic links are not portable")
        elif path.is_file() and name not in REVIEWED and not guidance and not named:
            found.append(f"{PLUGIN}/{name}: not a reviewed plugin file")
    for name in UNWARRANTED:
        if (root / PLUGIN / name).exists():
            found.append(f"{PLUGIN}/{name}: not a warranted surface for this plugin")
    for name in REVIEWED[2:]:
        if not (root / PLUGIN / name).is_file():
            found.append(f"{PLUGIN}/{name}: reviewed plugin file is missing")
    try:
        claude, codex, claude_catalog, codex_catalog = (
            json.loads((root / name).read_text()) for name in (*MANIFESTS, *CATALOGS)
        )
    except (OSError, ValueError) as exc:
        return [*found, f"unreadable manifest or catalog: {exc}"]
    found += hook_problems(root, claude, codex)
    found += listing_problems(root, claude, codex)
    if any(claude.get(key) != codex.get(key) for key in SHARED) or claude.get("name") != (
        "research-pods"
    ):
        found.append("plugin manifests disagree on shared metadata")
    if codex.get("skills") != "./skills/":
        found.append("Codex manifest must declare ./skills/")
    copies = [(name, keys) for name, keys in VERSION_COPIES if name.startswith(PLUGIN + "/")]
    for name, keys in copies:
        if version_value(root, name, keys) != version:
            found.append(f"{name}: version is not {version}")
    entries = (claude_catalog.get("plugins"), codex_catalog.get("plugins"))
    expected = ("./" + PLUGIN, {"source": "local", "path": "./" + PLUGIN})
    for catalog, entry, source in zip(CATALOGS, entries, expected, strict=True):
        if (
            not isinstance(entry, list)
            or len(entry) != 1
            or entry[0].get("name") != "research-pods"
            or entry[0].get("source") != source
            or "version" in entry[0]
        ):
            found.append(f"{catalog}: needs one unversioned research-pods entry at ./{PLUGIN}")
    if claude_catalog.get("name") != "research-pods" or codex_catalog.get("name") != (
        "research-pods"
    ):
        found.append("both catalogs must be named research-pods")
    return found


def archive_name(version):
    return f"research-pods-agent-plugins-{version}"


def bundle(root=ROOT):
    """VERSION, members and the deterministic archive bytes for the audited, portable tree."""
    version, members = audited(root)
    faults = problems(root, version)
    if faults:
        raise ValueError("Unportable plugin tree: " + "; ".join(faults))
    prefix, buffer = archive_name(version), io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as output:
        for item in members:
            data = (root / item["path"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError(f"{item['path']} changed while bundling")
            info = zipfile.ZipInfo(f"{prefix}/{item['path']}", STAMP)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            output.writestr(info, data, zipfile.ZIP_STORED)
    return version, members, buffer.getvalue()


def build(output, root=ROOT):
    """Write the archive and its report into a new directory; refuse an unportable tree."""
    version, members, data = bundle(root)
    output.mkdir(parents=True)
    archive = output / f"{archive_name(version)}.zip"
    with archive.open("xb") as stream:
        stream.write(data)
    report = {
        "schema_version": 1,
        "archive": archive.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "version": version,
        "files": [{key: item[key] for key in ("path", "bytes", "sha256")} for item in members],
        "scope": "Byte-identical audited catalogs and plugin root. No runtime is bundled.",
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


class Unaudited(ValueError):
    """The supplied archive bytes differ from the audited deterministic bundle."""


def authenticate(archive, root=ROOT):
    """Bytes of ``archive`` only when they equal the audited bundle; nothing is extracted first."""
    version, members, expected = bundle(root)
    wanted = hashlib.sha256(expected).hexdigest()
    if archive.stat().st_size != len(expected):
        raise Unaudited(f"Archive size differs from the audited bundle {wanted}; nothing was run")
    data = archive.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != wanted:
        raise Unaudited(f"Archive {found} is not the audited bundle {wanted}; nothing was run")
    return version, members, data


def restore(archive, destination, rooted=True):
    """Extract regular files; refuse links, traversal and duplicates, and with ``rooted``
    anything but exactly one root directory (returned), else return ``destination``."""
    with zipfile.ZipFile(archive) as source:
        members = source.infolist()
        seen = set()
        for info in members:
            parts = info.filename.split("/")
            if (
                not stat.S_ISREG(info.external_attr >> 16)
                or "\\" in info.filename
                or len(parts) < (2 if rooted else 1)
                or any(part in ("", ".", "..") for part in parts)
                or info.filename in seen
            ):
                raise ValueError(f"Unsupported archive member: {info.filename}")
            seen.add(info.filename)
        roots = {name.split("/", 1)[0] for name in seen}
        if rooted and len(roots) != 1:
            raise ValueError("Archive must contain exactly one root directory")
        destination.mkdir(parents=True)
        for info in members:
            target = destination.joinpath(*info.filename.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read(info))
    return destination / roots.pop() if rooted else destination


def verify(archive, root=ROOT):
    """Refuse bytes other than the audited bundle, then restore them outside the source."""
    try:
        version, members, data = authenticate(archive, root)
    except Unaudited as exc:
        return {"status": "failed", "reproduced": False, "restored": False, "reason": str(exc)}
    with tempfile.TemporaryDirectory(prefix="pod-plugin-verify-") as temporary:
        restored = restore(io.BytesIO(data), Path(temporary) / "restored")
        files = sorted(
            p.relative_to(restored).as_posix() for p in restored.rglob("*") if p.is_file()
        )
        result = {
            "archive_sha256": hashlib.sha256(data).hexdigest(),
            "reproduced": True,
            "restored": True,
            "root_matches_version": restored.name == archive_name(version),
            "files_match_source": files == [item["path"] for item in members]
            and all(
                hashlib.sha256((restored / item["path"]).read_bytes()).hexdigest() == item["sha256"]
                for item in members
            ),
            "problems": problems(restored, version),
        }
    result["status"] = (
        "passed"
        if result["root_matches_version"]
        and result["files_match_source"]
        and not result["problems"]
        else "failed"
    )
    return result


def directory_name(version):
    return f"research-pods-codex-directory-{version}"


def upload_problems(names, codex):
    """Ways an OpenAI directory upload listing could be refused or carry Claude-only parts."""
    found = []
    skills = [name for name in names if re.fullmatch(r"skills/[^/]+/SKILL\.md", name)]
    required = {".codex-plugin/plugin.json", "LICENSE", README, ICON}
    for name in sorted(required - set(names)):
        found.append(f"{name}: required in the directory upload")
    if not skills:
        found.append("skills/: the directory upload needs at least one skill")
    for name in names:
        if name.startswith(CLAUDE_ONLY) or any(
            name == item or name.startswith(item + "/") for item in UNWARRANTED
        ):
            found.append(f"{name}: not accepted in the OpenAI directory upload")
    interface = codex.get("interface") or {}
    for key in ("composerIcon", "logo"):
        value = interface.get(key)
        if not isinstance(value, str) or value.removeprefix("./") not in names:
            found.append(f"interface.{key}: names no file in the upload")
    if "hooks" in codex or "mcpServers" in codex or "apps" in codex:
        found.append(".codex-plugin/plugin.json: declares hooks, servers or apps")
    return found


def directory_bundle(root=ROOT):
    """VERSION, members and deterministic bytes of the OpenAI directory upload ZIP."""
    version, members = audited(root)
    faults = problems(root, version)
    if faults:
        raise ValueError("Unportable plugin tree: " + "; ".join(faults))
    prefix = PLUGIN + "/"
    chosen = [
        {**item, "path": item["path"][len(prefix) :], "source": item["path"]}
        for item in members
        if item["path"].startswith(prefix)
        and not item["path"][len(prefix) :].startswith(CLAUDE_ONLY)
    ]
    codex = json.loads((root / MANIFESTS[1]).read_text())
    faults = upload_problems([item["path"] for item in chosen], codex)
    if faults:
        raise ValueError("Unsubmittable directory upload: " + "; ".join(faults))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as output:
        for item in chosen:
            data = (root / item["source"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError(f"{item['source']} changed while bundling")
            info = zipfile.ZipInfo(item["path"], STAMP)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            output.writestr(info, data, zipfile.ZIP_STORED)
    return version, chosen, buffer.getvalue()


def build_directory(output, root=ROOT):
    """Write the OpenAI directory upload ZIP and its report into a new directory."""
    version, members, data = directory_bundle(root)
    output.mkdir(parents=True)
    archive = output / f"{directory_name(version)}.zip"
    with archive.open("xb") as stream:
        stream.write(data)
    report = {
        "schema_version": 1,
        "archive": archive.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "version": version,
        "files": [{key: item[key] for key in ("path", "bytes", "sha256")} for item in members],
        "scope": "OpenAI plugin directory upload in Codex format: the audited plugin root at "
        "the archive root, without the Claude manifest and Claude-only hooks. Desktop only.",
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def verify_directory(archive, root=ROOT):
    """Refuse bytes other than the audited directory upload, then restore and inspect them."""
    version, members, expected = directory_bundle(root)
    wanted, data = hashlib.sha256(expected).hexdigest(), archive.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != wanted:
        reason = f"Archive {found} is not the audited directory upload {wanted}; nothing was run"
        return {"status": "failed", "reproduced": False, "restored": False, "reason": reason}
    with tempfile.TemporaryDirectory(prefix="pod-plugin-directory-") as temporary:
        restored = restore(io.BytesIO(data), Path(temporary) / "restored", rooted=False)
        files = sorted(
            p.relative_to(restored).as_posix() for p in restored.rglob("*") if p.is_file()
        )
        codex = json.loads((restored / ".codex-plugin/plugin.json").read_text())
        result = {
            "archive_sha256": found,
            "version": version,
            "reproduced": True,
            "restored": True,
            "files_match_source": files == sorted(item["path"] for item in members),
            "problems": upload_problems(files, codex)
            + [f"{ICON} {fault}" for fault in icon_problems(restored / ICON)],
        }
    result["status"] = (
        "passed" if result["files_match_source"] and not result["problems"] else "failed"
    )
    return result


def codex_hooks(codex, cwd, environment):
    """Hooks an isolated Codex app-server lists for ``cwd``: JSON-RPC on stdio, no model call."""
    process = subprocess.Popen(
        [codex, "app-server"],
        cwd=cwd,
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    timer = threading.Timer(60, process.kill)
    timer.start()
    client = {"name": "research_pods_plugin_check", "title": "Research Pods", "version": "1"}
    pending = [
        [{"id": 1, "method": "initialize", "params": {"clientInfo": client}}],
        [
            {"method": "initialized", "params": {}},
            {"id": 2, "method": "hooks/list", "params": {"cwds": [str(cwd)]}},
        ],
    ]
    try:
        for messages in pending:
            process.stdin.write("".join(json.dumps(item) + "\n" for item in messages))
            process.stdin.flush()
            wanted = messages[-1]["id"]
            reply = next(
                (item for item in map(json.loads, process.stdout) if item.get("id") == wanted),
                None,
            )
            if reply is None or "result" not in reply:
                raise ValueError(f"Codex app-server gave no result for request {wanted}")
        return [hook for item in reply["result"]["data"] for hook in item["hooks"]]
    finally:
        timer.cancel()
        process.kill()
        process.wait()


def native(archive, output, claude, codex):
    """Validate and install the audited archive through each host CLI in isolated homes."""
    version, _, data = authenticate(archive)
    output.mkdir(parents=True)
    restored = restore(io.BytesIO(data), output / "restored")
    home, work = output / "home", output / "work"
    work.mkdir()
    environment = {key: value for key, value in os.environ.items() if key not in OVERRIDES}
    environment.update(
        HOME=str(home),
        CLAUDE_CONFIG_DIR=str(home / ".claude"),
        CODEX_HOME=str(home / ".codex"),
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
    )
    (home / ".codex").mkdir(parents=True)
    steps = {}

    def step(name, argv, check=None):
        result = subprocess.run(
            argv, cwd=work, env=environment, capture_output=True, text=True, timeout=180
        )
        (output / f"{name}.log").write_text(result.stdout + result.stderr)
        reason = None if result.returncode == 0 else f"exit {result.returncode}"
        if reason is None and check is not None:
            reason = check(result.stdout)
        steps[name] = {"status": "failed" if reason else "passed", "reason": reason}
        return result.stdout

    def entry(stdout, key, value):
        found = [item for item in json.loads(stdout) if item.get(key) == value]
        return found[0] if len(found) == 1 else None

    plugin_root = str(restored / PLUGIN)
    cache = home / ".codex/plugins/cache/research-pods/research-pods" / version
    for name, target in (("plugin", ROOT / PLUGIN), ("marketplace", ROOT), ("restored", restored)):
        step(f"claude-validate-{name}", [claude, "plugin", "validate", "--strict", str(target)])
    step(
        "claude-validate-directory-profile",
        [claude, "plugin", "validate", "--profile", "directory", "--strict", plugin_root],
    )
    step("claude-marketplace-add", [claude, "plugin", "marketplace", "add", str(restored)])
    step("claude-install", [claude, "plugin", "install", PLUGIN_ID])
    step(
        "claude-list",
        [claude, "plugin", "list", "--json"],
        lambda out: (
            None
            if (found := entry(out, "id", PLUGIN_ID))
            and found.get("version") == version
            and found.get("readFromFolder") == plugin_root
            else "installed plugin version or source folder differs"
        ),
    )
    hooks = f"Hooks ({len(HOOK_TIMEOUTS)})  {', '.join(HOOK_TIMEOUTS)}  "
    step(
        "claude-details",
        [claude, "plugin", "details", PLUGIN_ID],
        lambda out: (
            None
            if "Skills (1)  research-pod" in out and hooks in out
            else "skill or reviewed hooks not in inventory"
        ),
    )
    step("claude-uninstall", [claude, "plugin", "uninstall", PLUGIN_ID])
    step("claude-marketplace-remove", [claude, "plugin", "marketplace", "remove", "research-pods"])
    step(
        "claude-list-after",
        [claude, "plugin", "list", "--json"],
        lambda out: None if entry(out, "id", PLUGIN_ID) is None else "plugin still listed",
    )

    def codex_round(label, market, source):
        """Install from ``market`` in Codex, compare its cache with ``source``, then remove it."""
        step(f"{label}-marketplace-add", [codex, "plugin", "marketplace", "add", str(market)])
        step(
            f"{label}-add",
            [codex, "plugin", "add", PLUGIN_ID, "--json"],
            lambda out: (
                None
                if json.loads(out).get("installedPath") == str(cache)
                and json.loads(out).get("version") == version
                else "cache path or version differs"
            ),
        )
        steps[f"{label}-cache-identical"] = {
            "status": "passed"
            if cache.is_dir()
            and sorted(p.relative_to(cache) for p in cache.rglob("*"))
            == sorted(p.relative_to(source) for p in source.rglob("*"))
            and all(
                p.read_bytes() == (cache / p.relative_to(source)).read_bytes()
                for p in source.rglob("*")
                if p.is_file()
            )
            else "failed"
        }
        try:
            listed = [i for i in codex_hooks(codex, work, environment) if PLUGIN_ID in str(i)]
            reason = f"Codex loads {len(listed)} plugin hook(s)" if listed else None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            reason = f"hooks/list unavailable: {exc}"
        steps[f"{label}-hooks-none"] = {
            "status": "failed" if reason else "passed",
            "reason": reason,
        }
        skill_line = f"research-pods/{version}/skills/research-pod/SKILL.md"
        prompt = step(
            f"{label}-skill-discovery",
            [codex, "debug", "prompt-input"],
            lambda out: (
                None
                if "research-pods:research-pod:" in out
                and skill_line in out
                and str(cache.parent.parent) in out
                else "installed skill not listed from the cache"
            ),
        )
        (output / f"{label}-skill-discovery.log").write_text(
            "\n".join(
                line for line in prompt.replace("\\n", "\n").splitlines() if "research-pod" in line
            )
            + "\n"
        )
        step(f"{label}-remove", [codex, "plugin", "remove", PLUGIN_ID, "--json"])
        step(
            f"{label}-marketplace-remove",
            [codex, "plugin", "marketplace", "remove", "research-pods"],
        )
        config = home / ".codex/config.toml"
        leftover = config.is_file() and "research-pods" in config.read_text()
        steps[f"{label}-clean-after"] = {
            "status": "failed" if leftover or cache.exists() else "passed"
        }

    codex_round("codex", restored, Path(plugin_root))
    _, _, upload = directory_bundle()
    market = output / "directory-marketplace"
    uploaded = restore(io.BytesIO(upload), market / PLUGIN, rooted=False)
    (market / CATALOGS[1]).parent.mkdir(parents=True)
    (market / CATALOGS[1]).write_bytes((ROOT / CATALOGS[1]).read_bytes())
    codex_round("codex-directory", market, uploaded)
    hosts = {}
    for host, binary in (("claude", claude), ("codex", codex)):
        found = subprocess.run(
            [binary, "--version"], cwd=work, env=environment, capture_output=True, text=True
        )
        hosts[host] = found.stdout.strip()
    report = {
        "schema_version": 1,
        "status": "passed"
        if all(item["status"] == "passed" for item in steps.values())
        else "failed",
        "version": version,
        "archive_sha256": hashlib.sha256(data).hexdigest(),
        "directory_archive_sha256": hashlib.sha256(upload).hexdigest(),
        "hosts": hosts,
        "steps": steps,
        "scope": "Native validation (strict, and Claude's local directory profile), isolated "
        "install, skill and hook inventories (Claude lists the reviewed hooks, Codex none), "
        "discovery listing and removal, for the marketplace archive and for the OpenAI "
        "directory upload installed through a local Codex marketplace. No model call, hook "
        "execution, live session, directory portal or real user profile is exercised.",
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("build").add_argument("--output", type=Path, required=True)
    actions.add_parser("verify").add_argument("archive", type=Path)
    actions.add_parser("directory").add_argument("--output", type=Path, required=True)
    actions.add_parser("verify-directory").add_argument("archive", type=Path)
    check = actions.add_parser("native")
    check.add_argument("archive", type=Path)
    check.add_argument("--output", type=Path, required=True)
    check.add_argument("--claude", default="claude")
    check.add_argument("--codex", default="codex")
    args = parser.parse_args(argv)
    try:
        if args.action == "build":
            result = build(args.output.resolve())
        elif args.action == "verify":
            result = verify(args.archive.resolve())
        elif args.action == "directory":
            result = build_directory(args.output.resolve())
        elif args.action == "verify-directory":
            result = verify_directory(args.archive.resolve())
        else:
            claude, codex = shutil.which(args.claude), shutil.which(args.codex)
            if not claude or not codex:
                print("blocked: Claude Code and Codex CLIs are both required", file=sys.stderr)
                return 2
            result = native(args.archive.resolve(), args.output.resolve(), claude, codex)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        print(f"Plugin bundle: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result.get("status", "passed") == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
