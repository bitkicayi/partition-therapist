import os
import re
import stat
import tempfile
import unittest
from unittest import mock

from partition_therapist import prom
from tests.helpers import run_cli

G = 1024**3
SAMPLE = re.compile(r'^partition_therapist_[a-z_]+(\{([a-z]+="([^"\\]|\\.)*",?)*\})? -?[0-9.e+]+$')


def fs(target, used, size, inode_pct=10.0, fstype="ext4"):
    return {"target": target, "fstype": fstype, "size": size, "used": used, "avail": size - used,
            "use_pct": 100 * used / size, "inode_pct": inode_pct}


def array(name, state="active", failed=(), up=2, total=2, sync=None):
    return {"name": name, "level": "raid1", "state": state, "failed": list(failed), "up": up, "total": total,
            "sync": sync, "devices": ["sda1"], "spares": [], "map": "UU"}


def check_format(test, text):
    """The rules node_exporter enforces: HELP and TYPE once, before the samples of their family."""
    typed = set()
    for ln in text.splitlines():
        if ln.startswith("# HELP "):
            continue
        if ln.startswith("# TYPE "):
            name = ln.split()[2]
            test.assertNotIn(name, typed)
            typed.add(name)
            continue
        test.assertRegex(ln, SAMPLE)
        test.assertIn(re.split(r"[{ ]", ln)[0], typed)
    test.assertTrue(text.endswith("\n"))


class RenderTest(unittest.TestCase):
    def test_filesystems_trend_and_raid(self):
        fss = [fs("/", 80 * G, 100 * G), fs("/boot/efi", G // 10, G, inode_pct=None, fstype="vfat")]
        fc = [{"target": "/", "rate": 1.5 * G, "days": 13.3}, {"target": "/boot/efi", "rate": None, "days": None}]
        arrays = [array("md0"), array("md1", failed=["sdb1"], up=1)]
        text = prom.render(fss, fc, arrays, samples=12, now=1_800_000_000)
        check_format(self, text)
        self.assertIn('partition_therapist_filesystem_avail_bytes{mountpoint="/",fstype="ext4"} 21474836480', text)
        self.assertIn('partition_therapist_days_until_full{mountpoint="/",fstype="ext4"} 13.3', text)
        self.assertNotIn('days_until_full{mountpoint="/boot/efi"', text)
        self.assertNotIn('inodes_used_ratio{mountpoint="/boot/efi"', text)
        self.assertIn('raid_state{array="md0",level="raid1",state="ok"} 1', text)
        self.assertIn('raid_state{array="md1",level="raid1",state="degraded"} 1', text)
        self.assertIn('raid_state{array="md1",level="raid1",state="ok"} 0', text)
        self.assertIn('partition_therapist_raid_failed_devices{array="md1"} 1', text)
        self.assertIn("partition_therapist_last_run_timestamp_seconds 1800000000", text)

    def test_odd_mountpoints_are_escaped(self):
        text = prom.render([fs('/mnt/"quoted"\\dir', G, 2 * G)], [], [], samples=0)
        check_format(self, text)
        self.assertIn('mountpoint="/mnt/\\"quoted\\"\\\\dir"', text)

    def test_no_raid_no_raid_families(self):
        self.assertNotIn("raid", prom.render([fs("/", G, 2 * G)], [], [], samples=0))


class WriteTest(unittest.TestCase):
    def test_atomic_and_readable_by_node_exporter(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pt.prom")
            prom.write(path, "a 1\n")
            prom.write(path, "a 2\n")
            with open(path) as f:
                self.assertEqual(f.read(), "a 2\n")
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o644)
            self.assertEqual(os.listdir(d), ["pt.prom"])

    def test_a_failed_write_leaves_no_crumbs(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(prom.os, "replace", side_effect=OSError("no")):
            with self.assertRaises(OSError):
                prom.write(os.path.join(d, "pt.prom"), "a 1\n")
            self.assertEqual(os.listdir(d), [])


class CliTest(unittest.TestCase):
    def test_demo_to_stdout(self):
        r = run_cli("--demo", "watch", "--prom", "-")
        self.assertEqual(r.returncode, 0, r.stderr)
        check_format(self, r.stdout)
        self.assertIn('days_until_full{mountpoint="/",fstype="ext4"} 6.2', r.stdout)

    def test_demo_writes_no_files(self):
        r = run_cli("--demo", "watch", "--prom", "/nonexistent/pt.prom")
        self.assertEqual(r.returncode, 0)
        self.assertIn("nothing was written", r.stdout)


if __name__ == "__main__":
    unittest.main()
