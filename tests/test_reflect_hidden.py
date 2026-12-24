import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from partition_therapist import common, i18n, reflect, status, watch

from .helpers import cp

G = 1024**3


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def notes(self, tools=None, root=True, fss=(), timeshift=()):
        """tools: {command: stdout}"""
        tools = tools or {}
        with mock.patch.object(reflect, "have", lambda c: c in tools), \
                mock.patch.object(reflect, "run", lambda argv, timeout=60: cp(tools[argv[0]])), \
                mock.patch.object(common, "run", lambda argv, timeout=60, input=None: cp(tools[argv[0]])), \
                mock.patch.object(common, "is_root", return_value=root), \
                mock.patch.object(reflect, "TIMESHIFT_DIRS", list(timeshift)), \
                mock.patch.object(status, "filesystems", return_value=list(fss)):
            return reflect._snapshot_notes() + reflect._reserve_notes()


class Snapshots(Base):
    def test_lvm_classic_counts_whole_and_thin_counts_what_it_filled(self):
        def lv(name, attr, origin, size, pct):
            return {"lv_name": name, "vg_name": "vg", "origin": origin, "lv_attr": attr, "lv_size": str(size),
                    "data_percent": pct, "lv_time": "2026-03-04 10:00:00 +0300"}
        out = json.dumps({"report": [{"lv": [
            lv("root", "owi-aos---", "", 50 * G, ""), lv("before-upgrade", "swi-a-s---", "root", 5 * G, "12.00"),
            lv("thin", "Vwi---tz-k", "data", 10 * G, "50.00")]}]})
        n, = self.notes({"lvs": out})
        self.assertEqual((n.title, n.size), ("2 lvm snapshots (vg/before-upgrade, vg/thin)", 10 * G))
        self.assertIn("oldest: 2026-03-04", n.detail)
        self.assertEqual((n.steps, n.key), ([], "snapshots:lvm"))     # it never offers to delete one
        self.assertEqual(self.notes({"lvs": out}, root=False), [])

    def test_btrfs_and_zfs(self):
        btrfs = ("ID 260 gen 40 cgen 38 top level 5 otime 2026-05-01 09:00:00 path .snapshots/1/snapshot\n"
                 "ID 261 gen 41 cgen 39 top level 5 otime 2026-04-01 09:00:00 path .snapshots/2/snapshot\n")
        fs = {"target": "/data", "fstype": "btrfs", "reserved": 0, "size": G, "readonly": False, "source": "/dev/x"}
        n, = self.notes({"btrfs": btrfs}, fss=[fs])
        self.assertEqual((n.title, n.size), ("2 btrfs snapshots on /data", None))
        self.assertIn("2026-04-01", n.detail)
        n, = self.notes({"zfs": f"tank@a\t{G}\t1770000000\ntank@b\t{G}\t1780000000\n"}, root=False)
        self.assertEqual((n.size, n.hint[:4]), (2 * G, "zfs "))
        self.assertEqual(self.notes({"zfs": "no datasets available\n", "btrfs": "", "lvs": ""}, fss=[fs]), [])

    def test_timeshift_counts_shared_files_once(self):
        with tempfile.TemporaryDirectory() as d:
            base = f"{d}/timeshift/snapshots"
            for name in ("2026-02-01_10-00-00", "2026-01-01_10-00-00"):
                os.makedirs(f"{base}/{name}")
            with open(f"{base}/2026-01-01_10-00-00/f", "wb") as f:
                f.write(os.urandom(400_000))
            os.link(f"{base}/2026-01-01_10-00-00/f", f"{base}/2026-02-01_10-00-00/f")
            with mock.patch.object(watch, "MIN_DIR", 1000):
                n, = self.notes(timeshift=["/nope", base])
                user, = self.notes(timeshift=[base], root=False)
        self.assertEqual(n.title, "2 timeshift snapshots")
        self.assertTrue(400_000 <= n.size < 600_000, n.size)
        self.assertIn("oldest: 2026-01-01", n.detail)
        self.assertIsNone(user.size)
        self.assertIn("with sudo", user.detail)


class Reserve(Base):
    def fs(self, target, reserved, **kw):
        return dict({"target": target, "fstype": "ext4", "reserved": reserved, "size": 100 * G, "readonly": False,
                     "source": "/dev/sdb1"}, **kw)

    def test_only_on_data_disks_where_it_pays(self):
        n, = self.notes(fss=[self.fs("/", 5 * G), self.fs("/srv", 5 * G), self.fs("/small", G),
                             self.fs("/ro", 5 * G, readonly=True)])
        self.assertEqual((n.key, n.size, n.root), ("reserve:/srv", 4 * G, True))
        self.assertEqual(n.steps, [["tune2fs", "-m", "1", "/dev/sdb1"]])

    @unittest.skipUnless(shutil.which("mkfs.ext4") and shutil.which("tune2fs"), "no e2fsprogs")
    def test_tune2fs_really_takes_that_command(self):
        with tempfile.TemporaryDirectory() as d:
            img = f"{d}/disk"
            with open(img, "wb") as f:
                f.truncate(64 * 1024**2)
            subprocess.run(["mkfs.ext4", "-q", "-F", img], check=True, capture_output=True)
            subprocess.run(["tune2fs", "-m", "1", img], check=True, capture_output=True)
            out = subprocess.run(["tune2fs", "-l", img], capture_output=True, text=True).stdout
        f = dict(ln.split(":", 1) for ln in out.splitlines() if ":" in ln)
        self.assertAlmostEqual(int(f["Reserved block count"]) / int(f["Block count"]), 0.01, places=3)
