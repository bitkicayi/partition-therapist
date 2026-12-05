import os
import tempfile
import unittest
from unittest import mock

from partition_therapist import health, i18n, status

HEALTHY = """Personalities : [raid1] [linear] [multipath] [raid0] [raid6] [raid5] [raid4] [raid10]
md0 : active raid1 vdc[1] vdb[0]
      2094080 blocks super 1.2 [2/2] [UU]

unused devices: <none>
"""

DEGRADED_REBUILDING = """Personalities : [raid1]
md0 : active raid1 vdd[2] vdc[1](F) vdb[0]
      2094080 blocks super 1.2 [2/1] [U_]
      [=>...................]  recovery =  8.5% (179072/2094080) finish=0.1min speed=179072K/sec

md1 : active raid0 sdb1[1] sda1[0]
      4188160 blocks super 1.2 512k chunks

md127 : inactive sdc[0](S)
      1046528 blocks super 1.2

unused devices: <none>
"""

RESYNC = """Personalities : [raid1]
md0 : active (auto-read-only) raid1 sdb[1] sda[0]
      976630464 blocks super 1.2 [2/2] [UU]
      [======>..............]  resync = 31.2% (304784256/976630464) finish=55.4min speed=202036K/sec
      bitmap: 6/8 pages [24KB], 65536KB chunk

unused devices: <none>
"""


def parse(text):
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write(text)
    try:
        return status.raid_arrays(f.name)
    finally:
        os.unlink(f.name)


class MdstatTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_healthy_mirror(self):
        [a] = parse(HEALTHY)
        self.assertEqual((a["name"], a["level"], a["map"], a["up"], a["total"]), ("md0", "raid1", "UU", 2, 2))
        self.assertEqual(sorted(a["devices"]), ["vdb", "vdc"])
        self.assertEqual(status.raid_health(a), "ok")
        self.assertEqual(status.warnings([], arrays=[a]), [])

    def test_degraded_failed_and_rebuilding(self):
        md0, md1, md127 = parse(DEGRADED_REBUILDING)
        self.assertEqual(md0["failed"], ["vdc"])
        self.assertEqual(md0["sync"], {"action": "recovery", "pct": 8.5})
        self.assertEqual(status.raid_health(md0), "degraded")
        self.assertEqual(status.raid_health(md1), "ok")        # raid0 has no map; nothing to say
        self.assertEqual(md127["spares"], ["sdc"])
        self.assertEqual(status.raid_health(md127), "inactive")
        w = status.warnings([], arrays=[md0, md1, md127])
        self.assertEqual([lvl for lvl, _m in w], ["crit", "crit"])
        self.assertIn("md0 (raid1) is degraded: 1 of 2 disks [U_], failed: vdc, recovery 8.5%", w[0][1])
        self.assertIn("md127", w[1][1])

    def test_resync_on_a_healthy_array_is_a_warning(self):
        [a] = parse(RESYNC)
        self.assertEqual(a["level"], "raid1")
        self.assertEqual(status.raid_health(a), "syncing")
        [(lvl, msg)] = status.warnings([], arrays=[a])
        self.assertEqual(lvl, "warn")
        self.assertIn("resync 31.2%", msg)

    def test_no_mdstat_no_raid(self):
        self.assertEqual(status.raid_arrays("/nonexistent/mdstat"), [])

    def test_both_languages_render(self):
        a = parse(DEGRADED_REBUILDING)[0]
        for lang in ("en", "tr"):
            i18n.set_lang(lang)
            self.assertTrue(status.raid_label(a))
            self.assertTrue(status.warnings([], arrays=[a])[0][1])


def nvme(**log):
    data = {"smart_status": {"passed": True}, "nvme_smart_health_information_log": log}
    with mock.patch.object(health, "have", return_value=True), \
         mock.patch.object(health, "is_root", return_value=True), \
         mock.patch.object(health, "run_json", return_value=data):
        return health.check({"name": "nvme0n1", "path": "/dev/nvme0n1", "model": "X", "size": 1})


class NvmeTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_young_drive(self):
        r = nvme(percentage_used=3, available_spare=100, available_spare_threshold=10, data_units_written=2_000_000)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["details"]["written"], 2_000_000 * 512_000)

    def test_wear_tiers(self):
        self.assertEqual(nvme(percentage_used=79)["status"], "ok")
        r = nvme(percentage_used=85)
        self.assertEqual(r["status"], "warn")
        self.assertIn("shopping", r["issues"][0])
        r = nvme(percentage_used=104)
        self.assertEqual(r["status"], "warn")
        self.assertIn("borrowed time", r["issues"][0])

    def test_spare_below_threshold_fails(self):
        r = nvme(percentage_used=40, available_spare=9, available_spare_threshold=10)
        self.assertEqual(r["status"], "fail")
        self.assertIn("spare blocks at 9%", r["issues"][0])


if __name__ == "__main__":
    unittest.main()
