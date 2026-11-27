"""Independent native-wrapper probes; fake runtimes only, no host profile changes."""

import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/research-pods"
CANARY = "FAKE_PRIVATE_RUNTIME_OUTPUT"


class NativePluginAdversarialTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="native-plugin-validator-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.plugin = self.root / "moved plugin $(touch PLUGIN_EVAL)"
        shutil.copytree(PLUGIN, self.plugin)
        self.wrapper = self.plugin / "hooks/claude-observe.sh"
        self.wrapper.chmod(0o644)
        self.trace = self.root / "invoked.txt"
        self.runtime = self.root / "runtime $(touch RUNTIME_EVAL); with spaces"
        self.runtime.write_text(
            "#!/bin/sh\n"
            'printf "%s\\n" "$@" > "$TEST_TRACE"\n'
            'printf "%s\\n" "FAKE_PRIVATE_RUNTIME_OUTPUT"\n'
            'exit "${TEST_EXIT:-0}"\n'
        )
        self.runtime.chmod(0o700)
        self.env = {
            "PATH": str(self.root / "absent-bin"),
            "RESEARCH_PODS_POD": str(self.root / "opted-in-pod"),
            "RESEARCH_PODS_AGENT": "fake-registered-peer",
            "RESEARCH_PODS_EXECUTABLE": str(self.runtime),
            "TEST_TRACE": str(self.trace),
        }

    def invoke(self, env=None):
        return subprocess.run(
            ["/bin/sh", str(self.wrapper)],
            input=b'{"session_id":"fake-payload-canary"}\n',
            capture_output=True,
            cwd=self.root,
            env=self.env if env is None else env,
            timeout=2,
            check=False,
        )

    def test_no_opt_in_does_not_launch_runtime_read_stdin_or_produce_output(self):
        for value in (None, ""):
            with self.subTest(value=value):
                env = dict(self.env)
                if value is None:
                    env.pop("RESEARCH_PODS_POD")
                else:
                    env["RESEARCH_PODS_POD"] = value
                with subprocess.Popen(
                    ["/bin/sh", str(self.wrapper)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=self.root,
                    env=env,
                ) as process:
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
                        self.fail("An inactive hook waited for stdin or a runtime")
                    self.assertEqual(process.returncode, 0)
                    self.assertEqual(process.stdout.read(), b"")
                    self.assertEqual(process.stderr.read(), b"")
                self.assertFalse(self.trace.exists())
                self.assertFalse((self.root / "opted-in-pod").exists())

    def test_configured_command_handles_readonly_wrapper_and_literal_paths(self):
        manifest = json.loads((self.plugin / ".claude-plugin/plugin.json").read_text())
        config = json.loads((self.plugin / manifest["hooks"]).read_text())
        action = config["hooks"]["SessionStart"][0]["hooks"][0]
        command = [action["command"], *action["args"]]
        command = [part.replace("${CLAUDE_PLUGIN_ROOT}", str(self.plugin)) for part in command]
        result = subprocess.run(
            command,
            input=b"{}\n",
            capture_output=True,
            cwd=self.root,
            env=self.env,
            timeout=2,
            check=False,
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertEqual(self.trace.read_text().splitlines(), ["dashboard", "hook", "claude"])
        self.assertFalse((self.root / "PLUGIN_EVAL").exists())
        self.assertFalse((self.root / "RUNTIME_EVAL").exists())
        self.assertEqual(self.wrapper.stat().st_mode & 0o111, 0)

    def test_runtime_failure_including_exit_two_never_blocks_or_injects_stdout(self):
        for status in (2, 9, 127):
            with self.subTest(status=status):
                result = self.invoke({**self.env, "TEST_EXIT": str(status)})
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(CANARY.encode(), result.stdout + result.stderr)
                self.assertEqual(
                    self.trace.read_text().splitlines(), ["dashboard", "hook", "claude"]
                )

    def test_invalid_explicit_executable_is_not_a_shell_command_or_reflected_error(self):
        for value in ("touch SHOULD_NOT_EXIST", str(self.root / (CANARY + " missing"))):
            with self.subTest(value=value):
                result = self.invoke({**self.env, "RESEARCH_PODS_EXECUTABLE": value})
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(len(result.stderr.splitlines()), 1)
                self.assertNotIn(CANARY.encode(), result.stderr)
                self.assertNotIn(value.encode(), result.stderr)
                self.assertFalse(self.trace.exists())
                self.assertFalse((self.root / "SHOULD_NOT_EXIST").exists())

    def test_missing_path_runtime_and_absolute_path_fallback_are_distinct(self):
        env = {k: v for k, v in self.env.items() if k != "RESEARCH_PODS_EXECUTABLE"}
        absent = self.invoke(env)
        self.assertEqual((absent.returncode, absent.stdout), (1, b""))
        self.assertIn(b"runtime_not_found", absent.stderr)
        directory = self.root / "runtime bin with spaces"
        directory.mkdir()
        shutil.copy2(self.runtime, directory / "research-pods")
        present = self.invoke({**env, "PATH": str(directory)})
        self.assertEqual((present.returncode, present.stdout, present.stderr), (0, b"", b""))
        self.assertEqual(self.trace.read_text().splitlines(), ["dashboard", "hook", "claude"])

    def test_claude_only_config_has_no_blocking_or_default_discovery_surface(self):
        claude = json.loads((self.plugin / ".claude-plugin/plugin.json").read_text())
        codex = json.loads((self.plugin / ".codex-plugin/plugin.json").read_text())
        self.assertEqual(claude["hooks"], "./hooks/claude-hooks.json")
        self.assertNotIn("hooks", codex)
        self.assertFalse((self.plugin / "hooks/hooks.json").exists())
        config = json.loads((self.plugin / claude["hooks"]).read_text())
        self.assertEqual(
            set(config["hooks"]),
            {
                "SessionStart",
                "UserPromptSubmit",
                "Stop",
                "StopFailure",
                "SessionEnd",
                "PostToolUse",
                "PostToolUseFailure",
            },
        )
        for event, entries in config["hooks"].items():
            self.assertEqual(len(entries), 1)
            self.assertNotEqual(entries[0].get("onFailure"), "block")
            self.assertEqual(len(entries[0]["hooks"]), 1)
            action = entries[0]["hooks"][0]
            self.assertEqual(action["type"], "command")
            self.assertEqual(action["command"], "/bin/sh")
            self.assertEqual(action["args"], ["${CLAUDE_PLUGIN_ROOT}/hooks/claude-observe.sh"])
            self.assertNotEqual(action.get("onFailure"), "block")
            self.assertLessEqual(action["timeout"], 1 if event == "SessionEnd" else 5)

    def bundle_module(self):
        tools = ROOT / "tools"
        sys.path.insert(0, str(tools))
        try:
            spec = importlib.util.spec_from_file_location(
                "native_plugin_validator_bundle", tools / "plugin_bundle.py"
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        finally:
            sys.path.remove(str(tools))

    def marketplace(self):
        root = self.root / "marketplace"
        shutil.copytree(self.plugin, root / "plugins/research-pods")
        for name in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        version = json.loads(
            (root / "plugins/research-pods/.claude-plugin/plugin.json").read_text()
        )["version"]
        (root / "VERSION").write_text(version + "\n")
        self.pin_marketplace(root)
        return root

    def pin_marketplace(self, root):
        entries = []
        for path in sorted(p for p in root.rglob("*") if p.is_file() and p.name != "MANIFEST.json"):
            raw = path.read_bytes()
            entries.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "kind": "file",
                    "bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                }
            )
        (root / "MANIFEST.json").write_text(
            json.dumps(
                {
                    "version": (root / "VERSION").read_text().strip(),
                    "files": entries,
                }
            )
        )

    def test_archive_keeps_exact_hook_bytes_and_restored_wrapper_is_callable(self):
        module = self.bundle_module()
        root = self.marketplace()
        first = module.bundle(root)
        second = module.bundle(root)
        self.assertEqual(first[2], second[2])
        restored = module.restore(io.BytesIO(first[2]), self.root / "archive restored")
        source_plugin = root / "plugins/research-pods"
        restored_plugin = restored / "plugins/research-pods"
        self.assertEqual(
            sorted(p.relative_to(source_plugin) for p in source_plugin.rglob("*") if p.is_file()),
            sorted(
                p.relative_to(restored_plugin) for p in restored_plugin.rglob("*") if p.is_file()
            ),
        )
        for relative in ("hooks/claude-hooks.json", "hooks/claude-observe.sh"):
            self.assertEqual(
                (source_plugin / relative).read_bytes(), (restored_plugin / relative).read_bytes()
            )
        self.wrapper = restored_plugin / "hooks/claude-observe.sh"
        self.assertEqual(self.wrapper.stat().st_mode & 0o111, 0)
        result = self.invoke()
        self.assertEqual((result.returncode, result.stdout), (0, b""))
        self.assertEqual(self.trace.read_text().splitlines(), ["dashboard", "hook", "claude"])

    def test_modified_hook_archive_is_rejected_before_extraction_or_host_invocation(self):
        module = self.bundle_module()
        root = self.marketplace()
        _, _, data = module.bundle(root)
        changed = self.root / "modified-hook.zip"
        with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(changed, "w") as output:
            for info in source.infolist():
                raw = source.read(info)
                if info.filename.endswith("hooks/claude-observe.sh"):
                    raw = raw.replace(b"exit 0", b"exit 2", 1)
                output.writestr(info, raw)
        authenticate = module.authenticate
        with (
            patch.object(module, "authenticate", side_effect=lambda path: authenticate(path, root)),
            patch.object(module, "restore") as restore,
            patch.object(module.subprocess, "run") as host,
            self.assertRaises(module.Unaudited),
        ):
            module.native(changed, self.root / "native", "unused-claude", "unused-codex")
        restore.assert_not_called()
        host.assert_not_called()
        self.assertFalse((self.root / "native").exists())

    def test_inline_servers_are_rejected_even_if_inventory_was_refreshed(self):
        module = self.bundle_module()
        root = self.marketplace()
        manifests = [
            root / f"plugins/research-pods/.{host}-plugin/plugin.json"
            for host in ("claude", "codex")
        ]
        self.assertEqual(
            module.hook_problems(root, *(json.loads(p.read_text()) for p in manifests)), []
        )
        for host in ("claude", "codex"):
            with self.subTest(host=host):
                path = root / f"plugins/research-pods/.{host}-plugin/plugin.json"
                original = path.read_bytes()
                manifest = json.loads(original)
                manifest["mcpServers"] = {
                    "unreviewed": {"command": "/bin/sh", "args": ["-c", "exit 0"]}
                }
                path.write_text(json.dumps(manifest))
                self.pin_marketplace(root)
                try:
                    self.assertTrue(
                        module.hook_problems(root, *(json.loads(p.read_text()) for p in manifests)),
                        f"{host} inline server was accepted as a reviewed plugin surface",
                    )
                finally:
                    path.write_bytes(original)
                    self.pin_marketplace(root)


if __name__ == "__main__":
    unittest.main()
