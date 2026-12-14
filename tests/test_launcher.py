import contextlib
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher


class LauncherTests(unittest.TestCase):
    def test_reload_rejects_busy_bridge_without_publishing_request(self):
        live = {"pid": 1, "state": "BUSY_OR_STALE", "bridge_session": "busy"}
        with patch.object(launcher, "fresh_statuses", return_value=[live]), patch("sys.argv", ["launcher.py", "reload"]), patch.object(launcher.os, "replace") as publish, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(launcher.main(), 1)
        publish.assert_not_called()
        self.assertFalse(json.loads(output.getvalue())["ok"])

    def test_discovery_ignores_stale_future_and_malformed_status(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            now = time.time()
            values = [
                {"pid": 1, "state": "STOPPED", "heartbeat": now},
                {"pid": 2, "state": "RUNNING", "heartbeat": now - 10},
                {"pid": 3, "state": "RUNNING", "heartbeat": now + 10},
                {"pid": 4, "state": "RUNNING", "heartbeat": "invalid"},
                [],
            ]
            for number, value in enumerate(values):
                (root / f"{number}.status.json").write_text(json.dumps(value))
            with patch.object(launcher, "DIRECTORY", root):
                self.assertEqual([s["pid"] for s in launcher.fresh_statuses()], [1])

    def test_running_start_preserves_session_without_publishing_request(self):
        live = {"pid": 1, "state": "RUNNING", "bridge_session": "unchanged"}
        with patch.object(launcher, "fresh_statuses", return_value=[live]), patch("sys.argv", ["launcher.py", "start"]), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(launcher.main(), 0)
        result = json.loads(output.getvalue())
        self.assertTrue(result["already_running"])
        self.assertEqual(result["status"]["bridge_session"], "unchanged")

    def test_multiple_instances_require_explicit_selection(self):
        live = [{"pid": 1, "state": "STOPPED"}, {"pid": 2, "state": "STOPPED"}]
        with patch.object(launcher, "fresh_statuses", return_value=live), patch("sys.argv", ["launcher.py", "start"]), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(launcher.main(), 1)
        self.assertFalse(json.loads(output.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
