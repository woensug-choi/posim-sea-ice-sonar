import unittest

import numpy as np

from edge_policy import crossing, decide, offset_from_ice
from sonar import FAN, MOUNT


class Exploration(unittest.TestCase):
    def test_no_inference_from_missing_or_transient_returns(self):
        x = np.arange(10)*.2
        d = np.full((10, 480), 2.)
        self.assertIsNone(crossing(x, d))
        for level in [np.nan, .39, 0.]:
            d[-2:] = level
            with self.assertRaises(ValueError):
                crossing(x, d)
        d[-3:] = 0.
        self.assertAlmostEqual(crossing(x, d), 1.3)
        d[1:7] = np.nan
        with self.assertRaises(ValueError):
            crossing(x, d)

    def test_side_reverses_when_ice_observations_reverse(self):
        offsets = np.zeros((4, 480, 2))
        y = np.linspace(-30, 30, 480)
        offsets[:, :, 1] = y
        a = offset_from_ice(offsets, offsets[:, :, 1] >= -5)
        b = offset_from_ice(offsets, offsets[:, :, 1] <= 5)
        self.assertGreater(a, 0)
        self.assertAlmostEqual(a, -b)

    def test_causal_estimated_navigation_only(self):
        stamps = np.arange(40)*.1
        nav = np.zeros((90, 9))
        nav[:, 0] = np.arange(90)*.04+.01
        nav[:, 1] = nav[:, 0]*.72
        nav[:, 3] = -20.19
        ranges = np.tile((20.19-MOUNT-2)/FAN[:, 2], (40, 1))
        first = decide(nav, stamps, ranges)
        self.assertEqual(first["reason"], "advance")
        ranges[36:] = 0.
        self.assertEqual(first, decide(nav, stamps, ranges))
        with self.assertRaisesRegex(ValueError, "estimated"):
            decide(np.zeros((90, 15)), stamps, ranges)
        with self.assertRaisesRegex(ValueError, "recent"):
            decide(nav, stamps[:12], ranges[:12])
