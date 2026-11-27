"""Local HTTP boundary and lifecycle tests, with simulated runtime observations.

The HTTP server and detached process lifecycle are real. Runtime observations
are deliberately empty/fake: live Codex visibility is a separate validation.
"""

import http.client
import io
import json
import os
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod.registry import Store
from research_pods.web import server as server


class DashboardHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "pod"
        self.root.mkdir()
        (self.root / "pod.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "pod_id": "http-test",
                    "agents": [],
                }
            )
        )
        self.store = Store(self.root)
        self.dist = Path(self.temp.name) / "dist"
        self.dist.mkdir()
        (self.dist / "index.html").write_text("<!doctype html><title>Fixture</title>")
        self.dist_patch = patch.object(server, "DIST", self.dist)
        self.dist_patch.start()
        self.addCleanup(self.dist_patch.stop)
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.httpd.daemon_threads = True
        self.httpd.store = self.store
        self.httpd.token = "test-only-secret-token"
        self.httpd.instance = "test-instance"
        self.httpd.observer = Mock(
            snapshot=lambda: self.store.snapshot(
                {
                    "observations": [],
                    "diagnostics": [{"message": "Simulated protocol fixture"}],
                }
            )
        )
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}
        )
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)

    def request(self, path="/api/health", method="GET", auth=True, **headers):
        if auth:
            headers.setdefault("Authorization", "Bearer " + self.httpd.token)
        connection = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=3)
        try:
            connection.request(method, path, headers=headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def output(self, name="result.txt", content=b"<script>must stay text</script>"):
        (self.root / name).write_bytes(content)
        self.store.record(
            [
                {"kind": "run", "id": "r1", "data": {}},
                {"kind": "artifact", "id": "out", "data": {"run_id": "r1", "path": name}},
            ]
        )

    def test_database_unavailability_is_a_readable_service_error(self):
        import sqlite3

        with patch.object(
            self.store, "snapshot", side_effect=sqlite3.OperationalError("database is locked")
        ):
            status, headers, raw = self.request("/api/snapshot")
        self.assertEqual(status, 503)
        self.assertIn("registry is unavailable", json.loads(raw)["error"])

    def test_api_requires_bearer_token_even_on_loopback(self):
        self.assertEqual(self.request(auth=False)[0], 401)
        self.assertEqual(self.request(Authorization="Bearer wrong")[0], 401)
        code, _, body = self.request()
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["instance"], "test-instance")

    def test_nonascii_authorization_is_denied_without_handler_failure(self):
        with patch.object(self.httpd, "handle_error") as errors:
            for authorization in ("Bearer \u00e9", "Bearer \u00ff", "B\u00e9arer fixture"):
                for method, expected in (("GET", 401), ("POST", 403)):
                    with self.subTest(authorization=authorization, method=method):
                        with patch.object(server.hmac, "compare_digest") as compare:
                            status, _, body = self.request(
                                method=method, Authorization=authorization
                            )
                            compare.assert_not_called()
                        self.assertEqual(status, expected)
                        self.assertIn("error", json.loads(body))
                        self.assertEqual(self.request()[0], 200)
            errors.assert_not_called()

    def test_history_is_authenticated_read_only_and_validates_cursor(self):
        self.store.record(
            {"kind": "agent", "id": "checker", "data": {"reported": {"assignment": "Check source"}}}
        )
        self.assertEqual(self.request("/api/events", auth=False)[0], 401)
        code, _, body = self.request("/api/events?agent_id=checker&limit=1")
        self.assertEqual(code, 200)
        page = json.loads(body)
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["events"][0]["agent_id"], "checker")
        self.assertEqual(self.request("/api/events?before=bad")[0], 400)
        self.assertEqual(self.request("/api/events?limit=500")[0], 400)
        self.assertEqual(self.request("/api/events?limit=1&limit=2")[0], 400)
        self.assertEqual(self.request("/api/events?path=secrets")[0], 400)
        self.assertEqual(self.request("/api/events", method="POST")[0], 404)

    def test_host_and_origin_are_both_checked(self):
        port = self.httpd.server_port
        for headers in (
            {"Host": "attacker.invalid"},
            {"Origin": "https://attacker.invalid"},
            {"Origin": "null"},
            {"Origin": f"http://localhost:{port + 1}"},
            {"Host": f"localhost:{port}", "Origin": "http://localhost"},
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.request(**headers)[0], 403)
        self.assertEqual(
            self.request(Host=f"localhost:{port}", Origin=f"http://localhost:{port}")[0], 200
        )

    def test_browser_has_no_research_write_endpoint(self):
        self.assertEqual(self.request("/api/record", method="POST")[0], 404)
        self.assertEqual(self.request("/api/agents/start", method="POST")[0], 404)
        self.assertEqual(self.store.entities()[1], 0)

    def test_artifact_only_exposed_by_registered_id_as_plain_text(self):
        self.output()
        code, headers, body = self.request("/api/artifacts/out")
        self.assertEqual(code, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(json.loads(body)["text"], "<script>must stay text</script>")
        (self.root / "unregistered.txt").write_text("private working file")
        self.assertEqual(self.request("/api/artifacts/unregistered.txt")[0], 404)
        self.assertEqual(self.request("/api/artifacts/..%2Funregistered.txt")[0], 404)

    def test_download_is_attachment_with_encoded_filename_and_size(self):
        self.output('résult".txt', b"checked output")
        code, headers, body = self.request("/api/artifacts/out/download")
        self.assertEqual(code, 200)
        self.assertEqual(body, b"checked output")
        self.assertEqual(int(headers["Content-Length"]), len(body))
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertIn("attachment;", headers["Content-Disposition"])
        self.assertIn("%22", headers["Content-Disposition"])

    def test_oversize_download_fails_explicitly(self):
        self.output(content=b"x" * 65)
        with patch("research_pods.pod.registry.MAX_FILE", 64):
            code, _, body = self.request("/api/artifacts/out/download")
        self.assertEqual(code, 400)
        self.assertIn("limit", json.loads(body)["error"])

    def test_static_traversal_and_symlink_do_not_expose_files(self):
        outside = self.dist.parent / "private.txt"
        outside.write_text("private bytes")
        (self.dist / "escaped.txt").symlink_to(outside)
        for route in ("/../private.txt", "/%2e%2e/private.txt", "/escaped.txt"):
            with self.subTest(route=route):
                code, _, body = self.request(route, auth=False)
                self.assertEqual(code, 404)
                self.assertNotIn(b"private bytes", body)

    def test_responses_have_non_execution_and_no_cache_headers(self):
        code, headers, _ = self.request("/api/snapshot")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertIn("object-src 'none'", headers["Content-Security-Policy"])

    def test_tokens_are_not_written_to_access_logs(self):
        capture = io.StringIO()
        with redirect_stderr(capture):
            self.request("/api/unknown?token=" + self.httpd.token)
            self.request("/?token=" + self.httpd.token, auth=False)
        self.assertNotIn(self.httpd.token, capture.getvalue())

    def test_shutdown_requires_auth_and_stops_only_http_loop(self):
        self.assertEqual(self.request("/api/shutdown", method="POST", auth=False)[0], 403)
        self.assertTrue(self.thread.is_alive())
        self.assertEqual(self.request("/api/shutdown", method="POST")[0], 200)
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.store.entities()[1], 0)


class DashboardProcessTests(unittest.TestCase):
    """Real process ownership/restart, without reading any real Codex sessions."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "pod"
        self.root.mkdir()
        (self.root / "pod.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "pod_id": "process-test",
                    "agents": [],
                }
            )
        )
        self.store = Store(self.root)

    def test_stop_must_not_claim_success_while_server_still_responds(self):
        with (
            patch.object(server, "existing", return_value={"instance": "still-up"}),
            patch.object(server, "request", return_value={"stopping": True}),
            patch.object(server.time, "monotonic", side_effect=[0, 6]),
        ):
            result = server.stop(self.root)
        self.assertFalse(result["stopped"])

    def test_launch_rejects_symlink_log_before_starting_process(self):
        outside = Path(self.temp.name) / "unrelated-file.txt"
        outside.write_text("preserve this")
        (self.store.directory / "dashboard.log").symlink_to(outside)
        process = Mock()
        process.poll.return_value = 1
        with (
            patch.object(server, "existing", return_value=None),
            patch.object(server.subprocess, "Popen", return_value=process) as popen,
            self.assertRaises((OSError, ValueError)),
        ):
            server.launch(self.root)
        popen.assert_not_called()
        self.assertEqual(outside.read_text(), "preserve this")

    def fixture_command(self, resolver_sentinel=False):
        """A real dashboard child with a fixture bundle and a simulated runtime observer.

        With resolver_sentinel, name-resolution calls raise inside that child only.
        """
        fixture_root = Path(self.temp.name) / (
            "resolver-fixture" if resolver_sentinel else "fixture-repo"
        )
        (fixture_root / "tools").mkdir(parents=True)
        dist = fixture_root / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<title>Protocol fixture</title>")
        launcher = "\n".join(
            [
                "import sys, threading",
                f"sys.path.insert(0, {str(ROOT / 'src')!r})",
                "from pathlib import Path",
                "from research_pods.web import server",
                f"server.DIST = Path({str(dist)!r})",
                "class SimulatedObserver:",
                "    def __init__(self, store):",
                "        self.store = store",
                "        self.closed = threading.Event()",
                "        self.thread = threading.Thread(target=self.closed.wait, daemon=True)",
                "    def snapshot(self):",
                '        return self.store.snapshot({"observations": []})',
                "server.Observer = SimulatedObserver",
                *(RESOLVER_SENTINEL if resolver_sentinel else []),
                "server.serve(sys.argv[2], int(sys.argv[4]))",
            ]
        )
        (fixture_root / "tools/pod_dashboard.py").write_text(launcher)
        return [sys.executable, str(fixture_root / "tools/pod_dashboard.py")]

    def test_launch_reuses_owned_instance_then_restart_rotates_credential(self):
        command = self.fixture_command()
        self.addCleanup(server.stop, self.root)
        with patch.object(server, "SERVER_COMMAND", command):
            first = server.launch(self.root)
            self.assertEqual(server.launch(self.root)["instance"], first["instance"])
            self.assertEqual(server.request(first)["instance"], first["instance"])
            private_mode = stat.S_IMODE((self.store.directory / "dashboard.json").stat().st_mode)
            self.assertEqual(private_mode, 0o600)
            self.assertNotIn(first["token"], (self.store.directory / "dashboard.log").read_text())
            self.assertTrue(server.stop(self.root)["stopped"])
            self.assertIsNone(server.existing(self.store))
            second = server.launch(self.root)
            self.assertNotEqual(second["instance"], first["instance"])
            self.assertNotEqual(second["token"], first["token"])
            self.assertTrue(server.stop(self.root)["stopped"])

    def test_numeric_loopback_start_never_resolves_names(self):
        command = self.fixture_command(resolver_sentinel=True)
        self.addCleanup(server.stop, self.root)
        with patch.object(server, "SERVER_COMMAND", command):
            first = server.launch(self.root)
            self.assertEqual(
                first["url"], f"http://127.0.0.1:{first['port']}/#token={first['token']}"
            )
            self.assertEqual(server.launch(self.root)["instance"], first["instance"])
            self.assertEqual(server.request(first)["instance"], first["instance"])
            self.assertTrue(server.stop(self.root)["stopped"])
            self.assertIsNone(server.existing(self.store))
            second = server.launch(self.root)
            self.assertNotEqual(second["instance"], first["instance"])
            self.assertNotEqual(second["token"], first["token"])
            self.assertEqual(server.request(second)["instance"], second["instance"])
            self.assertTrue(server.stop(self.root)["stopped"])
        self.assertNotIn("name resolution", (self.store.directory / "dashboard.log").read_text())

    def test_loopback_server_binds_numeric_ephemeral_address(self):
        with patch.object(socket, "getfqdn", side_effect=AssertionError("name resolution")):
            httpd = server.LoopbackHTTPServer(("127.0.0.1", 0), server.Handler)
        try:
            host, port = httpd.socket.getsockname()[:2]
            self.assertEqual((host, httpd.server_address), ("127.0.0.1", ("127.0.0.1", port)))
            self.assertEqual((httpd.server_name, httpd.server_port), ("127.0.0.1", port))
            self.assertGreater(port, 0)
        finally:
            httpd.server_close()

    def test_configured_proxies_never_receive_loopback_dashboard_requests(self):
        proxy = RecordingProxy()
        self.addCleanup(proxy.close)
        driver = "\n".join(
            [
                "import json, sys, urllib.request",
                "root, command, proxy, source = sys.argv[1:5]",
                "if source == 'system':",
                "    urllib.request.getproxies_macosx_sysconf = lambda: {'http': proxy}",
                "    urllib.request._get_proxy_settings = lambda: {'exclude_simple': False,",
                "        'exceptions': ('*.local', '169.254/16')}",
                f"sys.path.insert(0, {str(ROOT / 'src')!r})",
                "from research_pods.web import server",
                "server.SERVER_COMMAND = json.loads(command)",
                "info = server.launch(root)",
                "same = server.request(info)['instance'] == info['instance']",
                "print(json.dumps({'same': same, 'stopped': server.stop(root)['stopped']}))",
            ]
        )
        command = json.dumps(self.fixture_command())
        clean = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
        self.addCleanup(server.stop, self.root)
        for source in ("environment", "system"):
            env = dict(clean)
            if source == "environment":
                env.update(http_proxy=proxy.url, HTTP_PROXY=proxy.url, all_proxy=proxy.url)
            with self.subTest(proxy_source=source):
                completed = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-c",
                        driver,
                        str(self.root),
                        command,
                        proxy.url,
                        source,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    env=env,
                    check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
                self.assertEqual(json.loads(completed.stdout), {"same": True, "stopped": True})
                self.assertEqual(proxy.connections, 0)

    def assert_private(self, error, *secrets):
        rendered = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        for secret in secrets:
            self.assertNotIn(secret, str(error))
            self.assertNotIn(secret, rendered)

    def test_failed_start_reports_safe_fields_and_keeps_raw_output_private(self):
        secret = "synthetic-child-secret-DO-NOT-EXPORT"
        url = "http://127.0.0.1:12345/#token=" + secret
        log = self.store.directory / "dashboard.log"
        log.write_text("EARLIER-LAUNCH-OUTPUT\n")
        log.chmod(0o600)
        failing = f"import sys; sys.stderr.write({('token=' + secret + ' ' + url + chr(10))!r}); sys.exit(3)"
        with (
            patch.object(server, "SERVER_COMMAND", [sys.executable, "-c", failing]),
            self.assertRaises(ValueError) as caught,
        ):
            server.launch(self.root)
        message = str(caught.exception)
        self.assertIn("dashboard did not start: child exited with status 3", message)
        self.assertIn("last readiness check: metadata unavailable (FileNotFoundError)", message)
        self.assertIn(str(log), message)
        self.assert_private(caught.exception, secret, url, "EARLIER-LAUNCH-OUTPUT")
        self.assertIn(url, log.read_text())
        self.assertIn("EARLIER-LAUNCH-OUTPUT", log.read_text())
        from research_pods.cli import pod as pod_cli

        stderr = io.StringIO()
        with (
            patch.object(server, "SERVER_COMMAND", [sys.executable, "-c", failing]),
            redirect_stderr(stderr),
            patch("sys.stdout", new_callable=io.StringIO),
        ):
            fresh = Path(self.temp.name) / "fresh-pod"
            self.assertEqual(pod_cli.main(["init", str(fresh), "--name", "fixture"]), 2)
        self.assertIn("child exited with status 3", stderr.getvalue())
        self.assertNotIn(secret, stderr.getvalue())
        self.assertIn(secret, (fresh / ".pod" / "dashboard.log").read_text())

    def test_unready_child_is_stopped_with_safe_reason_and_no_token_or_url(self):
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            closed_port = unused.getsockname()[1]
        token = "fixture-token-never-reported-" + "x" * 12
        url = f"http://127.0.0.1:{closed_port}/#token={token}"
        writer = "\n".join(
            [
                "import json, os, sys, time",
                "path = os.path.join(sys.argv[2], '.pod', 'dashboard.json')",
                f"value = {{'pid': os.getpid(), 'port': {closed_port}, 'token': {token!r},",
                f"         'instance': 'fixture', 'pod_root': sys.argv[2], 'url': {url!r}}}",
                "fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)",
                "os.write(fd, json.dumps(value).encode()); os.close(fd)",
                f"print({('FIXTURE-WAITING ' + url)!r}, flush=True)",
                "time.sleep(60)",
            ]
        )
        started = time.monotonic()
        with (
            patch.object(server, "SERVER_COMMAND", [sys.executable, "-c", writer]),
            patch.object(server, "START_SECONDS", 1),
            self.assertRaises(ValueError) as caught,
        ):
            server.launch(self.root)
        self.assertLess(time.monotonic() - started, 7)
        message = str(caught.exception)
        self.assertIn("child was still running after 1 s and was terminated", message)
        self.assertIn("last readiness check: health request failed (URLError)", message)
        self.assert_private(caught.exception, token, url, "FIXTURE-WAITING", "Connection refused")
        self.assertIn(url, (self.store.directory / "dashboard.log").read_text())
        pid = json.loads((self.store.directory / "dashboard.json").read_text())["pid"]
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_real_start_deadline_is_eight_seconds(self):
        self.assertEqual(server.START_SECONDS, 8)


RESOLVER_SENTINEL = [
    "import socket",
    "def resolver_called(*args, **kwargs):",
    "    raise RuntimeError('name resolution was attempted for a numeric loopback server')",
    "socket.getfqdn = socket.gethostbyaddr = socket.getnameinfo = resolver_called",
]


class RecordingProxy:
    """Loopback stand-in for a configured HTTP proxy; it counts every connection it receives."""

    def __init__(self):
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(16)
        self.socket.settimeout(0.1)
        self.url = f"http://127.0.0.1:{self.socket.getsockname()[1]}"
        self.connections = 0
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self.closed.is_set():
            try:
                connection, _ = self.socket.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            self.connections += 1
            with connection:
                connection.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")

    def close(self):
        self.closed.set()
        self.thread.join(timeout=2)
        self.socket.close()


class DashboardRunnerTests(unittest.TestCase):
    """Real child commands validate receipts; no model or Codex is simulated here."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "pod"
        self.root.mkdir()
        (self.root / "pod.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "pod_id": "runner-test",
                    "agents": [],
                }
            )
        )
        self.store = Store(self.root)

    def command(self, *command, run_id="run1"):
        return [
            sys.executable,
            str(ROOT / "tools/pod_dashboard.py"),
            "run",
            str(self.root),
            "--id",
            run_id,
            "--",
            *command,
        ]

    def test_runner_records_explicit_goal_without_changing_result_scope(self):
        command = self.command(sys.executable, "-c", 'print("local verification")')
        command[command.index("--") : command.index("--")] = [
            "--goal",
            "Verify the explicit run goal",
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        run = self.store.snapshot({})["runs"][0]
        self.assertEqual(run["goal"], "Verify the explicit run goal")
        self.assertEqual(run["state"], "complete")

    def test_interrupted_runner_preserves_cancelled_receipt(self):
        process = subprocess.Popen(
            self.command(sys.executable, "-c", "import time; time.sleep(60)"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            path = self.root / "runs/run1/runner-status.json"
            deadline = time.monotonic() + 5
            while not path.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(path.exists(), "runner never recorded its actual process")
            process.send_signal(signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 130, (stdout, stderr))
            receipt = json.loads((self.root / "runs/run1/runner-receipt.json").read_text())
            self.assertEqual(receipt["state"], "cancelled")
            self.assertNotEqual(receipt["returncode"], 0)
            entities, _ = self.store.entities()
            self.assertEqual(entities["run"][0]["state"], "cancelled")
            self.assertEqual(
                {a["id"] for a in entities["artifact"]}, {"run1-log", "run1-status", "run1-receipt"}
            )
            self.assertTrue(all(not a.get("mutable") for a in entities["artifact"]))
        finally:
            if process.poll() is None:
                process.terminate()
                process.communicate(timeout=10)

    def test_command_failure_has_nonzero_receipt_and_preserves_output(self):
        result = subprocess.run(
            self.command(sys.executable, "-c", 'print("real failure"); raise SystemExit(7)'),
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 7)
        self.assertIn("real failure", self.store.artifact("run1-log")["text"])
        receipt = json.loads(self.store.artifact("run1-receipt")["text"])
        self.assertEqual((receipt["state"], receipt["returncode"]), ("failed", 7))
        second = subprocess.run(
            self.command(sys.executable, "-c", "pass"), capture_output=True, timeout=10
        )
        self.assertEqual(second.returncode, 2)
        self.assertEqual(json.loads(self.store.artifact("run1-receipt")["text"]), receipt)

    def test_launch_failure_receipt_is_visible_as_registered_evidence(self):
        result = subprocess.run(
            self.command("/nonexistent/research-pods-test-command"), capture_output=True, timeout=10
        )
        self.assertNotEqual(result.returncode, 0)
        receipt = json.loads(self.store.artifact("run1-receipt")["text"])
        self.assertEqual(receipt["state"], "failed")
        self.assertIsNone(receipt["returncode"])

    def test_run_directory_symlink_cannot_write_outside_pod(self):
        outside = Path(self.temp.name) / "unrelated"
        outside.mkdir()
        (self.root / "runs").mkdir()
        (self.root / "runs/run1").symlink_to(outside, target_is_directory=True)
        result = subprocess.run(
            self.command(sys.executable, "-c", "pass"), capture_output=True, timeout=10
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])

    def test_credential_argument_does_not_appear_in_published_receipt(self):
        secret = "synthetic-test-token-not-a-real-credential"
        result = subprocess.run(
            self.command(sys.executable, "-c", "pass", "--token", secret),
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0)
        self.assertNotIn(secret, self.store.artifact("run1-receipt")["text"])


if __name__ == "__main__":
    unittest.main()
