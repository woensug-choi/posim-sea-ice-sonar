import unittest

import numpy as np

from field_replay import compare, contrast, observe, ping_poses


class Replay(unittest.TestCase):
    def test_no_crossing_bad_or_missing_fix(self):
        t = np.array([0, 1, 2, 3, 4, 10, 11], dtype="datetime64[s]")
        track = np.zeros((len(t), 5))
        track[:, 0] = [0, 1, 999, 31, 30, 10, 11]
        poses, n = ping_poses(t, track, np.arange(len(t)) != 2, 5)
        self.assertEqual(n, 3)
        self.assertEqual(poses.shape, (27, 6))
        np.testing.assert_array_equal(poses[::9, 0], [0, 31, 10])
        np.testing.assert_allclose(poses[::9, 5], [0, np.pi, 0])
        self.assertLess(np.ptp(poses[:, 0].reshape(-1, 3), axis=1).max(), .22)

    def test_filled_hole_has_no_support(self):
        axis = np.arange(-45, 46, dtype=float)
        draft = np.full((91, 91), 2.)
        surface = draft.copy()
        surface[40:51, 40:51] = np.nan
        poses = np.tile([0, 0, -20.19, 0, 0, 0], (3, 1))
        grid = observe((axis, axis, surface), (axis, axis, draft), poses)
        self.assertTrue(np.isnan(grid[40:51, 40:51]).all())
        self.assertGreater(np.isfinite(grid).sum(), 35)
        np.testing.assert_allclose(grid[np.isfinite(grid)], 2., atol=1e-4)

    def test_contrast_uses_identical_pairs(self):
        a = np.array([[0, 2, 80], [2, 4, 90]], dtype=float)
        b = np.array([[0, 1, np.nan], [1, 2, np.nan]])
        stats = contrast(a, b, 1)
        self.assertEqual(stats["pairs"], 4)
        np.testing.assert_allclose(stats["rms_m"], [2, 1])
        self.assertEqual(compare(a, b)["n"], 4)
        self.assertEqual(compare(a, b)["bias_m"], -1.)

    def test_triplet_counts_each_beam_once_per_cell(self):
        from field_replay import triplet_votes
        idx = np.array([[[2, 2], [2, 3], [2, -1]]])
        values = np.array([[[1., 4.], [2., 5.], [3., np.nan]]])
        votes = [(i, v) for ids, zs in triplet_votes(idx, values) for i, v in zip(ids, zs)]
        self.assertEqual(votes, [(2, 2.), (2, 4.), (3, 5.)])

    def test_paired_interval_uses_spatial_blocks(self):
        from field_replay import paired_interval
        values = np.array([[0., 0., 5., 1., 1.25, 1.5], [2., 0., 5., 1., 1.25, 1.5]])
        self.assertIsNone(paired_interval(values)["ci95_m"])
        values[1, 0] = -1.
        stats = paired_interval(values)
        self.assertEqual(stats["blocks"], 2)
        self.assertEqual(stats["ci95_m"], [.25, .25])

    def test_hr_aggregation_keeps_unobserved_cells_missing(self):
        from field_replay import half_metre
        axis = np.arange(10)/10
        z = np.full((10, 10), np.nan)
        z[0, 0:2] = [2., 4.]
        x, y, field = half_metre((axis, axis, z))
        np.testing.assert_array_equal(x, [.25, .75])
        np.testing.assert_array_equal(y, x)
        np.testing.assert_array_equal(field, [[3., np.nan], [np.nan, np.nan]])
