"""reflect's new notes, and running the ones you pick."""
import io
import json
import os
import pwd
import stat
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

from partition_therapist import cli, common, i18n, reflect, status
from partition_therapist.reflect import Note
from tests.helpers import run_cli
from tests.test_reflect import mkfile

DAY = 86400
M = 1024**2


def age(path, days):
    """Backdates a directory and everything directly inside it."""
    t = time.time() - days * DAY
    for e in os.scandir(path):
        os.utime(e.path, (t, t), follow_symlinks=False)
    os.utime(path, (t, t))


class Home(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = self.tmp.name

    def p(self, rel):
        return os.path.join(self.home, rel)


class NewNotesTest(Home):
    def test_platformio_build_output_only_when_idle(self):
        for proj, days in (("old-robot", 60), ("busy-robot", 2)):
            open(os.path.join(os.makedirs(self.p(proj)) or self.p(proj), "platformio.ini"), "w").close()
            mkfile(self.p(f"{proj}/.pio/build/esp32/firmware.bin"), 4096)
            age(self.p(f"{proj}/.pio/build/esp32"), days)
        with mock.patch.object(reflect, "MIN_BUILD", 1):
            _v, _n, pios = reflect.walk_home(self.home)
            [n] = reflect._pio_build_notes(self.home, pios)
        self.assertEqual(n.title, "platformio build output ~/old-robot/.pio")
        self.assertIn("60 days ago", n.detail)
        self.assertEqual(n.steps, [["rm", "-rf", self.p("old-robot/.pio")]])

    def test_build_dirs_are_recognised_by_their_tool(self):
        mkfile(self.p("rusty/Cargo.toml"), 10)
        mkfile(self.p("rusty/target/debug/app"), 4096)
        mkfile(self.p("cmaky/build/CMakeCache.txt"), 4096)
        mkfile(self.p("art/build/final.png"), 4096)          # a folder called build, made by a human
        for d in ("rusty/target", "cmaky/build", "art/build"):
            age(self.p(d), 45)
        builds = []
        reflect.walk_home(self.home, builds=builds)
        self.assertEqual(sorted(builds), [self.p("cmaky/build"), self.p("rusty/target")])
        with mock.patch.object(reflect, "MIN_BUILD", 1):
            titles = [n.title for n in reflect._build_notes(self.home, builds)]
        self.assertEqual(titles, ["build output ~/cmaky/build", "build output ~/rusty/target"])

    def test_vscode_extension_leftovers(self):
        ext = self.p(".vscode/extensions")
        for name in ("ms-vscode.cpptools-1.36.0-linux-x64", "ms-vscode.cpptools-1.19.9-linux-x64",
                     "formulahendry.code-runner-0.12.2"):
            mkfile(os.path.join(ext, name, "package.json"), 4096)
        with open(os.path.join(ext, "extensions.json"), "w") as f:
            json.dump([{"relativeLocation": "ms-vscode.cpptools-1.36.0-linux-x64"},
                       {"relativeLocation": "formulahendry.code-runner-0.12.2"}], f)
        with mock.patch.object(reflect, "MIN_OLD", 1), mock.patch.object(reflect, "_running", return_value=True):
            [n] = reflect._vscode_ext_notes(self.home)
        self.assertEqual(n.title, "old VS Code extension folders (1)")
        self.assertEqual(n.steps, [["rm", "-rf", os.path.join(ext, "ms-vscode.cpptools-1.19.9-linux-x64")]])
        self.assertEqual(n.blocked, "VS Code is running: close it first")

    def test_old_versions_keep_the_current_one(self):
        vers = self.p(".local/share/claude/versions")
        for v in ("2.1.144", "2.1.175"):
            mkfile(os.path.join(vers, v), 4096)
        os.makedirs(self.p(".local/bin"))
        os.symlink(os.path.join(vers, "2.1.175"), self.p(".local/bin/claude"))
        with mock.patch.object(reflect, "MIN_OLD", 1):
            [n] = reflect._old_version_notes(self.home)
        self.assertEqual(n.steps, [["rm", "-rf", os.path.join(vers, "2.1.144")]])
        self.assertIn("(2.1.175) stays", n.detail)

    def test_no_current_version_means_nothing_is_old(self):
        mkfile(self.p(".local/share/claude/versions/2.1.144"), 4096)
        with mock.patch.object(reflect, "MIN_OLD", 1):
            self.assertEqual(reflect._old_version_notes(self.home), [])

    def test_idle_android_emulators(self):
        avd = self.p(".android/avd")
        for name, days in (("Pixel_4", 200), ("Pixel_9", 3)):
            mkfile(os.path.join(avd, f"{name}.avd", "userdata.img"), 4096)
            mkfile(os.path.join(avd, f"{name}.ini"), 10)
            age(os.path.join(avd, f"{name}.avd"), days)
        with mock.patch.object(reflect, "MIN_AVD", 1):
            [n] = reflect._avd_notes(self.home)
        self.assertEqual(n.title, "android emulator Pixel_4")
        self.assertEqual(n.steps, [["rm", "-rf", os.path.join(avd, "Pixel_4.avd"), os.path.join(avd, "Pixel_4.ini")]])

    def test_platformio_cache(self):
        mkfile(self.p(".platformio/.cache/downloads/x"), 4096)
        with mock.patch.object(reflect, "MIN_CACHE", 1):
            [n] = reflect._pio_cache_notes(self.home)
        self.assertEqual(n.steps, [["pio", "system", "prune", "-f"]])

    def test_a_venv_without_a_lock_is_written_down_first(self):
        venv = self.p("proj/.venv")
        mkfile(os.path.join(venv, "pyvenv.cfg"), 10)
        with mock.patch.object(reflect, "MIN_ENV", 1):
            [n] = reflect._env_notes(self.home, [venv], [])
        save, rm = n.steps
        self.assertEqual(save.to, self.p("proj/requirements-lock.txt"))
        self.assertEqual(save.mode, 0o644)
        self.assertEqual(rm, ["rm", "-rf", venv])


class WhyNotTest(Home):
    def note(self, **kw):
        return Note("x", "x", 1, "", **kw)

    def test_reasons(self):
        with mock.patch.object(common, "user_home", return_value=self.home), \
             mock.patch.object(reflect, "user_home", return_value=self.home), \
             mock.patch.object(common, "is_root", return_value=False), mock.patch.object(common, "DEMO", False):
            self.assertEqual(reflect.why_not(self.note(steps=[["rm", "-rf", self.p("a")]])), "")
            self.assertIn("close it", reflect.why_not(self.note(steps=[["true"]], blocked="Brave is running: close it")))
            self.assertIn("sudo", reflect.why_not(self.note(steps=[["apt-get", "purge", "x"]], root=True)))
            self.assertIn("nothing to run", reflect.why_not(self.note()))
            for outside in ("/etc", self.home, self.home + "/", "relative/path"):
                self.assertIn("refused", reflect.why_not(self.note(steps=[["rm", "-rf", outside]])), outside)

    def test_under_sudo_your_notes_run_as_you(self):
        me = pwd.getpwuid(os.getuid())
        fake = pwd.struct_passwd((me.pw_name, "x", 1234, 1234, "", self.home, "/bin/sh"))
        mine = self.note(steps=[common.Saved(["pip", "freeze"], to=self.p("r.txt"), mode=0o644),
                                ["rm", "-rf", self.p("a")]])
        with mock.patch.object(common, "is_root", return_value=True), mock.patch.object(common, "DEMO", False), \
             mock.patch.dict(os.environ, {"SUDO_USER": "deniz"}), mock.patch.object(common, "log"), \
             mock.patch.object(common.pwd, "getpwnam", return_value=fake), \
             mock.patch.object(common.subprocess, "run", return_value=mock.Mock(returncode=0)) as run, \
             redirect_stdout(io.StringIO()):
            self.assertEqual(reflect.why_not(mine), "")
            self.assertTrue(reflect.execute(mine))
            for call in run.call_args_list:
                self.assertEqual((call.kwargs["user"], call.kwargs["group"]), (1234, 1234))
                self.assertEqual(call.kwargs["env"]["HOME"], self.home)
                self.assertNotIn("SUDO_USER", call.kwargs["env"])
            self.assertFalse(os.path.exists(self.p("r.txt")))      # not opened by root
            run.reset_mock()
            self.assertTrue(reflect.execute(self.note(steps=[["apt-get", "purge", "x"]], root=True)))
            run.assert_called_once_with(["apt-get", "purge", "x"])

    def test_saved_output_as_user(self):
        out = self.p("my file.txt")
        with mock.patch.object(common, "_as_user", return_value={}), mock.patch.object(common, "log"), \
             redirect_stdout(io.StringIO()):
            self.assertTrue(common.execute([common.Saved(["echo", "a b"], to=out, mode=0o644)],
                                           user=pwd.getpwuid(os.getuid())))
        with open(out) as f:
            self.assertEqual(f.read(), "a b\n")
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o644)

    def test_hint_carries_sudo_for_root_steps(self):
        steps = [["tail", "-n", "20", "/var/log/x"], ["truncate", "-s", "0", "/var/log/x"]]
        with mock.patch.object(common, "is_root", return_value=False):
            self.assertEqual(self.note(steps=steps, root=True).hint,
                             "sudo tail -n 20 /var/log/x && sudo truncate -s 0 /var/log/x")
        with mock.patch.object(common, "is_root", return_value=True):     # already root: no sudo to type
            self.assertEqual(self.note(steps=steps, root=True).hint, "tail -n 20 /var/log/x && truncate -s 0 /var/log/x")


class ApplyTest(Home):
    def notes(self):
        return [Note("download", "download a.iso", 5 * M, "", steps=[["rm", self.p("a.iso")]]),
                Note("app-cache", "Brave cache", 3 * M, "", steps=[["rm", "-rf", self.p(".cache/b")]],
                     blocked="Brave is running: close it first"),
                Note("trash", "trash", M, "", steps=[["gio", "trash", "--empty"]])]

    def run_reflect(self, *args, answers=(), results=(True, True, True)):
        out = io.StringIO()
        with mock.patch.object(reflect, "notes", self.notes), \
             mock.patch.object(reflect, "user_home", return_value=self.home), \
             mock.patch.object(common, "is_root", return_value=False), mock.patch.object(common, "log"), \
             mock.patch.object(status, "filesystems", return_value=[{"avail": 0}]), \
             mock.patch.object(cli, "ask", side_effect=list(answers)), \
             mock.patch.object(common, "execute", side_effect=list(results)) as ex, redirect_stdout(out):
            rc = cli.main(["--lang", "en", "reflect", *args])
        return rc, ex, out.getvalue()

    def test_list_is_numbered_and_nothing_runs(self):
        rc, ex, out = self.run_reflect()
        self.assertEqual(rc, 0)
        ex.assert_not_called()
        self.assertIn("[1]", out)
        self.assertIn("reflect --apply", out)

    def test_picked_by_number_each_asked(self):
        rc, ex, out = self.run_reflect("--apply", "3", "1", "2", answers=["y", "n"])
        self.assertEqual(rc, 0)
        ex.assert_called_once_with([["gio", "trash", "--empty"]])     # 3 yes, 1 no, 2 blocked
        self.assertIn("✓ [3] trash: done", out)
        self.assertIn("[2] Brave cache: not now. Brave is running", out)

    def test_no_numbers_asks_which(self):
        rc, ex, out = self.run_reflect("--apply", answers=["1", "y"])
        self.assertEqual(rc, 0)
        ex.assert_called_once_with([["rm", self.p("a.iso")]])

    def test_bad_number_and_a_failure(self):
        self.assertEqual(self.run_reflect("--apply", "9")[0], 2)
        rc, _ex, out = self.run_reflect("--apply", "1", answers=["y"], results=[False])
        self.assertEqual(rc, 1)
        self.assertIn("✖ [1] download a.iso: didn't finish", out)


class DemoTest(unittest.TestCase):
    def test_demo_apply_runs_nothing(self):
        r = run_cli("--demo", "reflect", "--apply", "1", stdin="y\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nothing was actually run", r.stdout)
        self.assertIn("on the fake patient", r.stdout)

    def test_json_has_steps(self):
        data = json.loads(run_cli("--demo", "reflect", "--json").stdout)
        self.assertTrue(all("steps" in n and "root" in n and "blocked" in n for n in data))


class SavedModeTest(unittest.TestCase):
    def test_requirements_file_is_readable(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "req.txt")
            with mock.patch.object(common, "log"), redirect_stdout(io.StringIO()):
                self.assertTrue(common.execute([common.Saved(["echo", "x"], to=out, mode=0o644)]))
            self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o644)


if __name__ == "__main__":
    unittest.main()
