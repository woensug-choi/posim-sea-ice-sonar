import unittest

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

    def test_unobservable(self):
        for z in (np.ones_like(self.x), 2 + np.sin((self.x+self.y)/3),
                  np.full_like(self.x, np.nan)):
            corrected, edges = solve(self.xy, self.line, self.offsets, z)
            self.assertEqual(edges.shape, (0, 5))
            np.testing.assert_array_equal(corrected, self.xy)
