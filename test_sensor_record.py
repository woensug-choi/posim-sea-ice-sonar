from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from sensor_record import ppm, save


class SensorRecordTest(unittest.TestCase):
    def setUp(self):
        stamp = SimpleNamespace(sec=0, nanosec=123)
        self.msg = SimpleNamespace(header=SimpleNamespace(stamp=stamp), width=1, height=2,
                                   encoding="rgb8", step=4, data=b"abcXdefY")

    def test_padded_rgb_and_filename(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            self.assertEqual(save(folder, -1, self.msg), 123)
            path = folder / "000000000123.ppm"
            self.assertEqual(list(folder.iterdir()), [path])
            self.assertEqual(path.read_bytes(), b"P6\n1 2\n255\nabcdef")
            with self.assertRaises(ValueError):
                save(folder, 123, self.msg)
            self.msg.header.stamp.sec = 2
            with self.assertRaises(ValueError):
                save(folder, 123, self.msg)

    def test_bgr(self):
        self.msg.encoding = "BGR8"
        self.assertEqual(ppm(self.msg), b"P6\n1 2\n255\ncbafed")
        self.msg.step = 3
        self.msg.data = b"abcdef"
        self.assertEqual(ppm(self.msg), b"P6\n1 2\n255\ncbafed")

    def test_invalid_frame(self):
        for key, value in (("data", b"abc"), ("step", 2), ("encoding", "mono8")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                ppm(SimpleNamespace(**{**vars(self.msg), key: value}))


if __name__ == "__main__":
    unittest.main()
