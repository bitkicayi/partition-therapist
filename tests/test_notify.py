import contextlib
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from partition_therapist import cli, common, i18n, notify, status, watch

from .helpers import run_cli

NOW, DAY, G = 1_800_000_000, 86400, 1024**3


def fs(pct, target="/", inode=10.0, readonly=False):
    return {"target": target, "use_pct": pct, "avail": 3 * G, "inode_pct": inode, "readonly": readonly,
            "used": 60 * G, "size": 69 * G}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = {"XDG_STATE_HOME": f"{tmp.name}/state", "XDG_CONFIG_HOME": f"{tmp.name}/config"}
        i18n.set_lang("en")
        self.addCleanup(i18n.set_lang, "en")
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(common, "DEMO", False),
                  mock.patch.object(common, "is_root", return_value=False)):
            p.start()
            self.addCleanup(p.stop)


class Check(Base):
    def look(self, *fss, now=NOW, days=None, arrays=(), works=True):
        """The titles it sent."""
        fc = [{"target": f["target"], "days": days} for f in fss]
        with mock.patch.object(status, "filesystems", return_value=list(fss)), \
                mock.patch.object(watch, "current_forecast", return_value=fc), \
                mock.patch.object(status, "raid_arrays", return_value=list(arrays)), \
                mock.patch.object(watch, "record_home"), \
                mock.patch.object(notify, "send", return_value=works) as send:
            self.result = notify.check(now)
        self.bodies = [x.args[1] for x in send.call_args_list]
        return [x.args[2] for x in send.call_args_list]

    def test_speaks_once_per_level_on_the_way_up(self):
        self.assertEqual(self.look(fs(80)), [])
        self.assertEqual(self.look(fs(86)), ["warn"])
        self.assertEqual(self.look(fs(90)), [])
        self.assertEqual(self.look(fs(96)), ["crit"])
        self.assertIn("/ is 96% full, 3.0G left.", self.bodies[0])
        self.assertEqual(self.look(fs(97)), [])

    def test_wobbling_around_the_line_is_one_notification(self):
        self.assertEqual(self.look(fs(95.1)), ["crit"])
        for pct in (94.9, 95.1, 93.5, 95.2):
            self.assertEqual(self.look(fs(pct)), [])

    def test_a_real_cleanup_is_remembered_and_a_refill_is_news(self):
        self.assertEqual(self.look(fs(96)), ["crit"])
        self.assertEqual(self.look(fs(88)), [])       # still a warning, but it already said worse
        self.assertEqual(self.look(fs(96)), ["crit"])
        self.assertEqual(self.look(fs(70)), [])
        self.assertEqual(notify.load_state(), {})
        self.assertEqual(self.look(fs(86)), ["warn"])

    def test_reminds_weekly_only_while_critical(self):
        self.look(fs(96), fs(86, "/home"))
        self.assertEqual(self.look(fs(96), fs(86, "/home"), now=NOW + 6 * DAY), [])
        self.assertEqual(self.look(fs(96), fs(86, "/home"), now=NOW + 7 * DAY), ["crit"])
        self.assertEqual(self.look(fs(96), fs(86, "/home"), now=NOW + 8 * DAY), [])

    def test_a_failed_one_is_tried_again(self):
        self.look(fs(96), works=False)
        self.assertEqual(self.result, (0, 1))
        self.assertEqual(self.look(fs(96)), ["crit"])

    def test_the_forecast_counts_too(self):
        self.assertEqual(self.look(fs(60), days=5.0), ["crit"])
        self.assertIn("Full in ~5.0 days", self.bodies[0])
        self.assertEqual(self.look(fs(60), days=8.0), [])
        self.assertEqual(self.look(fs(60), days=6.0), [])

    def test_inodes_raid_and_readonly(self):
        self.assertEqual(self.look(fs(10, inode=99.0)), ["crit"])
        self.assertEqual(self.look(fs(100, "/mnt/iso", readonly=True)), [])
        md = {"name": "md0", "state": "active", "level": "raid1", "devices": ["sda1"], "failed": ["sdb1"],
              "spares": [], "total": 2, "up": 1, "map": "U_", "sync": None}
        self.assertEqual(self.look(arrays=[md]), ["crit"])
        self.assertIn("sdb1", self.bodies[0])
        checking = dict(md, failed=[], up=2, map="UU", sync={"action": "check", "pct": 3.0})
        self.assertEqual(self.look(arrays=[dict(checking, name="md1")]), [])

    def test_a_broken_state_file_is_a_fresh_start(self):
        for text in ("nonsense", "[]", '{"space:/": 3}'):
            notify.state_path().parent.mkdir(parents=True, exist_ok=True)
            notify.state_path().write_text(text)
            self.assertEqual(self.look(fs(96)), ["crit"])


class Culprit(Base):
    def test_your_home_is_written_down_once_a_day_and_named(self):
        home = self.dir / "you"
        big = home / ".cache/browser"
        big.mkdir(parents=True)
        real = [dict(fs(96), target="/", fstype="ext4")]
        with mock.patch.dict(os.environ, HOME=str(home)), mock.patch.object(watch, "MIN_DIR", 100_000), \
                mock.patch.object(watch, "_mount_of", return_value="/"), \
                mock.patch.object(watch, "dir_history", wraps=watch.dir_history), \
                mock.patch.object(watch, "HISTORY", str(self.dir / "nobody/history.jsonl")):
            now = time.time()
            (big / "a").write_bytes(os.urandom(200_000))
            self.assertTrue(watch.record_home(real, now - 3 * DAY))
            self.assertFalse(watch.record_home(real, now - 3 * DAY + 3600))
            (big / "b").write_bytes(os.urandom(900_000))
            self.assertTrue(watch.record_home(real, now - 60))
            self.assertEqual(watch.home_path().stat().st_mode & 0o777, 0o600)
            body = notify.conditions(real, [], [])[0]["body"]
        self.assertIn("grew in the last 3 days: ~/.cache/browser +", body)

    def test_the_mount_is_the_one_home_is_on(self):
        fss = [{"target": "/nowhere-at-all", "fstype": "ext4"}, {"target": str(self.dir), "fstype": "ext4"}]
        self.assertEqual(watch._mount_of(str(self.dir), fss), str(self.dir))
        self.assertIsNone(watch._mount_of(str(self.dir), [dict(fss[1], fstype="nfs4")]))


class Send(Base):
    def test_escapes_markup_and_keeps_utf8(self):
        with mock.patch("subprocess.run") as run:
            run.return_value.returncode = 0
            self.assertTrue(notify.send("Başlık", "/mnt/a&b <c>", "crit"))
        argv = run.call_args.args[0]
        self.assertEqual(argv[-3:], ["--", "Başlık", "/mnt/a&amp;b &lt;c&gt;"])
        self.assertIn("critical", argv)
        self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C.UTF-8")

    def test_no_notify_send_is_a_failure_not_a_crash(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertFalse(notify.send("a", "b"))


class Switch(Base):
    def cli(self, what):
        with mock.patch.object(common, "have", return_value=True), \
                mock.patch.object(notify, "check", return_value=(0, 0)), \
                mock.patch.object(common, "execute", return_value=True) as ex:
            with contextlib.redirect_stdout(io.StringIO()):     # in this process, so nothing real is switched
                rc = cli.main(["--lang", "tr", "watch", "--notify", what])
        return rc, [s for x in ex.call_args_list for s in x.args[0]]

    def test_on_writes_the_units_and_off_takes_everything_back(self):
        rc, steps = self.cli("on")
        self.assertEqual(rc, 0)
        self.assertIn(["systemctl", "--user", "enable", "--now", "partition-therapist-notify.timer"], steps)
        service, timer = (p.read_text() for p in notify.unit_paths())
        self.assertIn("--lang tr watch --notify check", service)
        self.assertIn("OnCalendar=hourly", timer)
        notify._save_state({"space:/": {"level": 2, "sent": NOW}})
        self.assertEqual(self.cli("off")[0], 0)
        self.assertFalse(notify.is_on() or notify.state_path().exists())
        self.assertEqual(self.cli("off"), (0, []))

    def test_root_and_demo_change_nothing(self):
        with mock.patch.object(common, "is_root", return_value=True):
            self.assertEqual(self.cli("on"), (1, []))
        self.assertFalse(notify.is_on())
        p = run_cli("--demo", "watch", "--notify", "on")
        self.assertEqual((p.returncode, notify.is_on()), (0, False))

    def test_percent_and_quotes_survive_the_unit_file(self):
        self.assertEqual(notify._quote('a%b "c"\\'), '"a%%b \\"c\\"\\\\"')
