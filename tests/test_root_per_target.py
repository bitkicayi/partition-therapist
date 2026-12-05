"""dev-caches lives in your home: cleaning only it must not demand sudo."""
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from partition_therapist import cli, clean, common
from partition_therapist.clean import Target


def targets():
    return [Target("dev-caches", "dev caches", "", 5, [["rm", "-rf", "/tmp/x"]], needs_root=False),
            Target("journal", "journal", "", 5, [["journalctl", "--vacuum-size=200M"]])]


class RootPerTargetTest(unittest.TestCase):
    def run_clean(self, *args):
        out = io.StringIO()
        with mock.patch.object(clean, "targets", targets), \
             mock.patch.object(common, "is_root", return_value=False), \
             mock.patch.object(common, "log"), \
             mock.patch.object(common, "execute", return_value=True) as ex, redirect_stdout(out):
            rc = cli.main(["--lang", "en", "clean", "--apply", "-y", *args])
        return rc, ex, out.getvalue()

    def test_user_level_target_runs_without_root(self):
        rc, ex, _ = self.run_clean("dev-caches")
        self.assertEqual(rc, 0)
        ex.assert_called_once_with([["rm", "-rf", "/tmp/x"]])

    def test_any_root_target_still_asks_for_sudo(self):
        rc, ex, out = self.run_clean("dev-caches", "journal")
        self.assertEqual(rc, 1)
        ex.assert_not_called()
        self.assertIn("needs root", out)


if __name__ == "__main__":
    unittest.main()
