import tempfile
import unittest
from unittest import mock

from partition_therapist import clean, i18n
from tests.helpers import cp

SNAP_LIST = """Name    Version   Rev    Tracking       Publisher   Notes
core20  20240416  2318   latest/stable  canonical** base
core20  20240111  2105   latest/stable  canonical** base,disabled
lxd     5.0.3     27948  5.0/stable/…   canonical** disabled
htop    3.3.0     4210   latest/stable  maxiberta   -
"""


class CleanTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_snap_disabled_revisions(self):
        with tempfile.TemporaryDirectory() as d:
            with open(f"{d}/core20_2105.snap", "wb") as f:
                f.write(b"\0" * 4096)
            with mock.patch.object(clean, "SNAP_DIR", d), \
                 mock.patch.object(clean, "have", return_value=True), \
                 mock.patch.object(clean, "run", return_value=cp(SNAP_LIST)):
                t = clean._snaps()
        self.assertEqual(t.steps, [["snap", "remove", "core20", "--revision=2105"],
                                   ["snap", "remove", "lxd", "--revision=27948"]])
        self.assertEqual(t.size, 4096)  # the missing lxd file is simply not counted

    def test_journal_keeps_200m(self):
        out = "Archived and active journals take up 1.2G in the file system."
        with mock.patch.object(clean, "run", return_value=cp(out)):
            t = clean._journal()
        self.assertEqual(t.size, int(1.2 * 1024**3) - 200 * 1024**2)
        self.assertEqual(t.steps, [["journalctl", "--vacuum-size=200M"]])

    def test_journal_under_limit_does_nothing(self):
        with mock.patch.object(clean, "run", return_value=cp("journals take up 150.0M in the file")):
            t = clean._journal()
        self.assertEqual((t.size, t.steps), (0, []))

    def test_autoremove_counts_installed_size_and_kernels(self):
        def fake(argv, timeout=60):
            if argv[0] == "apt-get":
                return cp("Remv linux-image-5.15.0-91-generic [5.15.0-91.101]\nRemv libfoo1 [1.0]\n")
            return cp("1000\n24\n")
        with mock.patch.object(clean, "run", side_effect=fake):
            t = clean._autoremove()
        self.assertEqual(t.size, 1024 * 1024)
        self.assertIn("2 packages", t.note)
        self.assertIn("1 of them", t.note)

    def test_docker_without_access_is_unavailable(self):
        with mock.patch.object(clean, "have", return_value=True), \
             mock.patch.object(clean, "run", return_value=cp("", rc=1)):
            t = clean._docker()
        self.assertFalse(t.available)

    def test_one_broken_collector_does_not_break_the_rest(self):
        def boom():
            raise RuntimeError("nope")
        ok = lambda: clean.Target("x", "x", "", 1, [["true"]])  # noqa: E731
        with mock.patch.object(clean, "COLLECTORS", [boom, ok]):
            ts = clean.targets()
        self.assertFalse(ts[0].available)
        self.assertIn("nope", ts[0].note)
        self.assertTrue(ts[1].available)


if __name__ == "__main__":
    unittest.main()
