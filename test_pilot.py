import json
import unittest

import numpy as np

from pilot import decide, next_line


class Pilot(unittest.TestCase):
    def test_policy(self):
        self.assertEqual(next_line("fixed", -23, 55, .1, 2), 0)
        self.assertEqual(next_line("adaptive", -23, 55, .1, 0), 0)
        self.assertEqual(next_line("adaptive", -23, None, .1, 3), 0)
        normal = next_line("adaptive", -23, 50, .1, 3)
        self.assertLess(next_line("adaptive", -23, 45, .1, 3), normal)
        self.assertLess(next_line("adaptive", -23, 50, .4, 3), normal)
        self.assertEqual(next_line("adaptive", 25, 50, .1, 3), 46)
        self.assertEqual(next_line("adaptive", 46, 50, .1, 3), 99)

    def test_future_observations_excluded(self):
        nav = np.zeros((100, 9))
        nav[:, 0] = np.arange(100)*.04+.01
        nav[:, 1] = .72*nav[:, 0]
        nav[:, 3] = -20.
        stamps = np.arange(50)*.1
        readings = np.full((50, 480), 20.)
        first = decide("adaptive", -46., nav, stamps, readings)
        self.assertEqual(first["next_y_m"], -23.)
        self.assertEqual(first["pings"], 39)
        self.assertEqual(json.loads(json.dumps(first, allow_nan=False)), first)
        readings[39:] = 1.
        self.assertEqual(decide("adaptive", -46., nav, stamps, readings), first)
        with self.assertRaises(ValueError):
            decide("adaptive", -46., np.zeros((100, 15)), stamps, readings)

    def test_goal_time_uses_second_hit_and_cell_area(self):
        from pilot_score import crossing
        idx = np.array([[0, 0, -1], [1, 2, 0], [-1, 2, 3]])
        times = np.array([.3, .6, .9])
        reached, fraction = crossing(idx, times, np.array([2., 1., 7., 0.]))
        self.assertEqual(reached, 2)
        np.testing.assert_allclose(fraction, [.2, .2, .9])
        self.assertIsNone(crossing(idx[:2], times[:2], np.ones(4))[0])
