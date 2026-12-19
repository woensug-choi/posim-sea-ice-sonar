import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from sensor_movie import observations, paired_sonar, synchronize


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

    def test_sonar_image_and_cloud_must_share_a_ping(self):
        times = np.array([.1, .2, .4])
        with TemporaryDirectory() as tmp, patch("sensor_movie.native", return_value=(times, times*10)):
            root = Path(tmp)
            folder = root / "frames" / "sonar"
            folder.mkdir(parents=True)
            for stamp in (100000000, 300000000, 400000000):
                (folder / f"{stamp:012d}.ppm").touch()
            files, paired, ranges = paired_sonar(root, np.array([320000000, 400000000]))
            self.assertEqual([int(f.stem) for f in files], [100000000, 400000000])
            np.testing.assert_array_equal(paired, [.1, .4])
            np.testing.assert_allclose(ranges, [1, 4])

    def test_cloud_and_pose_are_causal(self):
        poses = np.zeros((3, 6))
        poses[:, 0] = [10, 20, 30]
        ranges = np.full((3, 480), np.nan)
        ranges[0, 239] = 12
        ranges[2, 240] = 15
        hits, counts, beams = observations(
            np.array([0, 100000000, 300000000]), poses, np.array([.09, .15, .25]),
            ranges, np.array([100000000, 200000000, 249999999, 250000000]))
        np.testing.assert_array_equal(counts, [1, 1, 1, 2])
        np.testing.assert_allclose(hits[:, 0], [10, 20])
        self.assertTrue(np.isnan(beams[1:3]).all())
        self.assertEqual(beams[-1, 1], 15)

    def test_empty_beams_add_no_points(self):
        hits, counts, beams = observations(
            np.array([0]), np.zeros((1, 6)), np.array([0.]), np.full((1, 480), np.nan),
            np.array([0]))
        self.assertEqual(hits.shape, (0, 2))
        self.assertEqual(counts[0], 0)
        self.assertTrue(np.isnan(beams).all())
