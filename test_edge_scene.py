import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import numpy as np

from scene import scene


class EdgeScene(unittest.TestCase):
    def test_world_and_planner_inputs(self):
        axis = np.arange(-131, 132)
        draft = np.full((len(axis), len(axis)), .25)
        draft[131, 131] = 3.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / "flow"
            current.write_text("fixture\n")
            for variant, bounds in (("near", (-17, 13, -8, 27)), ("far", (-21, 21, -27, 8)),
                                    ("wide", (-17, 13, -8, 49))):
                folder = root / variant
                with patch("scene.grid", return_value=(axis, axis, draft)), \
                     patch("scene.heavy", return_value=ET.Element("model")), \
                     patch("scene.mesh") as mesh:
                    scene(None, "20200505", folder, None, current=current,
                          compensate_current=True, edge_probe=variant, rtf=0)
                _, _, x, y, z = mesh.call_args.args
                np.testing.assert_array_equal(x, axis[1:-1])
                np.testing.assert_array_equal(y, axis[1:-1])
                left, right, bottom, top = bounds
                expected = np.zeros((261, 261))
                expected[130+bottom:131+top, 130+left:131+right] = 1
                expected[130, 130] = 3
                np.testing.assert_array_equal(z, expected)
                self.assertEqual(ET.parse(folder / "world.sdf").findtext(".//real_time_factor"), "0")
                self.assertEqual({p.name for p in folder.iterdir()},
                                 {"world.sdf", "current.txt", "compensate", "policy.txt", "waypoints.txt"})
                self.assertEqual((folder / "policy.txt").read_text(), "explore\n")
                self.assertEqual((folder / "current.txt").read_bytes(), current.read_bytes())
                np.testing.assert_array_equal(np.loadtxt(folder / "waypoints.txt"),
                                              [[0, 0, -20.19, -1], [4, 0, -20.19, 0]])

    def test_rejects_incompatible_modes_before_writing(self):
        for change in (dict(date="20200107"), dict(current=None), dict(compensate_current=False),
                       dict(pilot="fixed"), dict(check=True), dict(flight=True), dict(from_hole=True),
                       dict(center_first=True), dict(adjust_depth=True)):
            options = dict(date="20200505", current=Path("flow"), compensate_current=True)
            options.update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "--edge-probe"):
                scene(None, folder=None, data=None, edge_probe="near", **options)

    def test_rolling_checks_are_limited_to_short_floe(self):
        for variant, distance in (("near", 3), ("wide", 1), (None, 4)):
            with self.subTest(variant=variant, distance=distance), self.assertRaisesRegex(ValueError, "decision-m"):
                scene(None, "20200505", None, None, current=Path("flow"),
                      compensate_current=True, edge_probe=variant, decision_m=distance)
