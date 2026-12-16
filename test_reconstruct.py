import unittest

import numpy as np
from reconstruct import cells, field_frame, footprints, maps, score


class Mapping(unittest.TestCase):
    def test_january_frame(self):
        np.testing.assert_array_equal(field_frame(np.array([[10., 2.]]), "20200107"), [[-2., 10.]])

    def test_native_cells_and_support(self):
        axis = np.array([0, .44, 1])
        idx = cells(axis, axis, np.array([[0, .3], [.73, 1], [5, 0], [np.nan, 0]]))
        np.testing.assert_array_equal(idx, [3, 8, -1, -1])
        field = dict(x=axis, y=axis, draft=np.array([[np.nan, 2, 2], [2, 2, 2], [2, 2, 2]]))
        path = np.array([[0., 0.]])
        obs = np.array([[[0., 0.], [0., 0.], [.44, .44], [.44, .44], [1., 1.]]])
        z = np.array([[7., 7., 2., 2., 2.]])
        pos = (path, path + [.45, 0], path)
        images, mask = maps(field, pos, obs, z, obs, z)
        self.assertEqual(mask.sum(), 8)
        self.assertEqual(np.isfinite(images[0]).sum(), 1)
        self.assertTrue(np.isnan(images[1, 0, 1]))  # Filled return shifted onto valid cell.
        self.assertEqual(images[2, 1, 1], 2)

    def test_offset_penalized(self):
        ref = np.array([[2., 3.], [3., 4.]])
        dr = ref + .5
        dr[0, 0] = np.nan
        path = np.array([[0., 0.], [1., 1.]])
        result = score(ref, np.isfinite(ref), [ref, dr, ref],
                       (path, path + [3., 4.], path), np.empty((0, 5)))
        self.assertEqual(result["dr"]["coverage"], .75)
        self.assertEqual(result["dr"]["xy_rmse_m"], 5.)
        self.assertEqual(result["dr"]["common"]["rmse_m"], .5)
        self.assertEqual(result["dr"]["within_25cm"], 0)
        self.assertEqual(result["slam"]["common"]["n"], 3)

    def test_overlap_excludes_turns_and_counts_physical_area(self):
        x = np.arange(4)
        y = np.arange(2)
        area = np.array([[1., 2., 1., 1.], [0., 0., 0., 0.]])
        beams = np.zeros((3, 4, 2))
        beams[:, :, 0] = [[0, 0, 1, 1], [3, 3, 0, 0], [1, 1, 2, 2]]
        result = footprints(x, y, area, np.zeros((3, 2)), beams,
                            np.array([0, -1, 1]), np.arange(3))
        self.assertEqual(result["adjacent_overlap"], [2/3])
        self.assertEqual(result["area_fraction_by_lane_end"], [[0, .6], [2, 1]])

    def test_triangle_next_to_hole(self):
        from reconstruct import measured_surface
        axis = np.array([0., 1.])
        valid = np.array([[True, True], [True, False]])
        points = np.array([[.1, .7], [.6, .6], [-.1, 0]])
        np.testing.assert_array_equal(measured_surface(axis, axis, valid, points),
                                      [True, False, False])

    def test_estimated_extent_is_not_clipped_to_field_support(self):
        from reconstruct import survey_extent
        # The last sample pair is real to the estimator, but lies over an
        # extension. The first two pairs have different true/estimated spans.
        actual = np.array([[0., 0.]])
        estimated = np.array([[.5, .5]])
        offsets = np.array([[[0., 0.], [0., 0.], [2., 2.], [2., 2.], [3., 4.], [3., 4.]]])
        real = offsets.copy()
        real[0, 2:4, 0] = 1
        real[0, 4:] = np.nan
        draft = np.array([[1., 3., 2., 4., 4., 6.]])
        image, extended, stats = survey_extent(actual, estimated, offsets, draft, real)
        np.testing.assert_array_equal(image[np.isfinite(image)], [2., 3., 5.])
        np.testing.assert_array_equal(image[extended], [5.])
        self.assertEqual(stats["true_span_m"], [1., 2.])
        self.assertEqual(stats["estimated_span_m"], [2., 2.])
