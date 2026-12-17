import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from ice_mesh import export


class IceMesh(unittest.TestCase):
    def test_void_is_extended_only_for_simulation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            np.savez(root / "20200505.npz", x=[0., 1.], y=[0., 1.],
                     draft=[[2., 3.], [4., np.nan]])
            export(root, "20200505", root / "sim")
            model = ET.parse(root / "sim/model.sdf")
            tile = root / "sim" / model.findtext(".//mesh/uri")
            self.assertEqual(tile.read_text().splitlines()[-2:], ["f 1 3 2", "f 3 4 2"])
            self.assertNotIn("nan", tile.read_text())
            export(root, "20200505", root / "field", measured_only=True)
            lines = (root / "field/ice-measured.obj").read_text().splitlines()
            self.assertEqual(lines, ["v 0.000 0.000 -2.000", "v 1.000 0.000 -3.000",
                                     "v 0.000 1.000 -4.000", "f 1 3 2"])
