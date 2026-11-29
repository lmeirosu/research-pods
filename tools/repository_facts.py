"""Extract syntax and inventory facts for the Zig repository-contract linter.

The collector reports what exists; ``verification/repository.zig`` decides what is
allowed. Python's own ``tokenize`` and ``ast`` modules supply comment and import
facts, so string contents are never mistaken for comments or imports.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import io
import json
import os
import re
import subprocess
import tokenize
from pathlib import Path

SCHEMA_VERSION = 1
RUNTIME_PREFIX = "src/research_pods/"
HOST_PATH = re.compile(r"/(?:Users|home)/[A-Za-z][\w.-]*/|/private/(?:tmp|var)/")
RUNTIME_VERSION = re.compile(r"^Runtime version: `([^`\n]+)`$", re.MULTILINE)
VERSION_COPIES = (
    ("src/research_pods/resources/VERSION", None),
    ("dashboard/package.json", ("version",)),
    ("dashboard/package-lock.json", ("version",)),
    ("dashboard/package-lock.json#packages", ("packages", "", "version")),
    ("plugins/research-pods/.claude-plugin/plugin.json", ("version",)),
    ("plugins/research-pods/.codex-plugin/plugin.json", ("version",)),
    ("plugins/research-pods/skills/research-pod/references/runtime.md", RUNTIME_VERSION),
    ("plugins/research-pods-claude-directory/.claude-plugin/plugin.json", ("version",)),
    (
        "plugins/research-pods-claude-directory/skills/research-pod/references/runtime.md",
        RUNTIME_VERSION,
    ),
)


def inventory(root: Path) -> list[str]:
    """Tracked and unignored paths from Git, or the saved source manifest without Git."""
    if (root / ".git").exists():
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            check=True,
            capture_output=True,
        ).stdout
        names = {os.fsdecode(name) for name in listed.split(b"\0") if name}
        return sorted(
            name for name in names if (root / name).exists() or (root / name).is_symlink()
        )
    manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
    return sorted(item["path"] for item in manifest["files"])


def module_name(path: str) -> tuple[str, str]:
    """Return the dotted module and the package used to resolve relative imports."""
    module = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
    if module.endswith(".__init__"):
        module = module.removesuffix(".__init__")
        return module, module
    return module, module.rsplit(".", 1)[0]


def import_facts(path: str, tree: ast.Module) -> list[dict]:
    module, package = module_name(path)
    top_level = {id(node) for node in tree.body}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            base = importlib.util.resolve_name(base, package) if node.level else base
            targets = [base, *(f"{base}.{alias.name}" for alias in node.names if alias.name != "*")]
        else:
            continue
        found.extend(
            {
                "path": path,
                "line": node.lineno,
                "source": module,
                "target": target,
                "module_level": id(node) in top_level,
            }
            for target in targets
        )
    return found


def path_mutations(path: str, tree: ast.Module) -> list[dict]:
    """``sys.path`` references executed at import time, outside functions and classes."""
    found = []
    pending = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "path"
            and isinstance(node.value, ast.Name)
            and node.value.id == "sys"
        ):
            found.append({"path": path, "line": node.lineno})
        pending.extend(ast.iter_child_nodes(node))
    return sorted(found, key=lambda item: item["line"])


def read_text(path: Path) -> str | None:
    raw = path.read_bytes()
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def version_value(root: Path, name: str, keys: tuple[str, ...] | re.Pattern | None) -> str:
    """A whole file, a JSON key path or a Markdown pattern's first group; empty when absent."""
    file = root / name.split("#", 1)[0]
    if not file.is_file():
        return ""
    text = file.read_text(encoding="utf-8")
    if keys is None:
        return text.strip()
    if isinstance(keys, re.Pattern):
        found = keys.findall(text)
        return found[0] if len(found) == 1 else ""
    value = json.loads(text)
    for key in keys:
        value = value.get(key, {}) if isinstance(value, dict) else {}
    return value if isinstance(value, str) else ""


def facts(root: Path) -> dict:
    """Collect schema-1 facts for every product path under ``root``."""
    root = root.resolve()
    files = inventory(root)
    imports, comments, mutations, host_paths = [], [], [], []
    for name in files:
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        text = read_text(path)
        if text is None:
            continue
        host_paths.extend(
            {"path": name, "line": number}
            for number, line in enumerate(text.splitlines(), 1)
            if HOST_PATH.search(line)
        )
        if not name.endswith(".py"):
            continue
        comments.extend(
            {"path": name, "line": token.start[0], "text": token.string}
            for token in tokenize.generate_tokens(io.StringIO(text).readline)
            if token.type == tokenize.COMMENT
        )
        if name.startswith(RUNTIME_PREFIX):
            tree = ast.parse(text, filename=name)
            imports.extend(import_facts(name, tree))
            mutations.extend(path_mutations(name, tree))
    versions = [{"path": "VERSION", "value": version_value(root, "VERSION", None)}]
    versions += [
        {"path": name, "value": version_value(root, name, keys)} for name, keys in VERSION_COPIES
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "files": files,
        "imports": imports,
        "comments": comments,
        "path_mutations": mutations,
        "host_paths": host_paths,
        "versions": versions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(facts(args.root), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
