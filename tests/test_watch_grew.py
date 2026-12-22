import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from partition_therapist import status, watch

from .helpers import run_cli

DAY, M, G = 86400, 1024**2, 1024**3
NOW = 1_800_000_000


def page(days_ago, dirs):
    return {"t": NOW - days_ago * DAY, "dirs": {"/": dirs}}


class Growth(unittest.TestCase):
    def grew(self, *pages):
        g = watch.growth(list(pages), "/", now=NOW)
        return g and [(d["path"], d["grew"]) for d in g["dirs"]]

    def test_names_the_deepest_directory_that_explains_it(self):
        old = page(6, {"/var": 10 * G, "/var/lib": 9 * G, "/var/lib/docker": 8 * G, "/home": 5 * G})
        new = page(0, {"/var": 14 * G, "/var/lib": 13 * G, "/var/lib/docker": 12 * G, "/home": 6 * G})
        self.assertEqual(self.grew(old, new), [("/var/lib/docker", 4 * G), ("/home", G)])

    def test_new_directory_counts_from_the_threshold_and_small_growth_is_ignored(self):
        old = page(3, {"/a": G})
        new = page(0, {"/a": G + 5 * M, "/b": G})
        self.assertEqual(self.grew(old, new), [("/b", G - watch.MIN_DIR)])

    def test_needs_two_pages_a_day_apart_and_forgets_old_ones(self):
        self.assertIsNone(self.grew(page(0, {"/a": G})))
        self.assertIsNone(self.grew(page(0.1, {"/a": G}), page(0, {"/a": 9 * G})))
        self.assertIsNone(self.grew(page(20, {"/a": G}), page(0, {"/a": 9 * G})))


class Notes(unittest.TestCase):
    def test_dir_sizes_stops_at_the_depth_but_counts_everything(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/a/b/c/e")
            with open(f"{d}/a/b/c/e/f", "wb") as f:
                f.write(os.urandom(200_000))
            with mock.patch.object(watch, "MIN_DIR", 100_000):
                sizes = watch.dir_sizes(d)
        self.assertEqual(sorted(sizes), [f"{d}/a", f"{d}/a/b", f"{d}/a/b/c"])
        self.assertGreaterEqual(sizes[f"{d}/a"], 200_000)

    def test_directory_names_are_written_for_the_owner_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "history.jsonl"
            fss = [{"target": d, "used": 1, "size": 2, "fstype": "ext4"},
                   {"target": "/mnt/nas", "used": 1, "size": 2, "fstype": "nfs4"}]
            with mock.patch.object(status, "filesystems", return_value=fss):
                watch.record(now=NOW - 40 * DAY, path=p, dirs=True)
                watch.record(now=NOW, path=p, dirs=True)
            pages = watch.dir_history(watch.dirs_path(p))
            self.assertEqual(len(pages), 1)                       # the 40 day old one is dropped
            self.assertEqual(list(pages[0]["dirs"]), [d])         # the network share is not walked
            self.assertEqual(stat.S_IMODE(os.stat(watch.dirs_path(p)).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o644)


class CommandLine(unittest.TestCase):
    def test_demo_watch_names_what_grew(self):
        self.assertIn("grew in the last 7 days: /var/lib/docker +6.2G", run_cli("--demo", "watch").stdout)
        self.assertIn("son 7 günde büyüyenler", run_cli("--demo", "watch", lang="tr").stdout)


if __name__ == "__main__":
    unittest.main()
