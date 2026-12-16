import json
import unittest

import numpy as np

from regions import evaluate


class Regions(unittest.TestCase):
    def survey(self, depth, repeats=2):
        x = np.arange(66.)
        y = np.arange(-15., 16.)
        path = np.column_stack((x, np.zeros_like(x)))
        beams = np.column_stack((np.zeros_like(y), y)).repeat(repeats, axis=0)
        offsets = np.broadcast_to(beams, (len(x), *beams.shape))
        dr = path + [3, 4]
        dr[30:] = path[30:]
        result = evaluate(x, y, np.broadcast_to(depth, (len(y), len(x))), x,
                          np.zeros_like(x), path, dr, path + [2, 1], offsets,
                          np.array([[0, 29, 0, 0, 1]]))
        json.dumps(result, allow_nan=False)
        return result

    def test_plane(self):
        result = self.survey(2.)
        flat = result["flat"]
        self.assertEqual(result["partial"], 1)
        self.assertEqual(flat["segments"], 2)
        self.assertEqual(flat["samples"], 60)
        self.assertEqual(flat["zero_edge_segments"], 1)
        self.assertAlmostEqual(flat["dr"]["xy_rmse_m"], 5 / np.sqrt(2))
        self.assertIsNone(result["ridge"]["slam"]["along_rmse_m"])

    def test_ridge_perpendicular_to_track(self):
        ridge = self.survey(np.where(abs(np.arange(66) % 30 - 15) <= 2, 4., 2.))["ridge"]
        self.assertEqual(ridge["segments"], 2)
        self.assertAlmostEqual(ridge["dr"]["along_rmse_m"], 4 / np.sqrt(2))
        self.assertAlmostEqual(ridge["dr"]["perpendicular_rmse_m"], 3 / np.sqrt(2))
        self.assertAlmostEqual(ridge["slam"]["along_rmse_m"], 1.)
        self.assertAlmostEqual(ridge["slam"]["perpendicular_rmse_m"], 2.)

    def test_mixed_and_insufficient(self):
        self.assertEqual(self.survey(np.arange(66) % 2 * .6)["mixed"], 2)
        result = self.survey(2., repeats=1)
        self.assertEqual(result["dropped"], 2)
        self.assertEqual(result["flat"]["samples"], 0)
        self.assertIsNone(result["flat"]["dr"]["xy_rmse_m"])
