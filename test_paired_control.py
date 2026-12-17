import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from paired_control import Motion, native_commands, score, survey
from pilot import next_line


class MatchedControls(unittest.TestCase):
    def test_center_routes(self):
        def command(policy, y, *args, center_first, **kwargs):
            self.assertTrue(center_first)
            return dict(next_y_m=next_line(policy, y, None, 0, False, center_first),
                        next_depth_m=20., shift_m=np.zeros(2))

        for route in ("center", "west", "turn"):
            with self.subTest(route=route), patch("paired_control.decide", command), patch(
                    "paired_control.trace", lambda scene, poses: np.zeros((len(poses), 1))):
                stats, poses, nav, raw, end = survey(None, np.zeros((141, 141, 2)), 5,
                                                     "fixed", route=route)
                self.assertEqual(stats["approach_s"], 0.)
                self.assertEqual(len(raw), len(nav))
                self.assertEqual(nav[0, 7], 0)
                np.testing.assert_array_equal(poses[0, :2], [0, 0])
                direction = -1 if route == "turn" else 1
                for lane, y in enumerate([0, 23, 46, -23, -46]):
                    x = 60*(-1)**lane*(direction if y < 0 else 1)
                    np.testing.assert_allclose(poses[nav[:, 7] == lane][-1, :2], [x, y], atol=.5)
                self.assertEqual(nav[end-1, 7], 4)
                self.assertEqual(nav[end, 7], -1)
                if route == "center":
                    self.assertTrue(np.all(nav[end:, 7] == -1))
                else:
                    half = poses[nav[:, 7] == 5, :2]
                    np.testing.assert_allclose(half[[0, -1]], [[-60, 0], [0, 0]], atol=.5)

    def test_ablation_changes_only_the_reserve(self):
        for matched in (False, True):
            for width in (None, 17., 50., 64.):
                self.assertEqual(next_line("width", -23, width, .5, matched),
                                 next_line("adaptive", -23, width, 0, matched))
        self.assertEqual(next_line("width", -23, 50, .5, True), 12)
        self.assertEqual(next_line("adaptive", -23, 50, .5, True), 11)

    def test_counterfactual_stops_on_first_changed_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            rows = [dict(y_m=-23, width_p10_m=50, sigma_m=.5, matches=1, next_y_m=11),
                    dict(y_m=11, width_p10_m=50, sigma_m=.5, matches=1, next_y_m=123)]
            (path/"decisions.jsonl").write_text("\n".join(map(json.dumps, rows)))
            self.assertEqual(native_commands(path), [[11, 12]])

    def test_same_seed_and_flow_are_reproducible(self):
        def leg(seed):
            motion = Motion(np.zeros((141, 141, 2)), seed)
            return motion.leg(np.array([3, 0, -20.19]), 0, [0., 0.])
        actual, estimates = leg(5)
        for a, b in zip((actual, estimates), leg(5)):
            np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(estimates, leg(6)[1]))
        self.assertEqual(estimates.shape[1], 9)

    def test_support_is_scored_separately(self):
        axis = np.arange(-40., 41)
        depth = np.full((81, 81), 2.)
        depth[:, 40] = np.nan
        actual = np.tile([.7, 0, -20.19, 0, 0, 0], (6, 1))
        nav = np.zeros((6, 9))
        nav[:, 1:7] = actual
        nav[:, 7] = -1
        from sonar import rays
        origin, directions = rays(actual)
        ranges = (-2-origin[:, 2, None])/directions[:, :, 2]
        stats, _ = score((axis, axis, depth), actual, nav, ranges, 3)
        self.assertGreater(stats["gap_m2"], stats["missing_m2"])
        self.assertLess(stats["draft_m"], 1e-5)

    def test_nonsampleable_nodes_and_diagonal(self):
        from paired_control import supported_vertices
        valid = np.array([[True, True], [True, False]])
        np.testing.assert_array_equal(supported_vertices(valid), valid)
        self.assertFalse(supported_vertices(valid[:, ::-1]).any())

    def test_revisit_only_uses_past_estimates(self):
        from paired_control import corrected_poses, revisit_segment
        self.assertIsNone(revisit_segment([], [60, 46], 60.))
        with self.assertRaises(ValueError):
            corrected_poses(np.zeros((3, 15)), np.ones((3, 480)))
        segment = revisit_segment(np.array([[53., -59.]]), [60, 46], 60.)
        self.assertIn(60, [x for x, y in segment])
        self.assertLessEqual(abs(segment[0][1]+59), 24)
