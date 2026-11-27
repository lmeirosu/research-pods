import importlib.util
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


class PluginBoundaryTests(unittest.TestCase):
    def test_native_rejects_unverified_archive_before_any_host_command(self):
        tools = Path(__file__).resolve().parents[1] / "tools"
        sys.path.insert(0, str(tools))
        try:
            spec = importlib.util.spec_from_file_location(
                "pod_plugin_review", tools / "plugin_bundle.py"
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        finally:
            sys.path.remove(str(tools))
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            archive = base / "different.zip"
            with zipfile.ZipFile(archive, "w") as output:
                entry = zipfile.ZipInfo("different/NOTICE")
                entry.external_attr = (stat.S_IFREG | 0o644) << 16
                output.writestr(entry, b"not the audited plugin")
            with (
                patch.object(module, "audited", return_value=("0.2.0-rc.1", [])),
                patch.object(
                    module.subprocess,
                    "run",
                    side_effect=AssertionError("unverified archive reached a host command"),
                ) as command,
            ):
                with self.assertRaises(ValueError):
                    module.native(archive, base / "native", "claude", "codex")
                command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
