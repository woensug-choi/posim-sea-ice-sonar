"""Check the two-terminal planner without a running Gazebo instance."""
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "Local socket in the POSIM Linux container")
class ExternalPilot(unittest.TestCase):
    def test_multiple_decisions_and_clean_shutdown(self):
        ready = threading.Event()
        errors = []
        actions = [{"next_y_m": 23.}, {"next_y_m": 99.}]
        with tempfile.TemporaryDirectory(dir="/tmp") as folder:
            path = str(Path(folder) / "pilot.sock")

            def worker():
                try:
                    pilot.serve(path)
                except Exception as exc:
                    errors.append(exc)

            with patch("pilot.run_decision", side_effect=actions) as decide, \
                 patch("builtins.print", side_effect=lambda *args, **kw: ready.set()):
                thread = threading.Thread(target=worker, daemon=True)
                thread.start()
                self.assertTrue(ready.wait(timeout=3))
                pilot.request(path)
                pilot.request(path)
                thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(decide.call_count, 2)
            self.assertFalse(Path(path).exists())
