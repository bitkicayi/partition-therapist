import os
import tempfile
import unittest
from unittest import mock

from partition_therapist import i18n, reflect
from partition_therapist.reflect import Note

from .helpers import run_cli


class Keys(unittest.TestCase):
    def test_a_key_does_not_depend_on_the_language_or_the_count(self):
        a = Note("trash", "trash", 1, "", steps=[["gio", "trash", "--empty"]])
        b = Note("trash", "çöp", 2, "", steps=[["gio", "trash", "--empty"]])
        self.assertEqual(a.key, b.key)
        self.assertEqual(Note("env", "x", 1, "", steps=[["rm", "-rf", "/h/a/.venv"]]).key, "env:/h/a/.venv")


class Remembering(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        patch = mock.patch.object(reflect, "user_home", return_value=self.tmp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_ignore_hides_and_unignore_brings_back(self):
        ns = [Note("trash", "trash", 1, ""), Note("kernels", "kernels", 2, "")]
        with mock.patch.object(reflect, "all_notes", return_value=ns):
            reflect.ignore(["trash"])
            reflect.ignore(["trash"])
            self.assertEqual(reflect.ignored(), ["trash"])
            self.assertEqual([n.kind for n in reflect.notes()], ["kernels"])
            reflect.unignore(["trash"])
            self.assertEqual(len(reflect.notes()), 2)
        self.assertTrue(os.path.exists(f"{self.tmp.name}/.config/partition-therapist/ignore"))


class CommandLine(unittest.TestCase):
    def test_list_and_bring_back(self):
        import io
        from contextlib import redirect_stdout
        from partition_therapist import cli
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as home, redirect_stdout(out), \
             mock.patch.object(reflect, "user_home", return_value=home):
            reflect.ignore(["trash", "env:/h/.venv"])
            self.assertEqual(cli.main(["--lang", "en", "reflect", "--ignored"]), 0)
            self.assertEqual(cli.main(["--lang", "en", "reflect", "--unignore", "1"]), 0)
            self.assertEqual(reflect.ignored(), ["env:/h/.venv"])
        self.assertIn("[2] env:/h/.venv", out.getvalue())
        self.assertIn("back on the list: trash", out.getvalue())

    def test_bad_number(self):
        r = run_cli("--demo", "reflect", "--ignore", "99")
        self.assertEqual(r.returncode, 2)

    def test_ignoring_in_the_demo_says_so(self):
        r = run_cli("--demo", "reflect", "--ignore", "1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("won't mention again", r.stdout)

    def test_ignore_and_apply_do_not_mix(self):
        self.assertEqual(run_cli("--demo", "reflect", "--ignore", "1", "--apply").returncode, 2)


if __name__ == "__main__":
    unittest.main()
