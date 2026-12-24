import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from partition_therapist import __version__
from tests.helpers import ROOT


@unittest.skipUnless(shutil.which("dpkg-deb"), "dpkg-deb is not here")
class DebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, "packaging/build_deb.py", __version__], cwd=ROOT, check=True,
                       capture_output=True)
        cls.deb = os.path.join(ROOT, "dist", f"partition-therapist_{__version__}_all.deb")

    def field(self, name):
        return subprocess.run(["dpkg-deb", "-f", self.deb, name], capture_output=True, text=True).stdout.strip()

    def test_control(self):
        self.assertEqual(self.field("Package"), "partition-therapist")
        self.assertEqual(self.field("Version"), __version__)
        self.assertEqual(self.field("Architecture"), "all")
        self.assertIn("python3 (>= 3.10)", self.field("Depends"))
        self.assertGreater(int(self.field("Installed-Size")), 50)

    def test_contents_and_modes(self):
        listing = subprocess.run(["dpkg-deb", "-c", self.deb], capture_output=True, text=True).stdout
        rows = {ln.split()[5].lstrip("."): (ln.split()[0], ln.split()[1]) for ln in listing.splitlines()}
        modules = {f for f in os.listdir(os.path.join(ROOT, "partition_therapist")) if f.endswith(".py")}
        for m in modules:
            self.assertEqual(rows[f"/usr/lib/partition-therapist/partition_therapist/{m}"], ("-rw-r--r--", "root/root"))
        self.assertEqual(rows["/usr/bin/partition-therapist"][0], "-rwxr-xr-x")
        self.assertTrue(rows["/usr/bin/therapist"][0].startswith("l"))
        self.assertIn("/usr/share/doc/partition-therapist/copyright", rows)
        dirs = [mode for mode, _o in rows.values() if mode.startswith("d")]
        self.assertTrue(dirs and all(d == "drwxr-xr-x" for d in dirs), dirs)
        self.assertFalse([p for p in rows if "__pycache__" in p or p.endswith(".pyc")])

    def test_man_pages_and_completion(self):
        listing = subprocess.run(["dpkg-deb", "-c", self.deb], capture_output=True, text=True).stdout
        rows = {ln.split()[5].lstrip("."): ln.split()[0] for ln in listing.splitlines()}
        for where in ("/usr/share/man/man8", "/usr/share/man/tr/man8"):
            self.assertEqual(rows[f"{where}/partition-therapist.8.gz"], "-rw-r--r--")
            self.assertTrue(rows[f"{where}/therapist.8.gz"].startswith("l"))
        comp = "/usr/share/bash-completion/completions"
        self.assertEqual(rows[f"{comp}/partition-therapist"], "-rw-r--r--")
        self.assertTrue(rows[f"{comp}/therapist"].startswith("l"))
        self.assertEqual(rows["/usr/share/zsh/vendor-completions/_partition-therapist"], "-rw-r--r--")
        fish = "/usr/share/fish/vendor_completions.d"
        self.assertEqual(rows[f"{fish}/partition-therapist.fish"], "-rw-r--r--")
        self.assertTrue(rows[f"{fish}/therapist.fish"].startswith("l"))

    def test_the_desktop_file_opens_the_tui(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["dpkg-deb", "-x", self.deb, d], check=True)
            path = os.path.join(d, "usr/share/applications/partition-therapist.desktop")
            with open(path) as f:
                text = f.read()
            self.assertIn("Exec=/usr/bin/partition-therapist tui\n", text)
            self.assertIn("Terminal=true\n", text)
            if shutil.which("desktop-file-validate"):
                p = subprocess.run(["desktop-file-validate", path], capture_output=True, text=True)
                self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_timer_ships_disabled_and_points_at_usr_bin(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["dpkg-deb", "-R", self.deb, d], check=True)
            unit = os.path.join(d, "usr/lib/systemd/system/partition-therapist-watch.service")
            with open(unit) as f:
                self.assertIn("ExecStart=/usr/bin/partition-therapist --lang en watch --record", f.read())
            self.assertTrue(os.path.exists(os.path.join(d, "usr/lib/systemd/system/partition-therapist-watch.timer")))
            for script in ("postinst", "prerm", "postrm"):
                path = os.path.join(d, "DEBIAN", script)
                self.assertTrue(os.access(path, os.X_OK), script)
            with open(os.path.join(d, "DEBIAN/postinst")) as f:
                self.assertNotIn("enable", f.read().split("set -e", 1)[1])   # only a comment may say enable


if __name__ == "__main__":
    unittest.main()
