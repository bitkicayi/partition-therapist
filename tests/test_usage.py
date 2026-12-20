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

    def test_children_are_the_biggest_things_inside(self):
        with tempfile.TemporaryDirectory() as d:
            for name, kib in (("a/deep/er/blob", 400), ("a/deep/two", 200), ("a/loose", 300), ("a/x/f", 100),
                              ("a/y/f", 50), ("a/tiny", 8), ("plain", 20)):
                os.makedirs(os.path.dirname(f"{d}/{name}"), exist_ok=True)
                with open(f"{d}/{name}", "wb") as f:
                    f.write(os.urandom(kib * 1024))
            r = usage.scan(d)
            a, plain = r["entries"]
            self.assertEqual([(c["name"], c["is_dir"]) for c in a["children"]],
                             [("deep", True), ("loose", False), ("x", True)])
            self.assertGreaterEqual(a["children"][0]["size"], 600 * 1024)
            self.assertEqual(a["children"][0]["path"], f"{d}/a/deep")
            self.assertLessEqual(sum(c["size"] for c in a["children"]), a["size"])
            self.assertEqual(plain["children"], [])


if __name__ == "__main__":
    unittest.main()
