import os
import tempfile
import unittest
from unittest import mock

from partition_therapist import deleted, i18n

from .helpers import run_cli


def fake(path, data=b""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


class RealProcess(unittest.TestCase):
    def test_sees_our_own_deleted_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = f"{d}/gone.log"
            with open(p, "wb") as f:
                f.write(os.urandom(64 * 1024))
                f.flush()
                os.fsync(f.fileno())
                os.unlink(p)
                found = [x for x in deleted.find([{"target": d}], min_size=1) if x["path"] == p]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["mount"], d)
        self.assertIn(os.getpid(), [q["pid"] for q in found[0]["procs"]])
        self.assertGreaterEqual(found[0]["size"], 64 * 1024)

    def test_a_file_that_still_has_a_name_is_not_reported(self):
        with tempfile.TemporaryDirectory() as d:
            p = f"{d}/kept (deleted)"          # a name can say anything
            with open(p, "wb") as f:
                f.write(os.urandom(64 * 1024))
                f.flush()
                os.fsync(f.fileno())
                self.assertEqual([x for x in deleted.find([{"target": d}], min_size=1)
                                  if x["path"].startswith(d)], [])


class Words(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_service_is_named_in_the_hint(self):
        with tempfile.TemporaryDirectory() as proc:
            fake(f"{proc}/7/cgroup", b"0::/system.slice/nginx.service\n")
            with mock.patch.object(deleted, "PROC", proc):
                self.assertEqual(deleted._unit("7"), "nginx.service")
                self.assertEqual(deleted._unit("8"), "")

    def test_hint_and_holders(self):
        x = {"procs": [{"pid": 1, "name": "java", "unit": ""}, {"pid": 2, "name": "java", "unit": ""}]}
        self.assertEqual(deleted.holders(x), "java (pid 1), and 1 more")
        self.assertEqual(deleted.hint(x), "close or restart java")

    def test_warns_per_filesystem_above_the_threshold(self):
        items = [{"mount": "/", "size": 300 * 1024**2}, {"mount": "/", "size": 300 * 1024**2},
                 {"mount": "/srv", "size": 100 * 1024**2}]
        w = deleted.warnings(items)
        self.assertEqual(len(w), 1)
        self.assertIn("/: 600.0M", w[0][1])

    def test_demo_status_shows_them(self):
        out = run_cli("--demo", "status").stdout
        self.assertIn("DELETED BUT STILL OPEN", out)
        self.assertIn("sudo systemctl restart nginx.service", out)


if __name__ == "__main__":
    unittest.main()
