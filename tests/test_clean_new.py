"""The targets added after the first release: snap-unused, flatpak-unused, orphan-headers, dev-caches."""
import os
import tempfile
import unittest
from unittest import mock

from partition_therapist import clean, i18n
from tests.helpers import cp

SNAP_LIST = """Name               Version  Rev   Tracking  Publisher  Notes
core20             1        1     latest    canonical  base
core22             1        1     latest    canonical  base
core24             1        1     latest    canonical  base
gnome-3-38-2004    1        1     latest    canonical  -
gnome-46-2404      1        1     latest    canonical  -
gtk-common-themes  1        1     latest    canonical  -
snap-store         1        1     latest    canonical  -
lonely-tool        1        1     latest    someone    -
"""
CONNECTIONS = """Interface               Plug                      Slot                            Notes
content[gnome-46-2404]  snap-store:gnome-46-2404  gnome-46-2404:gnome-46-2404     -
content[gtk-3-themes]   snap-store:gtk-3-themes   gtk-common-themes:gtk-3-themes  -
content[gnome-3-38]     snap-store:gnome-3-38     -                               -
"""
YAML = {
    "core20": "name: core20\ntype: base\n",
    "core22": "name: core22\ntype: base\n",
    "core24": "name: core24\ntype: base\n",
    "gnome-3-38-2004": "name: gnome-3-38-2004\nbase: core20\nslots:\n  gnome-3-38:\n    interface: content\n",
    "gnome-46-2404": "name: gnome-46-2404\nbase: core24\n",
    "gtk-common-themes": "name: gtk-common-themes\nbase: bare\n",
    "snap-store": "name: snap-store\nbase: core24\napps:\n  snap-store:\n    command: x\n",
    # has apps but nothing connects to it: an app, never a candidate
    "lonely-tool": "name: lonely-tool\nbase: core22\napps:\n  lonely:\n    command: y\n",
}


class SnapUnusedTest(unittest.TestCase):
    def test_only_unplugged_providers_and_their_orphaned_bases(self):
        with tempfile.TemporaryDirectory() as root:
            for name, text in YAML.items():
                os.makedirs(f"{root}/{name}/current/meta")
                with open(f"{root}/{name}/current/meta/snap.yaml", "w") as f:
                    f.write(text)

            def fake(argv, timeout=60, input=None):
                return cp(SNAP_LIST if argv[1] == "list" else CONNECTIONS)
            with mock.patch.object(clean, "SNAP_ROOT", root), mock.patch.object(clean, "run", side_effect=fake):
                providers, bases = clean.unused_snaps()
        self.assertEqual(providers, ["gnome-3-38-2004"])      # its only plug is disconnected
        self.assertEqual(bases, ["core20"])                     # core22 still carries lonely-tool


FLATPAK_DRY = """

        ID                                              Branch    Op
 1.     org.freedesktop.Platform.GL.nvidia-595-99-02    1.4       r
 2. [-] org.freedesktop.Platform                        23.08     r

Proceed with these changes to the system installation? [Y/n]: n
"""
FLATPAK_LIST = ("org.freedesktop.Platform.GL.nvidia-595-99-02\t1.4\t821.7 MB\n"
                "org.freedesktop.Platform\t23.08\t500.0 MB\n"
                "org.freedesktop.Platform\t24.08\t700.0 MB\n")


class FlatpakUnusedTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_parses_the_answer_we_said_no_to(self):
        calls = []

        def fake(argv, timeout=60, input=None):
            calls.append((argv, input))
            return cp(FLATPAK_DRY if "uninstall" in argv else FLATPAK_LIST)
        with mock.patch.object(clean, "have", return_value=True), mock.patch.object(clean, "run", side_effect=fake):
            t = clean._flatpak_unused()
        self.assertEqual(calls[0][1], "n\n")  # the dry run must answer no
        self.assertEqual(t.size, int(821.7 * 1024**2) + 500 * 1024**2)
        self.assertEqual(t.note, "2 runtimes")
        self.assertIn("--noninteractive", t.steps[0])

    def test_nothing_unused(self):
        with mock.patch.object(clean, "have", return_value=True), \
             mock.patch.object(clean, "run", return_value=cp("Nothing unused to uninstall\n")):
            t = clean._flatpak_unused()
        self.assertEqual((t.size, t.steps), (0, []))


DPKG = """linux-image-6.8.0-149-generic\tinstall ok installed\t15000
linux-image-6.8.0-138-generic\tinstall ok installed\t15000
linux-headers-6.8.0-149-generic\tinstall ok installed\t28000
linux-headers-6.8.0-138-generic\tinstall ok installed\t28000
linux-headers-6.8.0-134-generic\tinstall ok installed\t28745
linux-hwe-6.8-headers-6.8.0-134\tinstall ok installed\t84559
linux-headers-6.8.0-120-generic\tdeinstall ok config-files\t
linux-headers-generic-hwe-22.04\tinstall ok installed\t24
linux-headers-3.0\tunknown ok not-installed\t
"""


class OrphanHeadersTest(unittest.TestCase):
    def test_headers_without_their_kernel(self):
        with mock.patch.object(clean, "run", return_value=cp(DPKG)):
            pkgs, size = clean.orphan_headers(running="6.8.0-149-generic")
        self.assertEqual(pkgs, ["linux-headers-6.8.0-134-generic", "linux-hwe-6.8-headers-6.8.0-134"])
        self.assertEqual(size, (28745 + 84559) * 1024)

    def test_running_kernel_headers_are_kept_even_without_an_image_package(self):
        with mock.patch.object(clean, "run", return_value=cp(DPKG)):
            pkgs, _ = clean.orphan_headers(running="6.8.0-134-generic")
        self.assertEqual(pkgs, [])


class DevCachesTest(unittest.TestCase):
    def test_only_existing_nonempty_caches_with_absolute_paths(self):
        i18n.set_lang("en")
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(f"{home}/.cache/pip/http")
            with open(f"{home}/.cache/pip/http/blob", "wb") as f:
                f.write(os.urandom(2 * 1024 * 1024))
            os.makedirs(f"{home}/.cache/uv")  # empty: not a target
            with mock.patch.object(clean, "user_home", return_value=home):
                t = clean._dev_caches()
        self.assertFalse(t.needs_root)
        self.assertEqual(t.steps, [["rm", "-rf", "--one-file-system", f"{home}/.cache/pip"]])
        self.assertEqual(t.note, ".cache/pip")


if __name__ == "__main__":
    unittest.main()
