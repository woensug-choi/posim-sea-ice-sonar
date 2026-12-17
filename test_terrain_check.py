import unittest

import numpy as np

from terrain_check import summary, tiles, trial


class TerrainTests(unittest.TestCase):
    def test_coverage(self):
        axis = np.arange(0, 31, .5)
        z = np.ones((len(axis), len(axis)))
        z[:18] = np.nan
        entry, _ = next(tiles(axis, axis, z))
        self.assertEqual(entry["kind"], "flat")
        z[18, 0] = 19
        entry, _ = next(tiles(axis, axis, z))
        self.assertEqual(entry["kind"], "dropped")

    def test_matching_and_rejection(self):
        axis = np.arange(0, 30, .5)
        x, y = np.meshgrid(axis, axis)
        z = 2 + (3 + np.sin(x))*np.exp(-((y-15)/3)**2)
        ridge = trial(axis, axis, z, 0)
        flat = trial(axis, axis, np.full_like(z, 2), 0)
        self.assertEqual(flat["dr_m"], ridge["dr_m"])
        self.assertEqual(flat["slam_m"], flat["dr_m"])
        self.assertGreater(ridge["edges"], 0)
        self.assertLess(ridge["slam_m"], ridge["dr_m"])
        stats = summary([flat, ridge])
        self.assertEqual(stats["failed"], 1)
        self.assertAlmostEqual(stats["slam_xy_rmse_m"],
                               np.hypot(flat["slam_m"], ridge["slam_m"])/np.sqrt(2))
