import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from pilot_coverage import DATE, compare, summary, support, tiles


class CoverageTest(unittest.TestCase):
    def test_mixed_starts_before_grid_load(self):
        with TemporaryDirectory() as folder:
            pilot = Path(folder)
            for name in ("fixed", "adaptive"):
                (pilot / name).mkdir()
                (pilot / name / "pilot.npz").touch()
            (pilot / "fixed" / "from-hole.txt").write_text(DATE)
            with self.assertRaisesRegex(ValueError, "Mixed pilot starts"):
                compare(pilot, pilot)

    def test_independent_lanes(self):
        ids = np.array([[0, 0, 1, 2, 4], [0, 0, 2, 4, -1],
                        [1, 2, 2, 4, 4], [3, 3, 0, 0, 5]])
        valid = np.array([True, True, True, True, False, True])
        covered, multi = support(ids, np.array([0, 0, 1, -1]), valid)
        np.testing.assert_array_equal(covered, [1, 1, 1, 1, 0, 0])
        np.testing.assert_array_equal(multi, [0, 0, 1, 0, 0, 0])

    def test_borders(self):
        x = np.arange(-60., 61., 10.)
        ref = np.ones((13, 13))
        for size in (10, 30):
            windows = list(tiles(x, x, ref, ref > 0, size))
            self.assertEqual(len(windows), (120//size)**2)
            self.assertEqual(sum(w.size for _, _, w in windows), ref.size)
            self.assertEqual(windows[0][2].size, (size//10)**2)
            self.assertEqual(windows[-1][2].size, (size//10+1)**2)

    def test_weighted_threshold(self):
        x = np.array([-60., -53., -40.])
        y = np.array([-60., -50., -40.])
        ref = np.ones((3, 3))
        valid = ref > 0
        valid[0, :2] = False
        valid[1, 1] = False
        kind, idx, weights = list(tiles(x, y, ref, valid, 30))[0]
        self.assertEqual(kind, "flat")
        covered = np.broadcast_to(x != -60, ref.shape)
        multi = np.broadcast_to(x == -40, ref.shape)
        result = summary([(idx, weights)], covered, multi)
        self.assertEqual(result["eligible_m2"], 630)
        self.assertEqual(result["gap_fraction"], 140/630)
        self.assertEqual(result["multi_lane_fraction"], 390/630)
        valid[2, 0] = False
        self.assertEqual(list(tiles(x, y, ref, valid, 30)), [])
        empty = summary([], covered, multi)
        self.assertIsNone(empty["gap_fraction"])
        self.assertIsNone(empty["multi_lane_fraction"])
