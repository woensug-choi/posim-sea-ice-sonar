import json
import unittest

import numpy as np

from widths import compare, widths


class Widths(unittest.TestCase):
    def test_irregular_clipped_cells_and_gaps(self):
        y = np.array([-44, -38, -33, -29, -26, -21, 30, 40, 60, 100, 116])
        draft = np.array([1, 1, 1, np.nan, 1, 1, 1, 1.5, np.nan, 1, 1])
        result = widths(y, draft)
        self.assertEqual(result["south_contiguous_m"], 11)
        self.assertEqual(result["south_missing_m"], 3.5)
        self.assertEqual(result["north_total_m"], 35)
        self.assertEqual(result["north_missing_m"], 30)

    def test_missing_center_and_threshold(self):
        y = np.array([-40, -32, -24, 40, 100])
        missing = widths(y, np.array([1, np.nan, 1, 1, 1]))
        self.assertTrue(missing["south_center_missing"])
        self.assertIsNone(missing["south_contiguous_m"])
        self.assertEqual(missing["south_missing_m"], 8)
        deep = widths(y, np.array([1, 1.5, 1, 1, 1]))
        self.assertFalse(deep["south_center_missing"])
        self.assertEqual(deep["south_contiguous_m"], 0)

    def test_field_mask_and_finite_medians(self):
        field = dict(x=np.arange(48, 53), y=np.array([-40, -32, -24, 40, 100]),
                     draft=np.tile([0, 0, -1, 18, 0], (5, 1)))
        maps = dict(dr=np.tile([0, 1, 0, 2, 0], (5, 1)),
                    slam=np.tile([9, 1, 9, np.nan, 9], (5, 1)))
        result = compare(field, maps)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["field"]["north_total_m"], 0)
        self.assertEqual(result["dr"]["north_total_m"], 0)
        self.assertEqual(result["slam"]["north_total_m"], 80)
