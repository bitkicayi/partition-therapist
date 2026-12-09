import os
import tempfile
import unittest
from unittest import mock

from partition_therapist import i18n, reflect
from tests.helpers import cp


def mkfile(path, size=10):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(os.urandom(size))


class WalkTest(unittest.TestCase):
    def test_finds_venvs_node_modules_and_platformio_but_not_inside_hidden_dirs(self):
        with tempfile.TemporaryDirectory() as home:
            mkfile(f"{home}/robot/.venv/pyvenv.cfg")
            mkfile(f"{home}/web/node_modules/left-pad/index.js")
            mkfile(f"{home}/web/node_modules/inner/node_modules/x.js")   # not walked into
            mkfile(f"{home}/fw/platformio.ini")
            mkfile(f"{home}/.cache/something/pyvenv.cfg")                 # hidden: ignored
            venvs, nodes, pios = reflect.walk_home(home)
        self.assertEqual([os.path.relpath(v, home) for v in venvs], ["robot/.venv"])
        self.assertEqual([os.path.relpath(n, home) for n in nodes], ["web/node_modules"])
        self.assertEqual([os.path.relpath(p, home) for p in pios], ["fw/platformio.ini"])


class EnvNotesTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_lock_file_decides_the_hint(self):
        with tempfile.TemporaryDirectory() as home:
            mkfile(f"{home}/a/.venv/pyvenv.cfg", 2048)
            mkfile(f"{home}/b/.venv/pyvenv.cfg", 2048)
            mkfile(f"{home}/b/uv.lock")
            with mock.patch.object(reflect, "MIN_ENV", 1):
                ns = reflect._env_notes(home, [f"{home}/a/.venv", f"{home}/b/.venv"], [])
        a, b = ns
        self.assertIn("no lock file", a.detail)
        self.assertTrue(a.hint.startswith("uv pip freeze"))
        self.assertIn("uv.lock", b.detail)
        self.assertEqual(b.hint, f"rm -rf {home}/b/.venv")

    def test_small_environments_are_not_mentioned(self):
        with tempfile.TemporaryDirectory() as home:
            mkfile(f"{home}/a/.venv/pyvenv.cfg")
            self.assertEqual(reflect._env_notes(home, [f"{home}/a/.venv"], []), [])


class OtherNotesTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_downloads_dir_follows_xdg(self):
        with tempfile.TemporaryDirectory() as home:
            mkfile(f"{home}/.config/user-dirs.dirs")
            with open(f"{home}/.config/user-dirs.dirs", "w") as f:
                f.write('XDG_DOWNLOAD_DIR="$HOME/İndirilenler"\n')
            self.assertEqual(reflect.downloads_dir(home), f"{home}/İndirilenler")
        self.assertEqual(reflect.downloads_dir("/nonexistent"), "/nonexistent/Downloads")

    def test_platformio_platform_no_project_uses(self):
        with tempfile.TemporaryDirectory() as home:
            for p in ("espressif32", "espressif32@6.10.0", "espressif8266", "ststm32"):
                os.makedirs(f"{home}/.platformio/platforms/{p}")
            mkfile(f"{home}/a/platformio.ini")
            with open(f"{home}/a/platformio.ini", "w") as f:
                f.write("[env:x]\nplatform = espressif32@6.10.0\n")
            mkfile(f"{home}/b/platformio.ini")
            with open(f"{home}/b/platformio.ini", "w") as f:
                f.write("[env:y]\nplatform      = ststm32\n")
            ns = reflect._platformio_notes(home, [f"{home}/a/platformio.ini", f"{home}/b/platformio.ini"])
        self.assertEqual([n.title for n in ns], ["platformio platform espressif8266"])

    def test_flatpak_without_matching_nvidia_extension(self):
        with tempfile.TemporaryDirectory() as d:
            mkfile(f"{d}/v")
            with open(f"{d}/v", "w") as f:
                f.write("NVRM version: NVIDIA UNIX Open Kernel Module for x86_64  595.112.07  Release Build\n")

            def fake(argv, timeout=60, input=None):
                if "--app" in argv:
                    return cp("com.spotify.Client\n")
                return cp("com.spotify.Client\norg.freedesktop.Platform.GL.nvidia-595-99-02\n")
            with mock.patch.object(reflect, "NVIDIA_VERSION", f"{d}/v"), \
                 mock.patch.object(reflect, "have", return_value=True), \
                 mock.patch.object(reflect, "run", side_effect=fake):
                ns = reflect._flatpak_gl_notes()
                self.assertEqual(ns[0].hint, "flatpak update")
                self.assertIn("595.112.07", ns[0].title)

                def matching(argv, timeout=60, input=None):
                    return cp("com.spotify.Client\norg.freedesktop.Platform.GL.nvidia-595-112-07\n")
                with mock.patch.object(reflect, "run", side_effect=matching):
                    self.assertEqual(reflect._flatpak_gl_notes(), [])

    def test_one_spare_kernel_is_fine_two_is_a_note(self):
        running = os.uname().release
        one = f"linux-image-{running}\tinstall ok installed\t15000\nlinux-image-6.8.0-1-generic\tinstall ok installed\t15000\n"
        with mock.patch.object(reflect, "run", return_value=cp(one)):
            self.assertEqual(reflect._kernel_notes(), [])
        two = one + "linux-image-6.8.0-2-generic\tinstall ok installed\t15000\n"
        named = ("linux-image-6.8.0-1-generic\tinstall ok installed\n"
                 "linux-modules-6.8.0-1-generic\tinstall ok installed\n"
                 "linux-headers-6.8.0-1-generic\tdeinstall ok config-files\n")   # already gone: not purged again
        with mock.patch.object(reflect, "run", side_effect=[cp(two), cp(named)]), \
             mock.patch.object(reflect.common, "is_root", return_value=False):
            ns = reflect._kernel_notes()
        self.assertEqual(ns[0].title, "2 spare kernels")
        self.assertTrue(ns[0].root)
        self.assertEqual(ns[0].steps, [["apt-get", "purge", "linux-image-6.8.0-1-generic", "linux-modules-6.8.0-1-generic"]])
        self.assertEqual(ns[0].hint, "sudo apt-get purge linux-image-6.8.0-1-generic linux-modules-6.8.0-1-generic")


if __name__ == "__main__":
    unittest.main()
