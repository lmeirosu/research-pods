"""Disposable reproductions for V2 and V3; no live pod or credentials."""

import http.client
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

from research_pods.web import server

spec = importlib.util.spec_from_file_location(
    "validator_verify_features", REPO / "tools/verify_features.py"
)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class OutputReservationTests(unittest.TestCase):
    def test_two_contenders_cannot_both_own_new_evidence_directory(self):
        with tempfile.TemporaryDirectory(prefix="validator-output-") as folder:
            target = Path(folder) / "new-evidence"
            barrier = threading.Barrier(2)
            real_mkdir = Path.mkdir

            def synchronized_mkdir(path, *args, **kwargs):
                if path == target:
                    barrier.wait(timeout=5)
                return real_mkdir(path, *args, **kwargs)

            def reserve(label):
                try:
                    verifier.prepare_output(target)
                    return label, "reserved"
                except (ValueError, FileExistsError):
                    return label, "rejected"

            with (
                patch.object(Path, "mkdir", synchronized_mkdir),
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                results = list(pool.map(reserve, ("first", "second")))
            winners = [label for label, state in results if state == "reserved"]
            for label in winners:
                (target / "report.json").write_text(json.dumps({"writer": label}))
            observed = {
                "reservation_results": results,
                "surviving_report": json.loads((target / "report.json").read_text())
                if winners
                else None,
            }
            self.assertEqual(len(winners), 1, observed)

    def test_nonempty_previous_evidence_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix="validator-output-old-") as folder:
            target = Path(folder)
            report = target / "report.json"
            report.write_bytes(b"prior evidence\n")
            with self.assertRaises((ValueError, FileExistsError)):
                verifier.prepare_output(target)
            self.assertEqual(report.read_bytes(), b"prior evidence\n")


class MalformedAuthorizationTests(unittest.TestCase):
    def test_nonascii_authorization_denies_without_handler_failure(self):
        errors = []

        class CapturingServer(server.ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                error = sys.exc_info()[1]
                errors.append({"type": type(error).__name__, "message": str(error)})

        httpd = CapturingServer(("127.0.0.1", 0), server.Handler)
        httpd.daemon_threads = True
        httpd.token = "synthetic-fixture-token-with-no-access"
        httpd.instance = "disposable-auth-probe"
        worker = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()

        def request(method, authorization):
            connection = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
            try:
                path = "/api/health" if method == "GET" else "/api/nonexistent"
                connection.request(method, path, headers={"Authorization": authorization})
                response = connection.getresponse()
                response.read()
                return response.status
            except http.client.RemoteDisconnected:
                return "connection-aborted"
            finally:
                connection.close()

        try:
            self.assertEqual(request("GET", "Bearer wrong"), 401)
            observed = {}
            for method in ("GET", "POST"):
                observed[method] = request(method, "Bearer \u00e9")
                self.assertEqual(request("GET", "Bearer " + httpd.token), 200)
            observed["handler_errors"] = errors
            self.assertEqual(observed, {"GET": 401, "POST": 403, "handler_errors": []})
        finally:
            httpd.shutdown()
            httpd.server_close()
            worker.join(timeout=3)
            self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
