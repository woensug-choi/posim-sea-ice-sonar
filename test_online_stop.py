import unittest
from unittest.mock import patch

import numpy as np

from online_stop import classify, coverage, shadow, t90


class StopTest(unittest.TestCase):
    def test_fixed_denominator_and_second_return(self):
        poses = np.zeros((4, 6))
        poses[:, 0] = [-60, -60, 60, 60]
        readings = np.full((4, 480), np.nan)
        readings[:, 240] = 1.
        np.testing.assert_array_equal(coverage(poses, readings),
                                      np.array([0, 1, 1, 1])/57600)

    def test_prefix_and_partial_triplet(self):
        obs = np.zeros((20, 9))
        obs[:, 0] = .01 + .04*np.arange(20)
        stamps = .1*np.arange(1, 7)
        readings = np.ones((6, 480))
        times, first, _ = shadow(obs[:8], stamps[:5], readings[:5])
        np.testing.assert_allclose(times, [.3])
        self.assertGreater(first[0], 0)
        obs[8:, 1] = 100
        readings[3:] = np.nan
        _, full, _ = shadow(obs, stamps, readings)
        np.testing.assert_array_equal(full, [first[0], first[0]])

    def test_future_pose_and_truth_rejected(self):
        obs = np.zeros((2, 9))
        obs[:, 0] = [.01, .31]
        for nav in (obs, np.zeros((2, 15))):
            with self.assertRaises(ValueError):
                shadow(nav, np.array([.1, .2, .3]), np.ones((3, 480)))

    def test_first_crossing_or_missing(self):
        self.assertIsNone(t90([1], np.array([.899])))
        self.assertEqual(t90([1, 2], np.array([.9, .99])), 1)

    @patch("online_stop.solve")
    def test_lane_exit_available_only_at_next_triplet(self, solve):
        obs = np.zeros((31, 9))
        obs[:, 0] = .01 + .04*np.arange(31)
        obs[15:, 7] = -1  # exit logged at .61, after the second group
        stamps = .1*np.arange(1, 13)
        readings = np.ones((12, 480))
        solve.side_effect = lambda xy, *_: (xy+100, [])
        _, dr, prefix = shadow(obs[:15], stamps[:6], readings[:6])
        solve.assert_not_called()
        np.testing.assert_array_equal(prefix, dr)
        _, _, full = shadow(obs, stamps, readings)
        solve.assert_called_once()
        self.assertEqual(len(solve.call_args.args[0]), 2)
        np.testing.assert_array_equal(full[:2], prefix)
        np.testing.assert_array_equal(full[2:], [0, 0])
        _, _, updated = shadow(obs[:23], stamps[:9], readings[:9])
        np.testing.assert_array_equal(full[:3], updated)

    def test_guard_and_tolerance(self):
        self.assertEqual(t90([1, 2], np.array([.901, .9025]), .9025), 2)
        self.assertEqual(classify(1., 1.0000001), "on_time")
        self.assertEqual(classify(1., 1.01), "early")
        self.assertEqual(classify(1.01, 1.), "late")
