import os
import tempfile
import unittest
from unittest import mock

from partition_therapist import grow, i18n

GIB_SECTORS = 1024**3 // 512


def fake_sysfs(root, disk, disk_gib, parts):
    """parts: [(name, number, start_sector, size_sectors)]"""
    os.makedirs(f"{root}/{disk}")
    with open(f"{root}/{disk}/size", "w") as f:
        f.write(str(disk_gib * GIB_SECTORS))
    for name, num, start, size in parts:
        os.makedirs(f"{root}/{disk}/{name}")
        for k, v in (("partition", num), ("start", start), ("size", size)):
            with open(f"{root}/{disk}/{name}/{k}", "w") as f:
                f.write(str(v))


def lsblk(fstype, mnt):
    return {"blockdevices": [{"fstype": fstype, "mountpoints": [mnt]}]}


class PartitionTailTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(grow, "SYS_BLOCK", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def test_ext4_partition_with_space_after_it(self):
        fake_sysfs(self.tmp.name, "sda", 20, [("sda1", 1, 2048, 10 * GIB_SECTORS)])
        with mock.patch.object(grow, "run_json", return_value=lsblk("ext4", "/srv")), \
             mock.patch.object(grow, "have", return_value=True):
            props = grow.partition_proposals()
        self.assertEqual(len(props), 1)
        p = props[0]
        self.assertEqual(p.target, "sda1")
        self.assertEqual(p.steps, [["growpart", "/dev/sda", "1"], ["resize2fs", "/dev/sda1"]])
        self.assertAlmostEqual(p.gain / 1024**3, 10, delta=0.01)
        self.assertEqual(p.missing, [])
        self.assertEqual((p.whole, p.size), (20 * 1024**3, 10 * 1024**3))

    def test_only_the_last_partition_counts(self):
        fake_sysfs(self.tmp.name, "sda", 20, [("sda1", 1, 2048, 2 * GIB_SECTORS),
                                             ("sda2", 2, 2048 + 2 * GIB_SECTORS, 18 * GIB_SECTORS - 4096)])
        with mock.patch.object(grow, "run_json", return_value=lsblk("ext4", "/")), \
             mock.patch.object(grow, "have", return_value=True):
            self.assertEqual(grow.partition_proposals(), [])

    def test_lvm_pv_gets_pvresize_and_lvextend(self):
        fake_sysfs(self.tmp.name, "vda", 50, [("vda3", 3, 4096, 20 * GIB_SECTORS)])

        def rj(argv, timeout=60):
            if argv[0] == "pvs":
                return {"report": [{"pv": [{"vg_name": "ubuntu-vg"}]}]}
            return lsblk("LVM2_member", None)
        lv = {"lv_path": "/dev/ubuntu-vg/ubuntu-lv", "vg": "ubuntu-vg", "mnt": "/"}
        with mock.patch.object(grow, "run_json", side_effect=rj), \
             mock.patch.object(grow, "have", return_value=True), \
             mock.patch.object(grow, "_mounted_lvs", return_value=[lv]):
            p = grow.partition_proposals()[0]
        self.assertEqual(p.steps, [["growpart", "/dev/vda", "3"], ["pvresize", "/dev/vda3"],
                                   ["lvextend", "-r", "-l", "+100%FREE", "/dev/ubuntu-vg/ubuntu-lv"]])

    def test_pv_with_mounted_lv_on_newer_lsblk(self):
        # util-linux 2.39 (24.04) lists a device's children flat, and first, unless -d is given
        fake_sysfs(self.tmp.name, "vdb", 10, [("vdb1", 1, 2048, 4 * GIB_SECTORS)])

        def rj(argv, timeout=60):
            if argv[0] == "pvs":
                return {"report": [{"pv": [{"vg_name": "data"}]}]}
            child = {"fstype": "ext4", "mountpoints": ["/srv/data"]}
            pv = {"fstype": "LVM2_member", "mountpoints": [None]}
            return {"blockdevices": [pv] if "-d" in argv else [child, pv]}
        lv = {"lv_path": "/dev/data/srv", "vg": "data", "mnt": "/srv/data"}
        with mock.patch.object(grow, "run_json", side_effect=rj), \
             mock.patch.object(grow, "have", return_value=True), \
             mock.patch.object(grow, "_mounted_lvs", return_value=[lv]):
            p = grow.partition_proposals()[0]
        self.assertEqual(p.steps[1], ["pvresize", "/dev/vdb1"])
        self.assertNotIn(["resize2fs", "/dev/vdb1"], p.steps)
        self.assertEqual(p.backups[-1][:2], ["vgcfgbackup", "-f"])
        self.assertEqual(p.backups[-1][-1], "data")

    def test_missing_growpart_is_reported(self):
        fake_sysfs(self.tmp.name, "sda", 20, [("sda1", 1, 2048, 10 * GIB_SECTORS)])
        with mock.patch.object(grow, "run_json", return_value=lsblk("ext4", "/")), \
             mock.patch.object(grow, "have", side_effect=lambda c: c != "growpart"):
            p = grow.partition_proposals()[0]
        self.assertEqual(p.missing, ["cloud-guest-utils"])

    def test_loop_devices_are_ignored(self):
        fake_sysfs(self.tmp.name, "loop0", 20, [("loop0p1", 1, 2048, GIB_SECTORS)])
        with mock.patch.object(grow, "run_json", return_value=lsblk("ext4", "/")):
            self.assertEqual(grow.partition_proposals(), [])


class LvmFreeTest(unittest.TestCase):
    def test_free_space_in_vg_proposes_lvextend(self):
        i18n.set_lang("en")
        vgs = {"report": [{"vg": [{"vg_name": "ubuntu-vg", "vg_size": "498000000000",
                                   "vg_free": "390000000000"}]}]}
        lv = {"lv_path": "/dev/ubuntu-vg/ubuntu-lv", "vg": "ubuntu-vg", "mnt": "/"}
        with mock.patch.object(grow, "have", return_value=True), \
             mock.patch.object(grow, "is_root", return_value=True), \
             mock.patch.object(grow, "run_json", return_value=vgs), \
             mock.patch.object(grow, "_mounted_lvs", return_value=[lv]):
            props = grow.lvm_proposals()
        self.assertEqual(len(props), 1)
        self.assertEqual(props[0].target, "ubuntu-vg/ubuntu-lv")
        self.assertEqual(props[0].gain, 390000000000)
        self.assertEqual(props[0].steps, [["lvextend", "-r", "-l", "+100%FREE", "/dev/ubuntu-vg/ubuntu-lv"]])

    def test_mounted_lvs_carry_their_size(self):
        lvs = {"report": [{"lv": [{"lv_path": "/dev/vg/lv", "vg_name": "vg", "lv_dm_path": "/dev/mapper/vg-lv",
                                   "lv_size": "107374182400"}]}]}
        with mock.patch.object(grow, "have", return_value=True), \
             mock.patch.object(grow, "is_root", return_value=True), \
             mock.patch.object(grow, "run_json", return_value=lvs), \
             mock.patch.object(grow, "filesystems", return_value=[{"source": "/dev/mapper/vg-lv", "target": "/"}]):
            self.assertEqual(grow._mounted_lvs()[0]["size"], 100 * 1024**3)


class BarsTest(unittest.TestCase):
    def bars(self, whole, size, gain, width=40):
        return grow.bars(grow.Proposal("lvm-free", "vg/lv", gain, "", whole=whole, size=size), width)

    def test_both_bars_fill_the_width(self):
        for whole, size, gain in ((100, 25, 75), (100, 20, 40), (1000, 1, 990), (1000, 998, 1), (1000, 1, 1)):
            for width in (3, 10, 50):
                before, after = self.bars(whole, size, gain, width)
                self.assertEqual((sum(before[:3]), sum(after[:3])), (width, width))
                self.assertGreater(before[1], 0)
                self.assertGreater(before[2], 0)     # the gain is always visible
                self.assertEqual(after[2], 0)
                self.assertEqual(after[3], size + gain)

    def test_proportions(self):
        self.assertEqual(self.bars(100, 25, 50), [(10, 10, 20, 25), (10, 30, 0, 75)])

    def test_no_picture_when_sizes_are_unknown(self):
        self.assertEqual(self.bars(0, 0, 50), [])
        self.assertEqual(self.bars(100, 80, 50), [])
        self.assertEqual(self.bars(100, 25, 50, width=2), [])


if __name__ == "__main__":
    unittest.main()
