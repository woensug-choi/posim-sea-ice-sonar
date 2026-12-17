import tempfile
import unittest
from pathlib import Path

import numpy as np

from scene import DATES, waypoints
from sonar import FAN, MOUNT, PACKET, native, trace, terrain


class Survey(unittest.TestCase):
    def test_fixed_plan(self):
        for date in DATES:
            path = waypoints(date)
            self.assertEqual(len(path), 50)
            np.testing.assert_allclose(np.linalg.norm(path[:, :2], axis=1), 300)
            np.testing.assert_allclose(np.diff(path[::2, 1]), 23)
            np.testing.assert_array_equal(path[1::2, 3], np.arange(25))
            np.testing.assert_array_equal(np.sign(path[1::2, 0]), (-1)**np.arange(25))

    def test_upward_first_hit(self):
        with tempfile.TemporaryDirectory() as tmp:
            x = np.arange(-50, 51, dtype=float)
            z = np.full((len(x), len(x)), 2.)
            z[55:61, :] = 4.
            np.savez(Path(tmp) / "20200505.npz", x=x, y=x, draft=z)
            surface = terrain(Path(tmp), "20200505")
            pose = np.array([[0, 0, -20, 0, 0, 0]])
            r = trace(surface, pose)[0]
            heights = 20 - MOUNT - r * FAN[:, 2]
            np.testing.assert_allclose(heights[:240], 2, atol=1e-4)
            np.testing.assert_allclose(heights[320:350], 4, atol=1e-4)

    def test_bad_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            packets = np.zeros(2, dtype=PACKET)
            packets["points"] = 20 * FAN[:, [2, 1, 0]]
            packets.tofile(Path(tmp) / "cloud.bin")
            with self.assertRaises(ValueError):
                native(Path(tmp))

    def test_check_starts_at_first_physics_step(self):
        from unittest.mock import patch
        from sonar import check

        nav = np.zeros((2, 15))
        nav[:, 0] = [600.01, 600.31]
        readings = np.ones((3, 480))
        with patch("sonar.navigation", return_value=(nav, 600.31)), \
                patch("sonar.native", return_value=(np.array([600.01, 600.11, 600.21]), readings)), \
                patch("sonar.terrain"), patch("sonar.trace", return_value=readings), \
                patch("builtins.print"):
            report = check(None, None, DATES[1])
        self.assertAlmostEqual(report["duration_s"], .31)
        self.assertAlmostEqual(report["max_gap_s"], .1)

    def test_missing_keel(self):
        from sonar import plate_faces
        origin = np.array([[0., 0., -20.]])
        direction = FAN[None]
        flat = 18/direction[:, :, 2]
        near = 16/direction[:, :, 2]
        far = np.where(direction[:, :, 1] > .5, near+1, near-1)
        with self.assertRaisesRegex(ValueError, "port_keel"):
            plate_faces(flat, origin, direction, near, far)

    def test_run_identity(self):
        from sonar import navigation
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            np.savetxt(folder / "waypoints.txt", waypoints("20200107"))
            nav = np.zeros((49, 15))
            nav[:, 0] = nav[:, 8] = np.arange(1, 50)
            np.savetxt(folder / "nav.txt", nav)
            (folder / "complete.txt").write_text("49")
            (folder / "sim.log").write_text("".join(
                f"Guide reached waypoint {i} at {i} s\n" for i in range(1, 50)))
            scene = (
                '<sdf><world><plugin name="Guide"><speed>.55</speed></plugin>'
                '<model><link name="sonar_link"><pose relative_to="base_link">'
                '0 0 0.143 0 -1.5707963267948966 0</pose></link></model>'
                '<plugin name="custom::MultibeamSonarSystem"/></world></sdf>')
            (folder / "world.sdf").write_text(scene)
            with self.assertRaises(ValueError):
                navigation(folder, "20200107")
            (folder / "cloud.bin").touch()
            self.assertEqual(navigation(folder, "20200107")[1], 49)
            nav[-1, 0] = 21000.01
            np.savetxt(folder / "nav.txt", nav)
            (folder / "complete.txt").write_text("21000")  # Rounded from 21000.04.
            self.assertEqual(navigation(folder, "20200107")[1], 21000.01)
            (folder / "complete.txt").write_text("21000.1")
            with self.assertRaisesRegex(ValueError, "truncated"):
                navigation(folder, "20200107")
            with self.assertRaises(ValueError):
                navigation(folder, "20200505")
            for stale in [scene.replace("0.143", "0.24"), scene.replace("-1.57", "1.57")]:
                (folder / "world.sdf").write_text(stale)
                with self.assertRaisesRegex(ValueError, "sonar mount"):
                    navigation(folder, "20200107")

    def test_hole_start(self):
        import xml.etree.ElementTree as ET
        from unittest.mock import patch
        from scene import scene
        with tempfile.TemporaryDirectory() as tmp:
            for policy, current in [("depth", None), ("fixed", "current")]:
                with self.assertRaisesRegex(ValueError, "from-hole"):
                    scene(None, DATES[1], Path(tmp)/"invalid", None,
                          pilot=policy, from_hole=True, current=current)
            x = np.arange(2)
            with patch("scene.heavy", return_value=ET.Element("model")) as heavy, \
                    patch("scene.grid", return_value=(x, x, np.zeros((2, 2)))), patch("scene.mesh"):
                for policy in ("fixed", "width", "adaptive"):
                    folder = Path(tmp) / policy
                    scene(None, DATES[1], folder, None, pilot=policy, from_hole=True)
                    self.assertEqual((folder / "from-hole.txt").read_text(), "20200505\n")
                    plan = np.loadtxt(folder / "waypoints.txt")
                    np.testing.assert_array_equal(plan, [[0, 0, -20.19, -1],
                                                         [-60, -46, -20.19, -1],
                                                         [60, -46, -20.19, 0]])
                    np.testing.assert_array_equal(heavy.call_args.args[1], plan[0])

    def test_center_first_plan(self):
        from pilot import next_depth, next_line

        for policy in ("fixed", "width", "adaptive"):
            for y, target in zip([0, 23, 46, -23, -46], [23, 46, -23, -46, 99]):
                self.assertEqual(next_line(policy, y, None, 0, False, True), target)
        self.assertEqual(next_line("adaptive", -23, 20, 0, True, True), -41)
        self.assertEqual(next_line("adaptive", -41, 20, 0, True, True), -46)
        self.assertEqual(next_depth(46, 20, 40, True), 21)
        self.assertEqual(next_depth(-46, 20, 40, True), 20)

    def test_integrated_pair(self):
        import xml.etree.ElementTree as ET
        from unittest.mock import patch
        from scene import scene
        from pilot_score import check_starts

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flow = root / "flow"
            flow.write_text("grid")
            options = dict(pilot="fixed", from_hole=True, adjust_depth=True,
                           current=flow, compensate_current=True)
            for change in (dict(pilot="depth"), dict(pilot=None), dict(from_hole=False),
                           dict(adjust_depth=False), dict(current=None), dict(compensate_current=False)):
                with self.assertRaises(ValueError):
                    scene(None, DATES[1], root / "invalid", None, **(options | change))
                self.assertFalse((root / "invalid").exists())
            fixed, adaptive = root / "fixed", root / "adaptive"
            x = np.arange(2)
            with patch("scene.heavy", return_value=ET.Element("model")), \
                    patch("scene.grid", return_value=(x, x, np.zeros((2, 2)))), patch("scene.mesh"):
                center = root / "center"
                with self.assertRaisesRegex(ValueError, "requires --adjust-depth"):
                    scene(None, DATES[1], center, None, center_first=True)
                scene(None, DATES[1], center, None, center_first=True, rtf=0, **options)
                world = ET.parse(center / "world.sdf")
                self.assertEqual(world.findtext(".//real_time_factor"), "0")
                self.assertEqual(world.findtext(".//max_step_size"), "0.01")
                self.assertEqual((center / "center-first").read_bytes(), b"")
                self.assertEqual((center / "from-hole.txt").read_text(), "20200505\n")
                np.testing.assert_array_equal(np.loadtxt(center / "waypoints.txt"),
                                              [[0, 0, -20.19, -1], [60, 0, -20.19, 0]])
                for folder in (fixed, adaptive, root / "width"):
                    scene(None, DATES[1], folder, None, **(options | dict(pilot=folder.name)))
                    self.assertEqual(ET.parse(folder / "world.sdf").findtext(".//real_time_factor"), "2")
                    self.assertTrue((folder / "adjust-depth").is_file())
                    self.assertFalse((folder / "center-first").exists())
            check_starts(fixed, adaptive)
            check_starts(fixed, root / "width")
            check_starts(root / "width", adaptive)
            for name in ("compensate", "adjust-depth", "current.txt", "world.sdf", "from-hole.txt"):
                path = adaptive / name
                original = path.read_bytes()
                path.write_text("changed")
                with self.assertRaises(ValueError):
                    check_starts(fixed, adaptive)
                path.write_bytes(original)

    def test_full_hole_flight(self):
        import xml.etree.ElementTree as ET
        from unittest.mock import patch
        from scene import scene
        from sonar import navigation

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "flight"
            for date, check in [(DATES[0], False), ("plate", False), (DATES[1], True)]:
                with self.assertRaisesRegex(ValueError, "from-hole"):
                    scene(None, date, folder, None, check=check, from_hole=True)
            model = ET.fromstring(
                '<model><plugin name="Guide"><speed>.72</speed></plugin>'
                '<link name="sonar_link"><pose relative_to="base_link">'
                '0 0 0.143 0 -1.5707963267948966 0</pose></link></model>')
            with patch("scene.heavy", return_value=model):
                scene(None, DATES[1], folder, None, flight=True, from_hole=True)
            plan = np.loadtxt(folder / "waypoints.txt")
            np.testing.assert_array_equal(plan[0], [0, 0, -20.19, -1])
            np.testing.assert_allclose(plan[1:], waypoints(DATES[1]), atol=1e-6)
            nav = np.zeros((50, 15))
            nav[:, 0] = nav[:, 8] = np.arange(1, 51)
            nav[:, 7] = plan[1:, 3]
            nav[0, 9:12] = plan[0, :3]
            np.savetxt(folder / "nav.txt", nav)
            (folder / "complete.txt").write_text("50")
            (folder / "sim.log").write_text("".join(
                f"Guide reached waypoint {i} at {i} s\n" for i in range(1, 51)))
            self.assertEqual(navigation(folder, DATES[1])[1], 50)
            nav[0, 9] = -60
            np.savetxt(folder / "nav.txt", nav)
            with self.assertRaisesRegex(ValueError, "spawn"):
                navigation(folder, DATES[1])
            (folder / "from-hole.txt").write_text("wrong")
            with self.assertRaisesRegex(ValueError, "launch"):
                navigation(folder, DATES[1])
            (folder / "from-hole.txt").unlink()
            with self.assertRaisesRegex(ValueError, "survey plan"):
                navigation(folder, DATES[1])
