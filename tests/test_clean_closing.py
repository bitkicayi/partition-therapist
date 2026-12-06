"""after clean runs, it says how it went. a silent prompt makes people wonder."""
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from partition_therapist import cli, clean, common, status
from partition_therapist.clean import Target


def targets():
    return [Target("oldlogs", "rotated old logs", "", 17670144, [["find", "/var/log", "-delete"]]),
            Target("crash", "crash dumps", "", 1024, [["rm", "-f", "/var/crash/x.crash"]])]


class ClosingLineTest(unittest.TestCase):
    def run_clean(self, results, lang="en", avail=(100, 15_200_000 + 100, 15_200_100, 15_200_100)):
        out = io.StringIO()
        fss = [[{"avail": v}] for v in avail]
        with mock.patch.object(clean, "targets", targets), \
             mock.patch.object(status, "filesystems", side_effect=fss), \
             mock.patch.object(common, "is_root", return_value=True), \
             mock.patch.object(common, "log"), \
             mock.patch.object(common, "execute", side_effect=results), redirect_stdout(out):
            rc = cli.main(["--lang", lang, "clean", "--apply", "-y"])
        return rc, out.getvalue()

    def test_each_target_ends_with_a_word(self):
        rc, out = self.run_clean([True, False])
        self.assertEqual(rc, 1)
        self.assertIn("✓ rotated old logs: done. estimated ~16.9M, the disk says 14.5M. record: /var/log/partition-therapist.log", out)
        self.assertIn("✖ crash dumps: didn't finish", out)
        self.assertIn("freed in total, according to the disk: 14.5M", out)

    def test_turkish(self):
        rc, out = self.run_clean([True, True], lang="tr")
        self.assertEqual(rc, 0)
        self.assertIn("✓ rotated old logs: bitti. tahmin ~16.9M, diske göre 14.5M. kayıt: /var/log/partition-therapist.log", out)

    def test_someone_else_writing_meanwhile_is_not_negative(self):
        rc, out = self.run_clean([True, True], avail=(500, 100, 100, 100))
        self.assertIn("the disk says 0B", out)


if __name__ == "__main__":
    unittest.main()
