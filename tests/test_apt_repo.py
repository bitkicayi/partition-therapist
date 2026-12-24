import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from partition_therapist import __version__

from .helpers import ROOT

NEEDS = ("gpg", "gpgv", "apt-ftparchive", "apt-get", "dpkg-deb")


@unittest.skipUnless(all(map(shutil.which, NEEDS)), "needs " + ", ".join(NEEDS))
class AptRepo(unittest.TestCase):
    """A throwaway key, a repository in a temporary folder, and the real apt reading it. No root."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="pt-apt-")
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        self.env = dict(os.environ, GNUPGHOME=f"{self.d}/gpg", LC_ALL="C")
        os.mkdir(f"{self.d}/gpg", 0o700)
        self.addCleanup(subprocess.run, ["gpgconf", "--kill", "all"], env=self.env, capture_output=True)

    def run_ok(self, *argv):
        p = subprocess.run(argv, env=self.env, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        return p.stdout

    def test_apt_trusts_it_and_notices_tampering(self):
        d = self.d
        self.run_ok("gpg", "--batch", "--passphrase", "", "--quick-gen-key", "test only", "ed25519", "sign", "1d")
        key = next(ln.split(":")[9] for ln in self.run_ok("gpg", "--list-keys", "--with-colons").splitlines()
                   if ln.startswith("fpr"))
        self.run_ok(sys.executable, "packaging/build_deb.py", __version__, f"{d}/debs")
        self.run_ok(sys.executable, "packaging/apt_repo.py", key, f"file:{d}/site", f"{d}/debs", f"{d}/site")
        with open(f"{d}/site/partition-therapist.sources") as f:
            src = f.read().replace("/usr/share/keyrings/", f"{d}/site/")
        os.makedirs(f"{d}/etc/parts")
        with open(f"{d}/etc/parts/t.sources", "w") as f:
            f.write(src)
        open(f"{d}/status", "w").close()
        opts = [x for o in (f"Dir::Etc::sourcelist={d}/none", f"Dir::Etc::sourceparts={d}/etc/parts",
                            f"Dir::State={d}/state", f"Dir::Cache={d}/cache", f"Dir::State::status={d}/status",
                            "APT::Sandbox::User=") for x in ("-o", o)]
        for sub in ("state/lists/partial", "cache/archives/partial"):
            os.makedirs(f"{d}/{sub}")
        update = ["apt-get", *opts, "-o", "APT::Update::Error-Mode=any", "update"]
        self.run_ok(*update)
        self.assertIn(__version__, self.run_ok("apt-cache", *opts, "policy", "partition-therapist"))
        os.mkdir(f"{d}/got")
        p = subprocess.run(["apt-get", *opts, "download", "partition-therapist"], env=self.env, cwd=f"{d}/got",
                           capture_output=True, text=True)
        self.assertEqual((p.returncode, len(os.listdir(f"{d}/got"))), (0, 1), p.stderr)

        with open(f"{d}/site/InRelease") as f:
            text = f.read()
        with open(f"{d}/site/InRelease", "w") as f:
            f.write(text.replace("Suite: stable", "Suite: stolen"))
        shutil.rmtree(f"{d}/state/lists")
        os.makedirs(f"{d}/state/lists/partial")
        p = subprocess.run(update, env=self.env, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn("BADSIG", p.stdout + p.stderr)

    def test_a_broken_package_stops_everything(self):
        os.mkdir(f"{self.d}/debs")
        with open(f"{self.d}/debs/broken.deb", "w") as f:
            f.write("half a download")
        p = subprocess.run([sys.executable, "packaging/apt_repo.py", "KEY", "https://x", f"{self.d}/debs",
                            f"{self.d}/site"], env=self.env, cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("could be read", p.stderr)
        self.assertFalse(os.path.exists(f"{self.d}/site/InRelease"))
