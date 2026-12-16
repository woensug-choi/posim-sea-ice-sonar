import unittest
from unittest.mock import patch

import numpy as np

from slam import solve


class Registration(unittest.TestCase):
    def setUp(self):
        x = np.linspace(0, 120, 401)
        self.line = np.arange(2).repeat(len(x))
        self.truth = np.column_stack((np.r_[x, x[::-1]], self.line*22))
        self.xy = self.truth + self.line[:, None]*[.42, -.31]
        self.offsets = np.zeros((len(self.xy), 480, 2), np.float32)
        self.offsets[:, :, 1] = np.linspace(-27, 27, 480)
        self.x, self.y = np.moveaxis(self.truth[:, None]+self.offsets, -1, 0)

    def test_shift(self):
        z = 2 + .3*np.sin(self.x/2) + .4*np.cos(self.y/3)
        z[:, ::7] = np.nan
        corrected, edges = solve(self.xy, self.line, self.offsets, z.astype('f'))
        self.assertGreaterEqual(len(edges), 3)
        self.assertLess(np.max(abs(edges[:, 2:4]-[-.42, .31])), .05)
        np.testing.assert_array_equal(corrected[0], self.truth[0])
        self.assertLess(np.linalg.norm(corrected[-1]-self.truth[-1]), .1)

    def test_reverse_shift_with_outliers(self):
        z = 2 + .3*np.sin(self.x/2) + .4*np.cos(self.y/3)
        z[::11, ::13] += .6
        xy = self.truth + self.line[:, None]*[-.64, .53]
        _, edges, sigma = solve(xy, self.line, self.offsets, z, return_sigma=True)
        self.assertGreaterEqual(len(edges), 3)
        self.assertLess(np.max(abs(edges[:, 2:4]-[.64, -.53])), .05)
        self.assertGreater(sigma, 0.)
        self.assertLess(sigma, .3*np.sqrt(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum()/400))

    def test_sigma(self):
        xy = np.array([[0., 0.], [400., 0.], [500., 0.]])
        args = xy, np.full(3, -1), None, None
        _, _, sigma = solve(*args, return_sigma=True)
        self.assertAlmostEqual(sigma, .3*np.sqrt(500/400))
        # Equal odometry and registration precision halve the variance at 400 m.
        with patch('slam._edges', return_value=[(0, 1, 0., 0., 1/.3**2)]):
            _, _, sigma = solve(*args, return_sigma=True)
        self.assertAlmostEqual(sigma, .3*np.sqrt(.5 + 100/400))

    def test_unobservable(self):
        for z in (np.ones_like(self.x), 2 + np.sin((self.x+self.y)/3),
                  np.full_like(self.x, np.nan)):
            corrected, edges = solve(self.xy, self.line, self.offsets, z)
            self.assertEqual(edges.shape, (0, 5))
            np.testing.assert_array_equal(corrected, self.xy)
