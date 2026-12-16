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

    def test_rolling_transition_waits_for_positive_returns(self):
        x = np.arange(7)*.2
        d = np.full((7, 480), 2.)
        d[-2:] = 0.
        self.assertEqual(crossing(x, d, True), "confirm")
        d[-1] = np.nan
        with self.assertRaises(ValueError):
            crossing(x, d, True)
        d[-3:] = 0.
        self.assertAlmostEqual(crossing(x, d, True), .7)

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
        for step in (1, 4):
            decision = decide(nav, stamps, ranges, step)
            self.assertAlmostEqual(decision["goal"][0]-decision["xy_m"][0], step)
        ranges[36:] = 0.
        self.assertEqual(first, decide(nav, stamps, ranges))
        with self.assertRaisesRegex(ValueError, "estimated"):
            decide(np.zeros((90, 15)), stamps, ranges)
        with self.assertRaisesRegex(ValueError, "recent"):
            decide(nav, stamps[:12], ranges[:12])

    def test_repeat_direction_and_lateral_evidence(self):
        from edge_policy import leg_ids, side_evidence
        ids = leg_ids(np.array([0, 0, -1, 1, 1, -1, 0, 0, 0]))
        np.testing.assert_array_equal(ids, [0, 0, -1, 1, 1, -1, 2, 2, 2])
        x = np.arange(9.)
        draft = np.full((9, 480), 2.)
        draft[:, :12] = 0.
        self.assertEqual(side_evidence(x, draft, ids), ([7, 0], [0, 3]))
        draft[:, -12:] = np.nan
        self.assertEqual(side_evidence(x, draft, ids), ([7, 0], [0, 0]))
        draft[-3:, -12:] = 0.
        self.assertEqual(side_evidence(x, draft, ids), ([7, 3], [0, 0]))
        self.assertEqual(side_evidence(x*0, draft, ids)[0], [1, 1])
