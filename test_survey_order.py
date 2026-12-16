import unittest

import numpy as np

from survey_order import common_stats


class Order(unittest.TestCase):
    def test_every_map_uses_same_cells_and_physical_gaps_are_separate(self):
        ref = np.ones(4)
        area = np.array([2., 3., 5., 0.])
        west = np.array([True, False, True, True])
        snapshots = dict(a=dict(draft=np.array([1., 1., np.nan, 1.]), coverage=ref > 0),
                         b=dict(draft=np.array([3., np.nan, 1., 1.]), coverage=ref < 0))
        rows = common_stats(ref, area, west, snapshots)
        self.assertEqual(rows["a"]["common"]["n"], 1)
        self.assertEqual(rows["b"]["common"]["rmse_m"], 2)
        self.assertEqual(rows["b"]["gap_m2"], 10)
        self.assertEqual(rows["b"]["west_gap_m2"], 7)
