import tempfile
import unittest
from pathlib import Path

import numpy as np

from current_score import HEADER, telemetry, tracking


class Current(unittest.TestCase):
    def test_direction_and_turn(self):
        nav = np.zeros((7, 15))
        nav[:, 0] = np.arange(7)
        nav[:, 7] = [0, 0, 0, -1, 1, 1, 1]
        nav[:, 9] = [-.8, 0, .8, 1, .6, 0, -.6]
        nav[:, 10] = [1, 1, 1, 5, 8, 8, 8]
        plan = np.zeros((4, 4))
        plan[3, 1] = 10
        stats, cross = tracking(nav, plan, .5)
        self.assertAlmostEqual(stats["forward"]["projected_mean_m_s"], .8)
        self.assertAlmostEqual(stats["reverse"]["projected_mean_m_s"], .6)
        self.assertAlmostEqual(stats["total"]["velocity_rmse_m_s"], np.sqrt(.0104))
        self.assertAlmostEqual(stats["total"]["cross_track_rmse_m"], np.sqrt(2.5))
        self.assertTrue(np.isnan(cross[3]))

    def test_startup_and_force(self):
        rows = np.zeros((22, 15))
        rows[:, 0] = np.arange(22)*.5
        rows[:, 7:9] = [.03, .04]
        rows[20:, 9:11] = [.03, .04]
        rows[1:, 14] = 1
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "current.csv"
            np.savetxt(path, rows, delimiter=",", header=HEADER, comments="")
            stats = telemetry(path, rows, False)
            self.assertAlmostEqual(stats["current_rmse_m_s"], .05*np.sqrt(20/22))
            self.assertEqual(stats["current_rmse_after_10s_m_s"], 0)
            with self.assertRaises(ValueError):
                telemetry(path, rows, True)
