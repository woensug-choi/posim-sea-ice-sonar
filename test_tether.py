import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np

from scene import DATES, hole_draft, scene


class TetherSurvey(unittest.TestCase):
    query = ".//plugin[@name='posim::TetherSystem']"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        assets = self.root / "heavy"
        assets.mkdir()
        (assets / "body.obj").touch()
        (assets / "jacket.png").touch()
        (assets / "visuals.xml").write_text("""<appearance>
            <body><visual name="body"><geometry><mesh><uri>body.obj</uri></mesh></geometry>
            <material><pbr><metal><albedo_map>jacket.png</albedo_map></metal></pbr></material>
            </visual></body>
            <sonar><material><diffuse>.03 .04 .05 1</diffuse></material></sonar>
            </appearance>""")
        self.template = self.root / "ice.sdf.in"
        self.template.write_text("""<sdf><world>
            <scene><ambient>.2 .3 .4 1</ambient></scene>
            <light name="key"/>
            <plugin name="posim::Underwater" filename="posim_underwater"/>
            <gui><plugin filename="MinimalScene"><camera_pose/></plugin>
                <plugin filename="posim_underwater_gui"/></gui>
            <model name="guide"><pose>-7 0 -1.57 0 0 0</pose></model>
            <model name="survey_systems"><plugin name="posim::TetherSystem" filename="TetherSystem">
            <anchor>-7 0 -1.87</anchor><attachment>-.25 0 .155</attachment>
            <initial_length>3.52</initial_length><min_length>3.52</min_length>
            <max_length>300</max_length><mesh_model>floe</mesh_model>
            <visual_brightness>1.25</visual_brightness>
            <spacing>.06</spacing><diameter>.003</diameter><mass_per_m>.0082</mass_per_m>
            <payout_on>.35</payout_on><payout_off>.28</payout_off><reel_mass>.18</reel_mass>
            </plugin></model></world></sdf>""")

    def build(self, name, date="plate", **options):
        folder = self.root / name
        robot = ET.fromstring("""<model name="bluerov2_heavy_multibeam_sonar">
            <link name="base_link"><visual name="base_link_visual"/></link>
            <link name="sonar_link"><visual/></link></model>""")
        with patch("scene.heavy", return_value=robot) as heavy:
            scene(None, date, folder, self.root, **options)
            live = options.get("tether") is not None and not options.get("flight", False)
            self.assertEqual(heavy.call_args.kwargs["camera"], live)
        return ET.parse(folder / "world.sdf")

    def test_plain_and_tethered_plate(self):
        plain = self.build("plain")
        self.assertIsNone(plain.find(self.query))
        self.assertIsNone(plain.find(".//model[@name='guide']"))
        short = self.build("short", tether=self.template)
        self.assertEqual(short.findtext(".//real_time_factor"), "1")
        fast = self.build("fast", tether=self.template, rtf=0)
        self.assertEqual(fast.findtext(".//real_time_factor"), "0")
        winch = short.find(self.query)
        self.assertIsNone(winch.find("mesh_model"))
        np.testing.assert_allclose(np.fromstring(winch.findtext("anchor"), sep=" "), [0, 0, -2.3])
        self.assertAlmostEqual(float(winch.findtext("initial_length")),
                               np.hypot(8.25, 20.19 - .155 - 2.3) + .05)
        original = ET.parse(self.template).find(self.query)
        for key in ("visual_brightness", "spacing", "diameter", "mass_per_m", "payout_on", "payout_off", "reel_mass"):
            self.assertEqual(winch.findtext(key), original.findtext(key))

    def test_tether_view_uses_installed_materials_and_lighting(self):
        plain = self.build("plain")
        self.assertIsNone(plain.find(".//plugin[@name='posim::Underwater']"))
        self.assertIsNotNone(plain.find(".//visual[@name='base_link_visual']"))
        wet = self.build("wet", tether=self.template)
        self.assertIsNone(wet.find(".//visual[@name='base_link_visual']"))
        for tag, name in (("uri", "body.obj"), ("albedo_map", "jacket.png")):
            value = wet.findtext(f".//visual[@name='body']//{tag}")
            self.assertEqual(Path(value), (self.root / "heavy" / name).resolve())
        self.assertEqual(wet.findtext(".//link[@name='sonar_link']/visual/material/diffuse"),
                         ".03 .04 .05 1")
        self.assertIsNotNone(wet.find("world/plugin[@name='posim::Underwater']"))
        self.assertIsNotNone(wet.find("world/gui/plugin[@filename='posim_underwater_gui']"))
        self.assertEqual(wet.findtext("world/scene/ambient"), ".2 .3 .4 1")
        self.assertEqual(len(wet.findall("world/light")), 1)

    def test_local_draft_and_flight_without_mesh(self):
        axis = np.array([-1., 0., 1.])
        np.savez(self.root / (DATES[1] + ".npz"), x=axis, y=axis, draft=np.full((3, 3), 2.02))
        with self.assertRaisesRegex(ValueError, "reach"):
            self.build("full", DATES[1], flight=True, tether=self.template)
        # The full --flight route needs more than 300 m. Change the guide
        # length too, so a hard-coded outlet clearance would fail this test.
        longer = ET.parse(self.template)
        longer.find(self.query + "/max_length").text = "320"
        longer.find(self.query + "/anchor").text = "-7 0 -1.97"
        longer.write(self.template)
        for name in ("check", "flight"):
            world = self.build(name, DATES[1], tether=self.template, **{name: True})
            pose = np.fromstring(world.findtext(".//model[@name='guide']/pose"), sep=" ")
            anchor = np.fromstring(world.findtext(self.query + "/anchor"), sep=" ")
            np.testing.assert_allclose(pose[:3], [0, 0, -2.02])
            np.testing.assert_allclose(anchor, [0, 0, -2.42])
            self.assertEqual(world.find(".//mesh") is None, name == "flight")
            if name == "check":
                self.assertIsNotNone(world.find(".//model[@name='floe']//visual/material/diffuse"))
                tile = (self.root / name / "ice_0_0.obj").read_text()
                self.assertEqual(tile.count("vn "), 9)
                self.assertIn("f 1//1 4//4 2//2", tile)

    def test_off_grid_hole_uses_mesh_diagonal(self):
        draft = np.array([[1., 3.], [5., 9.]])
        self.assertEqual(hole_draft([-1., 3.], [-1., 3.], draft), 2.5)
        self.assertEqual(hole_draft([-3., 1.], [-3., 1.], draft), 6.5)

    def test_old_guide_at_outlet_is_rejected(self):
        old = ET.parse(self.template)
        old.find(self.query + "/anchor").text = "-7 0 -1.57"
        old.write(self.template)
        with self.assertRaisesRegex(ValueError, "updated ice_survey"):
            self.build("old", tether=self.template)
