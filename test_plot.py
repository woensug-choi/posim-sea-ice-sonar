import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from matplotlib.figure import Figure

from plot import comparison


class ErrorPanel(unittest.TestCase):
    def test_opaque_draft_difference_and_track_only(self):
        axis = np.array([0., 1., 2.])
        draft = np.ones((3, 3))
        estimate = np.array([[0., 1., 2.], [1., np.nan, .9], [1., 1., 1.]])
        path = np.column_stack((axis, axis))
        track = (axis, axis, axis, axis, np.ones(3, dtype=bool))
        panel = (draft, (0., 2., 0., 2.))
        with tempfile.TemporaryDirectory() as directory, patch('plot.panel_image', return_value=panel), \
                patch('plot.field_track', return_value=track), patch.object(Figure, 'savefig', autospec=True) as save:
            folder = Path(directory)
            (folder / 'from-hole.txt').touch()
            comparison(folder, folder, dict(x=axis, y=axis, draft=draft),
                       estimate, estimate, np.zeros_like(draft, bool), path)
            fig = save.call_args.args[0]
        left, middle, right = fig.axes[:3]
        self.assertEqual((len(left.images), len(middle.images)), (1, 3))
        self.assertAlmostEqual(middle.images[0].get_alpha(), .44)
        self.assertEqual((len(right.images), len(right.lines), len(right.collections)), (0, 1, 1))
        np.testing.assert_array_equal(right.lines[0].get_xydata(), path)
        self.assertFalse(any(l.get_visible() for l in right.get_xgridlines()+right.get_ygridlines()))
        err = right.collections[0]
        np.testing.assert_allclose(err.get_array().filled(np.nan), estimate-draft, equal_nan=True)
        self.assertEqual(err.get_clim(), (-.5, .5))
        rgba = err.to_rgba(err.get_array())
        self.assertTrue((rgba[:, :, 3] == 1).all())
        np.testing.assert_array_equal(rgba[1, 1], [1., 1., 1., 1.])
        self.assertGreater(rgba[0, 0, 2], rgba[0, 0, 0])
        self.assertGreater(rgba[0, 2, 0], rgba[0, 2, 2])
