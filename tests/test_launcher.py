import os
import shutil
import subprocess
import tempfile
import unittest

from partition_therapist import __version__, notify
from tests.helpers import ROOT

PLANTS = ("json.py", "argparse.py", "shlex.py", "partition_therapist/__init__.py", "partition_therapist/cli.py")


class LauncherTest(unittest.TestCase):
    """It runs under sudo: nothing in the current directory, or in PYTHONPATH, may be imported."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.here = os.path.join(tmp.name, "here")
        for p in PLANTS:
            path = os.path.join(self.here, p)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("raise SystemExit('PLANTED')\n")
        self.root = os.path.join(tmp.name, "root")

    def check(self, argv):
        for env in ({}, {"PYTHONPATH": self.here}, {"PYTHONPATH": ""}):
            p = subprocess.run(argv, cwd=self.here, env=dict(os.environ, **env), capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout.strip()), (0, f"partition-therapist {__version__}"), p.stderr)

    @unittest.skipUnless(shutil.which("dpkg-deb"), "dpkg-deb is not here")
    def test_template_and_deb(self):
        launcher = os.path.join(self.root, "launcher")
        os.makedirs(self.root)
        with open(os.path.join(ROOT, "packaging/launcher")) as f:
            text = f.read()
        with open(launcher, "w") as f:
            f.write(text.replace("@LIB@", ROOT))
        self.check(["sh", launcher, "--version"])
        with open(os.path.join(ROOT, "packaging/build_deb.py")) as f:
            self.assertIn('"packaging", "launcher"', f.read())

    @unittest.skipUnless(shutil.which("make"), "make is not here")
    def test_make_install(self):
        prefix = os.path.join(self.root, "usr")
        # DESTDIR keeps systemd out of it; the launcher points at PREFIX, so give it one that exists
        subprocess.run(["make", "install", f"DESTDIR={self.root}/", f"PREFIX={prefix}"], cwd=ROOT, check=True,
                       capture_output=True)
        os.rename(f"{self.root}/{prefix}", prefix)
        self.check([f"{prefix}/bin/therapist", "--version"])

    def test_the_notification_service_too(self):
        self.assertIn(f'-I -B -c "{notify.RUN}" ', notify.units()[0])
        self.check(["/usr/bin/python3", "-I", "-B", "-c", notify.RUN, ROOT, "--version"])


if __name__ == "__main__":
    unittest.main()
