import unittest
from unittest import mock

from partition_therapist import i18n, status


def fs(target, use, inode):
    return {"target": target, "use_pct": use, "inode_pct": inode}


class WarningsTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_thresholds(self):
        w = status.warnings([fs("/", 84.9, 10), fs("/a", 85, None), fs("/b", 50, 96)])
        self.assertEqual([lvl for lvl, _ in w], ["warn", "crit"])
        self.assertIn("/a", w[0][1])
        self.assertIn("inode", w[1][1])

    def test_filesystems_skips_pseudo_and_bind_duplicates(self):
        data = {"filesystems": [
            {"source": "/dev/x", "target": "/", "fstype": "ext4", "options": "rw"},
            {"source": "tmpfs", "target": "/run", "fstype": "tmpfs", "options": "rw"},
            {"source": "/dev/x", "target": "/", "fstype": "ext4", "options": "rw"},
            {"source": "/dev/loop1", "target": "/snap/core/1", "fstype": "squashfs", "options": "ro"},
        ]}
        with mock.patch.object(status, "run_json", return_value=data):
            out = status.filesystems()
        self.assertEqual([f["target"] for f in out], ["/"])
        self.assertGreater(out[0]["size"], 0)

    def test_flatten(self):
        tree = [{"name": "sda", "children": [{"name": "sda1"}]}]
        self.assertEqual([(d, x["name"]) for d, x in status.flatten(tree)], [(0, "sda"), (1, "sda1")])


if __name__ == "__main__":
    unittest.main()
