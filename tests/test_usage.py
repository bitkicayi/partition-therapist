import os
import tempfile
import unittest

from partition_therapist import usage


class ScanTest(unittest.TestCase):
    def test_sizes_and_hardlinks(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/big/inner")
            os.makedirs(f"{d}/small")
            with open(f"{d}/big/inner/blob", "wb") as f:
                f.write(os.urandom(256 * 1024))
            with open(f"{d}/small/note", "wb") as f:
                f.write(b"x" * 10)
            os.link(f"{d}/big/inner/blob", f"{d}/big/same-blob")
            r = usage.scan(d, top_files=5)
            names = [e["name"] for e in r["entries"]]
            self.assertEqual(names[0], "big")
            self.assertGreaterEqual(r["entries"][0]["size"], 256 * 1024)
            # the hard link is counted once in total
            self.assertLess(r["total"], 2 * 256 * 1024)
            self.assertTrue(r["files"][0]["path"].endswith("blob"))
            self.assertEqual(r["errors"], 0)


if __name__ == "__main__":
    unittest.main()
