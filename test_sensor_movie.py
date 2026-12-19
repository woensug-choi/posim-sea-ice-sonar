import unittest

import numpy as np

from sensor_movie import synchronize


class SynchronizeTest(unittest.TestCase):
    def test_latest_without_lookahead(self):
        stamps = np.array([0, 125000001, 250000000, 600000000])
        ticks = np.array([0, 125000000, 250000000, 600000000])
        np.testing.assert_array_equal(synchronize(stamps, ticks, "nav"), [0, 0, 2, 3])

    def test_missing_or_stale(self):
        ticks = np.arange(0, 501000000, 125000000)
        for samples in ([], [1], [0], [0, 350000001, 500000000]):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                synchronize(np.array(samples), ticks, "sonar")
