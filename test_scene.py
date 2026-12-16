import tempfile
import unittest
from pathlib import Path

import numpy as np

from scene import DATES, waypoints
from sonar import FAN, MOUNT, PACKET, native, trace, terrain


class Survey(unittest.TestCase):
    def test_fixed_plan(self):
        for date in DATES:
            path = waypoints(date)
            self.assertEqual(len(path), 50)
            np.testing.assert_allclose(np.linalg.norm(path[:, :2], axis=1), 300)
            np.testing.assert_allclose(np.diff(path[::2, 1]), 23)
            np.testing.assert_array_equal(path[1::2, 3], np.arange(25))
            np.testing.assert_array_equal(np.sign(path[1::2, 0]), (-1)**np.arange(25))

    def test_upward_first_hit(self):
        with tempfile.TemporaryDirectory() as tmp:
            x = np.arange(-50, 51, dtype=float)
            z = np.full((len(x), len(x)), 2.)
            z[55:61, :] = 4.
            np.savez(Path(tmp) / "20200505.npz", x=x, y=x, draft=z)
            surface = terrain(Path(tmp), "20200505")
            pose = np.array([[0, 0, -20, 0, 0, 0]])
            r = trace(surface, pose)[0]
            heights = 20 - MOUNT - r * FAN[:, 2]
            np.testing.assert_allclose(heights[:240], 2, atol=1e-4)
            np.testing.assert_allclose(heights[320:350], 4, atol=1e-4)

    def test_bad_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            packets = np.zeros(2, dtype=PACKET)
            packets["points"] = 20 * FAN[:, [2, 1, 0]]
            packets.tofile(Path(tmp) / "cloud.bin")
            with self.assertRaises(ValueError):
                native(Path(tmp))
