import io
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

from partition_therapist import common, grow, i18n
from tests.test_grow import GIB_SECTORS, fake_sysfs, lsblk


class BackupStepsTest(unittest.TestCase):
    def test_partition_table_and_vg(self):
        b = grow.backup_steps(disk="sda", vg="data", stamp="S")
        d = f"{grow.BACKUP_ROOT}/S"
        self.assertEqual(b[0], ["install", "-d", "-m", "700", d])
        self.assertEqual(list(b[1]), ["sfdisk", "--dump", "/dev/sda"])
        self.assertEqual(b[1].to, f"{d}/sda.sfdisk")
        self.assertEqual(b[2], ["vgcfgbackup", "-f", f"{d}/data.vg", "data"])
        self.assertEqual(common.show(b[1]), f"sfdisk --dump /dev/sda > {d}/sda.sfdisk")

    def test_proposals_back_up_before_growing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(grow, "SYS_BLOCK", tmp):
            fake_sysfs(tmp, "sda", 20, [("sda1", 1, 2048, 10 * GIB_SECTORS)])
            with mock.patch.object(grow, "run_json", return_value=lsblk("ext4", "/srv")), \
                 mock.patch.object(grow, "have", return_value=True):
                p = grow.partition_proposals()[0]
        plan = p.plan()
        self.assertEqual(plan[0][0], "install")
        self.assertEqual(list(plan[1])[:2], ["sfdisk", "--dump"])
        self.assertEqual(plan[2:], p.steps)
        self.assertIn("sfdisk --dump /dev/sda > ", p.to_dict()["backups"][1])

    def test_missing_sfdisk_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(grow, "SYS_BLOCK", tmp):
            fake_sysfs(tmp, "sda", 20, [("sda1", 1, 2048, 10 * GIB_SECTORS)])
            with mock.patch.object(grow, "run_json", return_value=lsblk("ext4", "/srv")), \
                 mock.patch.object(grow, "have", side_effect=lambda c: c != "sfdisk"):
                p = grow.partition_proposals()[0]
        self.assertIn("fdisk", p.missing)


class SavedExecuteTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, val in (("DEMO", False), ("log", lambda m: None)):
            p = mock.patch.object(common, name, val)
            p.start()
            self.addCleanup(p.stop)

    def test_output_lands_in_a_private_file(self):
        out = os.path.join(self.tmp.name, "pt.sfdisk")
        ok = common.execute([common.Saved([sys.executable, "-c", "print('label: gpt')"], out)],
                            stream=io.StringIO())
        self.assertTrue(ok)
        with open(out) as f:
            self.assertEqual(f.read(), "label: gpt\n")
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)

    def test_failed_backup_stops_the_grow(self):
        marker = os.path.join(self.tmp.name, "grown")
        steps = [common.Saved([sys.executable, "-c", "raise SystemExit(1)"], os.path.join(self.tmp.name, "x")),
                 [sys.executable, "-c", f"open({marker!r}, 'w')"]]
        self.assertFalse(common.execute(steps, stream=io.StringIO()))
        self.assertFalse(os.path.exists(marker))


if __name__ == "__main__":
    unittest.main()
