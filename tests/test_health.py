import unittest
from unittest import mock

from partition_therapist import health, i18n

DISK = {"path": "/dev/sda", "model": "X", "size": 1}


def check(data):
    with mock.patch.object(health, "have", return_value=True), \
         mock.patch.object(health, "is_root", return_value=True), \
         mock.patch.object(health, "run_json", return_value=data):
        return health.check(DISK)


class HealthTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_healthy_ata(self):
        r = check({"smart_status": {"passed": True}, "temperature": {"current": 35},
                   "ata_smart_attributes": {"table": [{"id": 5, "raw": {"value": 0}}]}})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["temp_c"], 35)

    def test_pending_sectors_are_a_warning(self):
        r = check({"smart_status": {"passed": True},
                   "ata_smart_attributes": {"table": [{"id": 197, "raw": {"value": 8}}]}})
        self.assertEqual(r["status"], "warn")
        self.assertIn("Current_Pending_Sector = 8", r["issues"])

    def test_failed_self_assessment(self):
        r = check({"smart_status": {"passed": False},
                   "ata_smart_attributes": {"table": [{"id": 5, "raw": {"value": 3}}]}})
        self.assertEqual(r["status"], "fail")

    def test_nvme_critical_warning(self):
        r = check({"smart_status": {"passed": True},
                   "nvme_smart_health_information_log": {"critical_warning": 4, "percentage_used": 3}})
        self.assertEqual(r["status"], "fail")

    def test_device_that_cannot_be_opened(self):
        r = check({"smartctl": {"exit_status": 2, "messages": [{"string": "No such device"}]}})
        self.assertEqual(r["status"], "unknown")
        self.assertIn("No such device", r["issues"][0])

    def test_without_root(self):
        with mock.patch.object(health, "have", return_value=True), \
             mock.patch.object(health, "is_root", return_value=False):
            r = health.check(DISK)
        self.assertEqual(r["status"], "unknown")
        self.assertIn("root", r["issues"][0])


    def test_virtio_disk_is_virtual_not_unknown(self):
        with mock.patch.object(health, "run_json") as rj:
            r = health.check({"name": "vda", "path": "/dev/vda", "model": "", "size": 1})
        rj.assert_not_called()
        self.assertEqual(r["status"], "virtual")
        self.assertEqual(r["issues"], [])


if __name__ == "__main__":
    unittest.main()
