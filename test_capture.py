from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from capture import capture


class CaptureTest(unittest.TestCase):
    def test_camera_only_optics(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "world.sdf").write_text("""<sdf><world><scene/>
                <model name="bluerov2_heavy_multibeam_sonar"><pose/></model>
                <model name="floe"><link><visual><geometry><mesh><uri>ice.obj</uri>
                </mesh></geometry></visual></link></model></world></sdf>""")
            (folder / "ice.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
            (folder / "nav.txt").write_text("0 " * 14 + "0\n1 " + "0 " * 8 + "2 3 -4 0 0 1\n")
            originals = {p: p.read_bytes() for p in folder.iterdir()}
            capture(folder, folder / "wet", 1)
            capture(folder, folder / "dry", 1, clear=True)
            wet, dry = [ET.parse(folder / d / "view.sdf").find("world") for d in ("wet", "dry")]
            for path, data in originals.items():
                self.assertEqual(path.read_bytes(), data)
            plugin = wet.find("plugin[@name='posim::Underwater']")
            self.assertEqual(plugin.get("filename"), "/opt/posim_ws/install/lib/posim_underwater.so")
            self.assertEqual(plugin.findtext("initial_settings"), "1 0 1 1 0 0 1 0 0 0 1 10 5")
            self.assertIsNone(dry.find("plugin"))
            backdrop = wet.find("model[@name='open_water']")
            self.assertEqual(backdrop.findtext("static"), "true")
            self.assertEqual(len(backdrop.findall("link/visual/geometry/box")), 3)
            self.assertIsNone(backdrop.find(".//collision"))
            self.assertIsNone(dry.find("model[@name='open_water']"))
            for world in (wet, dry):
                self.assertIsNone(world.find("scene/fog"))
                self.assertEqual(world.findtext("model/pose"), "2.0 3.0 -4.0 0.0 0.0 1.0")
                self.assertEqual(len(world.findall(".//sensor")), 3)
            for name in ("floe", "survey", "mount"):
                pose = f"model[@name='camera_{name}']/pose"
                self.assertIsNotNone(wet.findtext(pose))
                self.assertEqual(wet.findtext(pose), dry.findtext(pose))
            # A tethered world has its own lights and POSIM appearance settings.
            source = ET.parse(folder / "world.sdf")
            world = source.find("world")
            ET.SubElement(world.find("scene"), "ambient").text = ".2 .3 .4 1"
            ET.SubElement(world, "light", name="survey")
            tile = world.find("model[@name='floe']//visual")
            tile.append(ET.fromstring("<material><diffuse>.50 .80 .95 1</diffuse></material>"))
            world.append(ET.fromstring("""<plugin name="posim::Underwater" filename="custom">
                <session_nonce>survey</session_nonce></plugin>"""))
            source.write(folder / "world.sdf")
            capture(folder, folder / "survey", 1)
            view = ET.parse(folder / "survey/view.sdf").find("world")
            self.assertEqual(view.findtext("plugin/session_nonce"), "survey")
            self.assertEqual(len(view.findall("light")), 1)
            tile = view.find("model[@name='floe']//visual")
            self.assertEqual(len(tile.findall("material")), 1)
            self.assertEqual(tile.findtext("material/diffuse"), ".50 .80 .95 1")
            self.assertEqual(Path(tile.findtext(".//uri")), (folder / "ice.obj").resolve())
            self.assertEqual(len(view.findall("scene/ambient")), 1)
            self.assertEqual(view.findtext("scene/ambient"), ".2 .3 .4 1")
