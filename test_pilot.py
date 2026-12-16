import json
import unittest

import numpy as np

from pilot import decide, next_depth, next_line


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

    def test_depth(self):
        for y in (-46, -23, 0, 23, 46):
            self.assertEqual(next_line("depth", y, 60, .1, 3),
                             next_line("fixed", y, 60, .1, 3))
        self.assertEqual(next_depth(-46, 20., 50.), 21.)
        self.assertEqual(next_depth(-23, 22., 80.), 21.)
        self.assertEqual(next_depth(-23, 21.5, 50.), 22.)
        self.assertEqual(next_depth(0, 20.5, 80.), 20.)
        self.assertEqual(next_depth(23, 21., None), 21.)
        self.assertAlmostEqual(next_depth(23, 21., 62.52-np.sqrt(3)), 21.5)
        self.assertEqual(next_depth(46, 21., 50.), 21.)

    def test_footprint(self):
        from pilot_score import footprint
        area = np.array([2., 3., 5., 0.])
        actual = np.array([1., 1., np.nan, 1.])
        estimate = np.array([1., np.nan, 1., np.nan])
        self.assertEqual(footprint(actual, estimate, area),
                         dict(missed_m2=3., extra_m2=5., iou=.2))
        empty = np.full_like(area, np.nan)
        self.assertEqual(footprint(empty, empty, area),
                         dict(missed_m2=0., extra_m2=0., iou=None))

    def test_control_metrics(self):
        from pilot_score import control
        nav = np.zeros((4, 15))
        nav[:, 7] = [0, -1, 1, 1]
        nav[:, 9] = [0, 1, 0, 3]
        nav[:, 11] = [-19.69, -20.19, -21.19, -20.69]
        field = dict(x=np.arange(2), y=np.arange(2), draft=np.array([[18, np.nan], [2, 2]]))
        values = control(nav, [dict(width_p10_m=60.52, depth_m=20.),
                               dict(width_p10_m=None, depth_m=21.)], field)
        self.assertAlmostEqual(values["width_mae_m"], 2.)
        self.assertAlmostEqual(values["depth_rmse_m"], np.sqrt(.5/3))
        self.assertAlmostEqual(values["vertical_travel_m"], 2.)
        self.assertAlmostEqual(values["min_clearance_m"], 1.5)
        self.assertEqual(values["clearance_skipped"], 2)
        self.assertEqual(values["clearance_below_2m_samples"], 1)
        self.assertTrue(values["depth_changed"])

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
        depth = decide("depth", -46., nav, stamps, readings)
        self.assertEqual(depth["depth_m"], 20.)
        self.assertEqual(depth["next_depth_m"], 21.)
        self.assertNotIn("depth_m", first)
        self.assertEqual(first, decide("fixed", -46., nav, stamps, readings))
        integrated = decide("adaptive", -46., nav, stamps, readings, adjust_depth=True)
        self.assertEqual(integrated, depth)
        readings[39:] = 1.
        self.assertEqual(decide("adaptive", -46., nav, stamps, readings, adjust_depth=True), integrated)
        self.assertEqual(decide("depth", -46., nav, stamps, readings), depth)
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

    def test_launch_route(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from pilot_score import compare, route

        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "fixed"
            folder.mkdir()
            (folder / "policy.txt").write_text("fixed")
            (folder / "from-hole.txt").write_text("20200505\n")
            with self.assertRaisesRegex(ValueError, "Mixed"):
                compare(Path(tmp), Path(tmp))
            for integrated, offset, center in ((False, 1, False), (True, 1, False),
                                               (True, 0, True), (False, 0, False)):
                if integrated:
                    (folder / "adjust-depth").touch()
                    (folder / "compensate").touch()
                    (folder / "current.txt").write_text("grid")
                    if center:
                        (folder / "center-first").touch()
                elif not offset:
                    for name in ("adjust-depth", "compensate", "current.txt", "center-first"):
                        (folder / name).unlink()
                    (folder / "from-hole.txt").unlink()
                nav = np.zeros((9+offset, 15))
                nav[:, 0] = np.arange(1, 10+offset)+.01
                nav[:, 8] = np.arange(1, 10+offset)
                nav[:, 7] = -1
                nav[offset::2, 7] = np.arange(5)
                nav[0, 9:12] = [0, 0, -20.19] if offset or center else [-60, -46, -20.19]
                np.savetxt(folder / "observations.txt", nav[:, :9])
                ys = [0, 23, 46, -23, -46, 99] if center else [-46, -23, 0, 23, 46, 99]
                actions = [dict(lane=i, y_m=y, next_y_m=ys[i+1],
                                width_p10_m=None, sigma_m=.1, matches=0,
                                last_ping_s=2*i+.9+offset)
                           for i, y in enumerate(ys[:-1])]
                if integrated:
                    for i, action in enumerate(actions):
                        action.update(width_p10_m=50., depth_m=min(20+i, 22),
                                      next_depth_m=min(21+i, 22))
                with patch("pilot_score.check_route", return_value=(nav, 12)) as check:
                    for delta in (0, -.6, .2):
                        actions[0]["last_ping_s"] = .9+offset+delta
                        (folder / "decisions.jsonl").write_text("\n".join(map(json.dumps, actions)))
                        if delta:
                            with self.assertRaisesRegex(ValueError, "stale or future"):
                                route(folder)
                        else:
                            route(folder)
                            plan = check.call_args.args[2]
                            self.assertEqual(len(plan), 10+offset)
                            np.testing.assert_array_equal(plan[0, :3], nav[0, 9:12])
                    if integrated:
                        if center:
                            np.testing.assert_array_equal(plan[:2], [[0, 0, -20.19, -1], [60, 0, -20.19, 0]])
                            np.testing.assert_array_equal(plan[1::2, 1], ys[:-1])
                        np.testing.assert_allclose(plan[1::2, 2], [-20.19, -21.19, -22.19, -22.19, -22.19])
                        for key in ("depth_m", "next_depth_m"):
                            actions[-1][key] -= 1
                            (folder / "decisions.jsonl").write_text("\n".join(map(json.dumps, actions)))
                            with self.assertRaisesRegex(ValueError, "depth"):
                                route(folder)
                            actions[-1][key] += 1
                        (folder / "decisions.jsonl").write_text("\n".join(map(json.dumps, actions)))
                    nav[0, 9] += 1
                    with self.assertRaisesRegex(ValueError, "spawn"):
                        route(folder)

    def test_center_markers(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pilot_score import check_starts

        with TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "fixed", Path(tmp) / "adaptive"
            for folder in (a, b):
                folder.mkdir()
                (folder / "from-hole.txt").write_text("20200505")
            marker = a / "center-first"
            marker.touch()
            with self.assertRaisesRegex(ValueError, "center-first"):
                check_starts(a, b)
            for folder in (a, b):
                (folder / "adjust-depth").touch()
                (folder / "compensate").touch()
                (folder / "current.txt").write_text("grid")
            with self.assertRaisesRegex(ValueError, "Mixed"):
                check_starts(a, b)
            marker.write_text("bad")
            with self.assertRaisesRegex(ValueError, "center-first"):
                check_starts(a, b)

    def test_approach(self):
        from pilot_score import approach
        nav = np.zeros((2, 15))
        nav[:, 0] = [1.01, 3.01]
        nav[0, 7] = -1
        self.assertEqual(approach(nav, [1., 2., 2.1], [.1, .2, .3]), (2., .2))
        nav[0, 7] = 0
        self.assertEqual(approach(nav, [1.], [.1]), (0., 0.))
