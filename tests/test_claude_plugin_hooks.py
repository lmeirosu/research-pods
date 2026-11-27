"""Claude-only plugin hooks: the reviewed configuration and its wrapper as Claude Code runs it.

Each case runs the handler exactly as the hook file declares it (exec form, with
``${CLAUDE_PLUGIN_ROOT}`` replaced by a path containing spaces) in a separate process.
Fake runtimes are authored fixtures that record how they were invoked; the
end-to-end case uses the real collector through an executable launcher.
"""

import io
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import plugin_bundle as bundle

VERSION = (ROOT / "VERSION").read_text().strip()
CONFIG = json.loads((ROOT / bundle.PLUGIN / bundle.HOOK_FILE).read_text())
SESSION = "6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b"
OTHER = "7a2b3c4d-5e6f-4a70-8b8c-9d0e1f2a3b4c"
PROMPT = "8b3c4d5e-6f70-4b81-9c9d-0e1f2a3b4c5d"
SENTINEL = "PRIVATE_PROMPT_TEXT_FOR_THIS_TEST"
UNAVAILABLE = re.compile(rb"Research Pods hook unavailable: [a-z_]+\n\Z")
RECORDER = """#!/bin/sh
printf '%s\\n' "$@" > "$RECORD_DIR/argv"
cat > "$RECORD_DIR/stdin"
echo RUNTIME_STDOUT_MUST_NOT_REACH_CLAUDE
[ "${FAKE_STATUS-0}" = kill ] && kill -9 $$
exit "${FAKE_STATUS-0}"
"""
MARKER = """#!/bin/sh
echo invoked > "$RECORD_DIR/MARKER-$(basename "$0")"
"""


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


def handler_argv(plugin_root, event="SessionStart"):
    """The argv Claude Code spawns for ``event``: command plus substituted args."""
    (group,) = CONFIG["hooks"][event]
    (handler,) = group["hooks"]
    args = [item.replace("${CLAUDE_PLUGIN_ROOT}", str(plugin_root)) for item in handler["args"]]
    return [handler["command"], *args]


class WrapperProcess(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="claude hook ")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.record = self.base / "record"
        self.record.mkdir()
        self.decoys = self.base / "decoy bin"
        for name in ("python", "python3", "research-pods"):
            executable(self.decoys / name, MARKER)
        self.env = {
            "PATH": f"{self.decoys}:/usr/bin:/bin",
            "HOME": str(self.base),
            "RECORD_DIR": str(self.record),
            "RESEARCH_PODS_AGENT": "methods",
        }

    def run_hook(self, env, payload=b'{"hook_event_name":"SessionStart"}', plugin=None):
        return subprocess.run(
            handler_argv(plugin or ROOT / bundle.PLUGIN),
            input=payload,
            env=env,
            cwd=self.base,
            capture_output=True,
            timeout=30,
        )

    def markers(self):
        return sorted(p.name for p in self.record.glob("MARKER-*"))

    def test_without_opt_in_nothing_runs_and_stdin_is_untouched(self):
        runtime = executable(self.base / "runtime" / "research-pods", RECORDER)
        for label, extra in {
            "absent": {},
            "empty": {"RESEARCH_PODS_POD": ""},
            "executable only": {"RESEARCH_PODS_EXECUTABLE": str(runtime)},
        }.items():
            with self.subTest(label), tempfile.TemporaryFile() as stdin:
                stdin.write(b'{"hook_event_name":"UserPromptSubmit","prompt":"x"}')
                stdin.seek(0)
                result = subprocess.run(
                    handler_argv(ROOT / bundle.PLUGIN, "UserPromptSubmit"),
                    stdin=stdin,
                    env={**self.env, **extra},
                    cwd=self.base,
                    capture_output=True,
                    timeout=30,
                )
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
                self.assertEqual(stdin.tell(), 0, "the wrapper read stdin without an opt-in")
                self.assertEqual(self.markers(), [])
                self.assertFalse((self.record / "argv").exists(), "runtime ran without opt-in")

    def test_exact_executable_with_spaces_and_metacharacters_is_run_verbatim(self):
        folder = self.base / "env $(touch INJECTED) `touch INJECTED2`; 'q' \"d\"" / "bin"
        runtime = executable(folder / "research pods", RECORDER)
        payload = json.dumps({"hook_event_name": "Stop", "session_id": SESSION}).encode()
        env = {
            **self.env,
            "RESEARCH_PODS_POD": str(self.base / "pod"),
            "RESEARCH_PODS_EXECUTABLE": str(runtime),
        }
        result = self.run_hook(env, payload)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertEqual((self.record / "argv").read_text(), "dashboard\nhook\nclaude\n")
        self.assertEqual((self.record / "stdin").read_bytes(), payload)
        self.assertEqual(self.markers(), [], "PATH research-pods ran instead of the explicit path")
        self.assertEqual(list(self.base.rglob("INJECTED*")), [], "a path was evaluated")

    def test_path_default_uses_only_absolute_path_entries(self):
        env = {**self.env, "RESEARCH_PODS_POD": str(self.base / "pod")}
        result = self.run_hook(env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertEqual(self.markers(), ["MARKER-research-pods"])
        (self.record / "MARKER-research-pods").unlink()
        planted = executable(self.base / "research-pods", RECORDER)
        executable(self.base / "bin" / "research-pods", RECORDER)
        for path in (".:/usr/bin:/bin", "::/usr/bin:/bin", "bin:/usr/bin:/bin"):
            with self.subTest(path):
                result = self.run_hook({**env, "PATH": path})
                self.assertEqual(result.returncode, 1)
                self.assertEqual(
                    result.stderr, b"Research Pods hook unavailable: runtime_not_found\n"
                )
                self.assertFalse((self.record / "argv").exists(), f"{planted} ran via PATH")
        result = self.run_hook({**env, "PATH": f".:bin:{self.decoys}:/usr/bin:/bin"})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertFalse((self.record / "argv").exists(), "a relative PATH entry was used")
        self.assertEqual(self.markers(), ["MARKER-research-pods"])

    def test_missing_or_unsafe_runtime_gives_a_fixed_error_without_echoing_it(self):
        relative = executable(self.base / "bin" / "research-pods", RECORDER)
        plain = self.base / "plain-file"
        plain.write_text(RECORDER)
        missing = "/nonexistent/\x1b[31mred\nsecond line/research-pods"
        cases = {
            "missing": ({"RESEARCH_PODS_EXECUTABLE": missing}, "runtime_not_executable"),
            "relative": (
                {"RESEARCH_PODS_EXECUTABLE": str(relative.relative_to(self.base))},
                "runtime_not_absolute",
            ),
            "directory": ({"RESEARCH_PODS_EXECUTABLE": str(self.base)}, "runtime_not_executable"),
            "not executable": ({"RESEARCH_PODS_EXECUTABLE": str(plain)}, "runtime_not_executable"),
            "not on PATH": ({"PATH": "/usr/bin:/bin"}, "runtime_not_found"),
        }
        for label, (extra, code) in cases.items():
            with self.subTest(label):
                env = {**self.env, "RESEARCH_PODS_POD": str(self.base / "pod"), **extra}
                result = self.run_hook(env)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertRegex(result.stderr, UNAVAILABLE)
                self.assertEqual(
                    result.stderr, f"Research Pods hook unavailable: {code}\n".encode()
                )
                self.assertFalse((self.record / "argv").exists())
                self.assertEqual(self.markers(), [])

    def test_runtime_status_never_becomes_blocking_and_stdout_never_passes(self):
        runtime = executable(self.base / "runtime" / "research-pods", RECORDER)
        env = {
            **self.env,
            "RESEARCH_PODS_POD": str(self.base / "pod"),
            "RESEARCH_PODS_EXECUTABLE": str(runtime),
        }
        for status, expected in (("0", 0), ("1", 1), ("2", 1), ("3", 1), ("kill", 1)):
            with self.subTest(status):
                result = self.run_hook({**env, "FAKE_STATUS": status})
                self.assertEqual((result.returncode, result.stdout), (expected, b""))

    def test_restored_archive_runs_without_executable_permission(self):
        bundle_dir = self.base / "bundle"
        report = bundle.build(bundle_dir)
        archive = (bundle_dir / report["archive"]).read_bytes()
        restored = bundle.restore(io.BytesIO(archive), self.base / "restored copy")
        plugin = restored / bundle.PLUGIN
        wrapper = plugin / bundle.WRAPPER
        self.assertEqual(stat.S_IMODE(wrapper.stat().st_mode) & 0o111, 0)
        self.assertEqual(bundle.problems(restored, VERSION), [])
        runtime = executable(self.base / "runtime" / "research-pods", RECORDER)
        quiet = self.run_hook(self.env, plugin=plugin)
        self.assertEqual((quiet.returncode, quiet.stdout, quiet.stderr), (0, b"", b""))
        env = {
            **self.env,
            "RESEARCH_PODS_POD": str(self.base / "pod"),
            "RESEARCH_PODS_EXECUTABLE": str(runtime),
        }
        result = self.run_hook(env, plugin=plugin)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertEqual((self.record / "argv").read_text(), "dashboard\nhook\nclaude\n")


class WrapperWithRealCollector(unittest.TestCase):
    def test_lifecycle_reaches_the_receipt_without_prompt_text_or_stdout(self):
        source = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        with tempfile.TemporaryDirectory(prefix="claude hook ") as temporary:
            base = Path(temporary).resolve()
            pod = base / "pod"
            for argv in (
                ["pod", "init", pod, "--name", "hook-check", "--no-dashboard"],
                [
                    *("dashboard", "register-agent", pod, "--id", "methods"),
                    *("--provider", "claude", "--thread-id", SESSION),
                ],
            ):
                subprocess.run(
                    [sys.executable, "-m", "research_pods", *map(str, argv)],
                    env={k: v for k, v in source.items() if k != "CODEX_THREAD_ID"},
                    cwd=base,
                    check=True,
                    capture_output=True,
                    timeout=60,
                )
            launcher = executable(
                base / "pods env" / "bin" / "research-pods",
                f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -m research_pods "$@"\n',
            )
            env = {
                "PATH": "/usr/bin:/bin",
                "HOME": str(base),
                "PYTHONPATH": str(ROOT / "src"),
                "PYTHONDONTWRITEBYTECODE": "1",
                "RESEARCH_PODS_POD": str(pod),
                "RESEARCH_PODS_AGENT": "methods",
                "RESEARCH_PODS_EXECUTABLE": str(launcher),
                "CLAUDE_CODE_SESSION_ID": SESSION,
            }
            receipt = pod / ".pod/observer/claude/methods.json"
            states = []
            for event, fields in (
                ("SessionStart", {"source": "startup"}),
                ("UserPromptSubmit", {"prompt_id": PROMPT, "prompt": SENTINEL}),
                ("PostToolUse", {"prompt_id": PROMPT, "tool_input": {"command": SENTINEL}}),
                ("Stop", {"prompt_id": PROMPT, "last_assistant_message": SENTINEL}),
                ("SessionEnd", {"reason": "prompt_input_exit"}),
            ):
                payload = {"session_id": SESSION, "hook_event_name": event, **fields}
                result = subprocess.run(
                    handler_argv(ROOT / bundle.PLUGIN, event),
                    input=json.dumps(payload).encode(),
                    env=env,
                    cwd=base,
                    capture_output=True,
                    timeout=60,
                )
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
                states.append(json.loads(receipt.read_text())["state"])
            self.assertEqual(states, ["idle", "active", "active", "idle", "ended"])
            stranger = {"session_id": OTHER, "hook_event_name": "UserPromptSubmit"}
            result = subprocess.run(
                handler_argv(ROOT / bundle.PLUGIN, "UserPromptSubmit"),
                input=json.dumps(stranger).encode(),
                env={**env, "CLAUDE_CODE_SESSION_ID": OTHER},
                cwd=base,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b"")
            self.assertEqual(
                result.stderr, b"Research Pods hook rejected: session_not_registered\n"
            )
            self.assertEqual(json.loads(receipt.read_text())["state"], "ended")
            leaked = [
                p for p in pod.rglob("*") if p.is_file() and SENTINEL.encode() in p.read_bytes()
            ]
            self.assertEqual(leaked, [])


class ReviewedConfiguration(unittest.TestCase):
    def test_hook_configuration_cannot_block_widen_or_reach_codex(self):
        def edit(name, change):
            def apply(root):
                path = root / bundle.PLUGIN / name
                value = json.loads(path.read_text())
                change(value)
                path.write_text(json.dumps(value))

            return apply

        def handler(event, **fields):
            return edit(bundle.HOOK_FILE, lambda v: v["hooks"][event][0]["hooks"][0].update(fields))

        def add_event(event, item):
            return edit(bundle.HOOK_FILE, lambda v: v["hooks"].update({event: item}))

        def add_file(name, text="#!/bin/sh\n"):
            def apply(root):
                path = root / bundle.PLUGIN / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)

            return apply

        stop = CONFIG["hooks"]["Stop"]
        hooks = f"{bundle.PLUGIN}/{bundle.HOOK_FILE}"
        cases = {
            "Stop sets unreviewed field onFailure": handler("Stop", onFailure="block"),
            "SessionStart sets unreviewed field asyncRewake": handler(
                "SessionStart", asyncRewake=True
            ),
            "PreToolUse is unreviewed": add_event("PreToolUse", stop),
            "PermissionRequest is unreviewed": add_event("PermissionRequest", stop),
            "Stop is missing": edit(bundle.HOOK_FILE, lambda v: v["hooks"].pop("Stop")),
            "UserPromptSubmit must run only the bundled wrapper": handler(
                "UserPromptSubmit", type="prompt"
            ),
            "Stop must run only the bundled wrapper through /bin/sh": handler(
                "Stop", command="${CLAUDE_PLUGIN_ROOT}/hooks/claude-observe.sh", args=None
            ),
            "SessionStart must run only the bundled wrapper": handler(
                "SessionStart", args=["-c", "${CLAUDE_PLUGIN_ROOT}/hooks/claude-observe.sh"]
            ),
            "UserPromptSubmit must not be async": edit(
                bundle.HOOK_FILE,
                lambda v: v["hooks"]["UserPromptSubmit"][0]["hooks"][0].update({"async": True}),
            ),
            "PostToolUse must be async": edit(
                bundle.HOOK_FILE,
                lambda v: v["hooks"]["PostToolUse"][0]["hooks"][0].pop("async"),
            ),
            "SessionEnd timeout must be within 1 s": handler("SessionEnd", timeout=30),
            "Stop timeout must be within 5 s": handler("Stop", timeout="5"),
            "SessionStart needs one handler group without a matcher": edit(
                bundle.HOOK_FILE,
                lambda v: v["hooks"]["SessionStart"][0].update(matcher="startup"),
            ),
            "codex-plugin/plugin.json: hooks is not a reviewed manifest field": edit(
                ".codex-plugin/plugin.json", lambda v: v.update(hooks="./" + bundle.HOOK_FILE)
            ),
            "claude-plugin/plugin.json: mcpServers is not a reviewed manifest field": edit(
                ".claude-plugin/plugin.json",
                lambda v: v.update(mcpServers={"x": {"command": "/bin/sh", "args": ["-c", ":"]}}),
            ),
            "claude-plugin/plugin.json: experimental is not a reviewed manifest field": edit(
                ".claude-plugin/plugin.json",
                lambda v: v.update(experimental={"monitors": [{"name": "m", "command": ":"}]}),
            ),
            "claude-plugin/plugin.json: dependencies is not a reviewed manifest field": edit(
                ".claude-plugin/plugin.json", lambda v: v.update(dependencies=["other-plugin"])
            ),
            "Claude manifest must name only": edit(
                ".claude-plugin/plugin.json", lambda v: v.update(hooks="./hooks/hooks.json")
            ),
            "hooks/hooks.json: not a warranted surface": add_file("hooks/hooks.json", "{}"),
            "bin: not a warranted surface": add_file("bin/research-pods"),
            ".mcp.json: not a warranted surface": add_file(".mcp.json", "{}"),
            "hooks/collect.py: not a reviewed plugin file": add_file("hooks/collect.py"),
            "references/run.sh: not a reviewed plugin file": add_file(
                "skills/research-pod/references/run.sh"
            ),
            "claude-observe.sh: reviewed plugin file is missing": lambda root: (
                root / bundle.PLUGIN / bundle.WRAPPER
            ).unlink(),
            f"{hooks}: unreadable hook configuration": lambda root: (
                root / bundle.PLUGIN / bundle.HOOK_FILE
            ).write_text('{"SessionStart": []}'),
        }
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            clean = self.copy(base / "clean")
            self.assertEqual(bundle.problems(clean, VERSION), [])
            for number, (expected, change) in enumerate(cases.items()):
                with self.subTest(expected):
                    root = self.copy(base / str(number))
                    change(root)
                    found = bundle.problems(root, VERSION)
                    self.assertTrue(any(expected in fault for fault in found), found)

    @staticmethod
    def copy(destination):
        """The bundled catalogs and plugin root, as a restored archive holds them."""
        names = [
            *bundle.CATALOGS,
            *(
                p.relative_to(ROOT).as_posix()
                for p in (ROOT / bundle.PLUGIN).rglob("*")
                if p.is_file()
            ),
        ]
        for name in names:
            (destination / name).parent.mkdir(parents=True, exist_ok=True)
            (destination / name).write_bytes((ROOT / name).read_bytes())
        return destination


if __name__ == "__main__":
    unittest.main()
