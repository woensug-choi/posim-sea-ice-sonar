import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from current_score import HEADER, compare, telemetry, tracking


class Current(unittest.TestCase):
    def test_direction_and_turn(self):
        nav = np.zeros((7, 15))
        nav[:, 0] = np.arange(7)
        nav[:, 7] = [0, 0, 0, -1, 1, 1, 1]
        nav[:, 9] = [-.8, 0, .8, 1, .6, 0, -.6]
        nav[:, 10] = [1, 1, 1, 5, 8, 8, 8]
        plan = np.zeros((4, 4))
        plan[:, 3] = [-1, 0, -1, 1]
        plan[3, 1] = 10
        stats, cross = tracking(nav, plan, .5)
        self.assertAlmostEqual(stats["forward"]["projected_mean_m_s"], .8)
        self.assertAlmostEqual(stats["reverse"]["projected_mean_m_s"], .6)
        self.assertAlmostEqual(stats["total"]["velocity_rmse_m_s"], np.sqrt(.0104))
        self.assertAlmostEqual(stats["total"]["cross_track_rmse_m"], np.sqrt(2.5))
        self.assertTrue(np.isnan(cross[3]))

        launch = np.vstack(([0, 0, -20.19, -1], plan))
        self.assertEqual(tracking(nav, launch, .5)[0], stats)
        for label in (-1, 0, 1.5, 2):
            launch[-1, 3] = label
            with self.assertRaisesRegex(ValueError, "lane labels"):
                tracking(nav, launch, .5)

    def test_integrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for policy, y in (("fixed", -23), ("adaptive", -26)):
                run = folder / policy
                run.mkdir()
                (run / "policy.txt").write_text(policy)
                (run / "from-hole.txt").write_text("20200505")
                (run / "adjust-depth").touch()
                (run / "compensate").touch()
                (run / "world.sdf").write_text("same")
                (run / "current.txt").write_text("141 -350 -350 5\n"+".03 .04\n"*141**2)
                np.savetxt(run / "waypoints.txt", [[0, 0, -20.19, -1], [-60, -46, -20.19, -1],
                                                   [60, -46, -20.19, 0], [60, y, -21.19, -1],
                                                   [-60, y, -21.19, 1]])
                nav = np.zeros((22, 15))
                nav[:, 0] = np.arange(22)*.5
                nav[:, 7] = [-1]+[0]*10+[-1]+[1]*10
                nav[1:11, 10] = -46
                nav[12:, 10] = y
                nav[1, 9] = -51
                np.savetxt(run / "nav.txt", nav)
                log = np.zeros_like(nav)
                log[:, 0] = nav[:, 0]
                log[:, 7:11] = [.03, .04, .03, .04]
                log[:, 11] = log[:, 14] = 1
                np.savetxt(run / "current.csv", log, delimiter=",", header=HEADER, comments="")
            compare(None, folder, integrated=True)
            (run / "center-first").touch()
            with self.assertRaises(ValueError):
                compare(None, folder, integrated=True)
            (run / "center-first").unlink()
            report = json.loads((folder / "current.json").read_text())
            for policy in ("fixed", "adaptive"):
                total = report[policy]["tracking"]["total"]
                self.assertEqual(total["samples"], 19)
                self.assertEqual(total["cross_track_rmse_m"], 0)
            for name in ("policy.txt", "from-hole.txt", "adjust-depth", "compensate",
                         "world.sdf", "current.txt"):
                marker = run / name
                original = marker.read_bytes()
                if original:
                    marker.write_text("wrong")
                else:
                    marker.unlink()
                with self.assertRaises(ValueError):
                    compare(None, folder, integrated=True)
                marker.write_bytes(original)
            log[:, 11] = 0
            np.savetxt(run / "current.csv", log, delimiter=",", header=HEADER, comments="")
            with self.assertRaisesRegex(ValueError, "compensation state"):
                compare(None, folder, integrated=True)

    def test_half_lane_startup(self):
        plan = np.array([[0, 0, -20.19, -1], [60, 0, -20.19, 0],
                         [60, 23, -21.19, -1], [-60, 23, -21.19, 1]])
        nav = np.zeros((7, 15))
        nav[:, 0] = np.arange(7)
        nav[:, 7] = [0, 0, 0, -1, 1, 1, 1]
        nav[:, 9] = [0, 9, 11, 60, 48, 0, -50]
        stats, cross = tracking(nav, plan, 50, center_first=True)
        self.assertEqual(stats["forward"]["samples"], 1)
        self.assertEqual(stats["reverse"]["samples"], 3)
        self.assertTrue(np.isnan(cross[:2]).all())

    def test_startup_and_force(self):
        rows = np.zeros((22, 15))
        rows[:, 0] = np.arange(22)*.5
        rows[:, 7:9] = [.03, .04]
        rows[20:, 9:11] = [.03, .04]
        rows[1:, 14] = 1
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "current.csv"
            np.savetxt(path, rows, delimiter=",", header=HEADER, comments="")
            stats = telemetry(path, rows, False)
            self.assertAlmostEqual(stats["current_rmse_m_s"], .05*np.sqrt(20/22))
            self.assertEqual(stats["current_rmse_after_10s_m_s"], 0)
            with self.assertRaises(ValueError):
                telemetry(path, rows, True)
