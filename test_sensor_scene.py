import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np

from scene import scene


class SensorScene(unittest.TestCase):
    def test_keeps_physics_and_camera_topics_on_the_measured_grid(self):
        robot = ET.fromstring("""<model name="bluerov2_heavy_multibeam_sonar">
          <link name="base_link"><sensor type="camera">
            <pose/><topic/><update_rate/><camera><image><width/><height/></image>
              <clip><far/></clip></camera>
          </sensor></link></model>""")
        with tempfile.TemporaryDirectory() as tmp, patch("scene.heavy", return_value=robot) as heavy:
            root = Path(tmp)
            folder = root / "run"
            x, y = np.arange(80, 290, 5), np.arange(-90, 91, 5)
            np.savez(root / "20200505.npz", x=x, y=y, draft=np.ones((len(y), len(x))))
            scene(None, "20200505", folder, root, sensors=True)
            self.assertTrue(heavy.call_args.kwargs["camera"])
            world = ET.parse(folder / "world.sdf").find("world")
            self.assertIsNotNone(world.find("plugin[@name='custom::MultibeamSonarSystem']"))
            self.assertIsNotNone(world.find("plugin[@name='gz::sim::systems::Physics']"))
            self.assertIsNotNone(world.find("plugin[@name='posim::Underwater']"))
            self.assertTrue(list(folder.glob("ice_*.obj")))
            views = {c.findtext('topic'): c for c in world.findall(".//sensor[@type='camera']")}
            self.assertEqual(set(views), {"/ice/onboard", "/ice/observer"})
            self.assertAlmostEqual(float(views["/ice/onboard"].findtext("pose").split()[4]),
                                   -np.deg2rad(25))
            self.assertEqual(views["/ice/onboard"].findtext("camera/clip/far"), "70")
            self.assertEqual(views["/ice/observer"].findtext("camera/image/width"), "960")
            np.testing.assert_allclose(np.loadtxt(folder / "waypoints.txt")[:, 0], [162.8, 194])

    def test_does_not_override_existing_missions(self):
        for opts in (dict(check=True), dict(flight=True), dict(ray_skips=0), dict(tether="demo"),
                     dict(pilot="fixed"), dict(from_hole=True)):
            with self.subTest(opts=opts), self.assertRaisesRegex(ValueError, "--sensors"):
                scene(None, "20200505", None, None, sensors=True, **opts)
