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



class Inodes(unittest.TestCase):
    def test_counts_files_and_directories_instead_of_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/many/sub")
            for i in range(5):
                open(f"{d}/many/sub/{i}", "w").close()
            with open(f"{d}/big", "wb") as f:
                f.write(os.urandom(100_000))
            os.link(f"{d}/big", f"{d}/many/also-big")      # one inode, two names
            r = usage.scan(d, inodes=True)
        sizes = {e["name"]: e["size"] for e in r["entries"]}
        self.assertEqual(r["total"], 8)                    # many, sub, five files, big
        self.assertEqual(sizes["many"] + sizes["big"], 8)
        self.assertEqual(r["files"], [])


if __name__ == "__main__":
    unittest.main()
