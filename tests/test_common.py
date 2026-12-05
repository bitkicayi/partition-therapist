import unittest

from partition_therapist.common import human, parse_size


class SizeTest(unittest.TestCase):
    def test_human(self):
        self.assertEqual(human(0), "0B")
        self.assertEqual(human(1536), "1.5K")
        self.assertEqual(human(3 * 1024**3), "3.0G")
        self.assertEqual(human(None), "?")

    def test_parse_size(self):
        self.assertEqual(parse_size("376.0M"), int(376 * 1024**2))
        self.assertEqual(parse_size("48.59MB (100%)"), int(48.59 * 1024**2))
        self.assertEqual(parse_size("1.2GiB"), int(1.2 * 1024**3))
        self.assertEqual(parse_size("0B"), 0)
        self.assertEqual(parse_size("512"), 512)
        self.assertEqual(parse_size("nonsense"), 0)
        self.assertEqual(parse_size("821.7\u00a0MB"), int(821.7 * 1024**2))  # flatpak list
        self.assertEqual(parse_size("2.5 GB"), int(2.5 * 1024**3))


if __name__ == "__main__":
    unittest.main()
