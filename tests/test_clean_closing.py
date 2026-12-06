"""after clean runs, it says how it went. a silent prompt makes people wonder."""
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from partition_therapist import cli, clean, common
from partition_therapist.clean import Target


def targets():
    return [Target("oldlogs", "rotated old logs", "", 17670144, [["find", "/var/log", "-delete"]]),
            Target("crash", "crash dumps", "", 1024, [["rm", "-f", "/var/crash/x.crash"]])]


class ClosingLineTest(unittest.TestCase):
    def run_clean(self, results, lang="en"):
        out = io.StringIO()
        with mock.patch.object(clean, "targets", targets), \
             mock.patch.object(common, "is_root", return_value=True), \
             mock.patch.object(common, "log"), \
             mock.patch.object(common, "execute", side_effect=results), redirect_stdout(out):
            rc = cli.main(["--lang", lang, "clean", "--apply", "-y"])
        return rc, out.getvalue()

    def test_each_target_ends_with_a_word(self):
        rc, out = self.run_clean([True, False])
        self.assertEqual(rc, 1)
        self.assertIn("✓ rotated old logs: done (~16.9M). record: /var/log/partition-therapist.log", out)
        self.assertIn("✖ crash dumps: didn't finish", out)

    def test_turkish(self):
        rc, out = self.run_clean([True, True], lang="tr")
        self.assertEqual(rc, 0)
        self.assertIn("✓ rotated old logs: bitti (~16.9M). kayıt: /var/log/partition-therapist.log", out)


if __name__ == "__main__":
    unittest.main()
