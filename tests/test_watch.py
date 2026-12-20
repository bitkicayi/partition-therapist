import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from partition_therapist import common, i18n, status, watch
from tests.helpers import run_cli

G = 1024**3
DAY = 86400
NOW = 1_800_000_000


def fs(target, used, size, avail=None):
    avail = size - used if avail is None else avail
    return {"target": target, "used": used, "size": size, "avail": avail,
            "use_pct": round(100 * used / size, 1)}


def samples(target, size, used_by_day, start=NOW - 30 * DAY):
    return [{"t": start + i * DAY, "fs": {target: [u, size]}} for i, u in enumerate(used_by_day)]


class TrendTest(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")

    def test_steady_growth_gives_a_date(self):
        size = 100 * G
        hist = samples("/", size, [50 * G + d * G for d in range(30)])      # +1 G a day
        [r] = watch.forecast(hist, [fs("/", 80 * G, size)], now=NOW)
        self.assertEqual(r["trend"], "filling")
        self.assertAlmostEqual(r["rate"] / G, 1.0, places=3)
        self.assertAlmostEqual(r["days"], 20.0, places=1)
        self.assertEqual(r["full_on"], watch._dt.date.fromtimestamp(NOW + 20 * DAY).isoformat())
        [(lvl, msg)] = watch.warnings([r])
        self.assertEqual(lvl, "warn")
        self.assertIn("/ fills up in ~20 days", msg)

    def test_a_week_left_is_critical(self):
        size = 100 * G
        hist = samples("/", size, [80 * G + d * 2 * G for d in range(10)], start=NOW - 10 * DAY)
        [r] = watch.forecast(hist, [fs("/", 98 * G, size, avail=12 * G)], now=NOW)
        self.assertAlmostEqual(r["days"], 6.0, places=1)
        self.assertEqual(watch.warnings([r])[0][0], "crit")

    def test_flat_and_shrinking(self):
        size = 100 * G
        flat = samples("/", size, [40 * G + (d % 3) * 1024**2 for d in range(20)])
        down = samples("/", size, [60 * G - d * 512 * 1024**2 for d in range(20)])
        self.assertEqual(watch.forecast(flat, [fs("/", 40 * G, size)], now=NOW)[0]["trend"], "steady")
        r = watch.forecast(down, [fs("/", 50 * G, size)], now=NOW)[0]
        self.assertEqual(r["trend"], "shrinking")
        self.assertEqual(watch.warnings([r]), [])

    def test_a_cleanup_is_not_a_trend(self):
        size = 100 * G
        used = [50 * G + d * G for d in range(20)] + [40 * G, 40.5 * G]   # cleaned 29 G yesterday
        hist = samples("/", size, [int(u) for u in used], start=NOW - 22 * DAY)
        [r] = watch.forecast(hist, [fs("/", int(40.5 * G), size)], now=NOW)
        # the new segment has only 2 points: the rate before the cleanup is used, against today's free space
        self.assertAlmostEqual(r["rate"] / G, 1.0, places=3)
        self.assertAlmostEqual(r["days"], 59.5, places=1)

    def test_too_little_history(self):
        size = 100 * G
        hist = samples("/", size, [50 * G, 51 * G], start=NOW - 2 * DAY)
        [r] = watch.forecast(hist, [fs("/", 51 * G, size)], now=NOW)
        self.assertEqual(r["trend"], "unknown")
        self.assertIn("2 of 3 pages", watch.describe(r))

    def test_old_samples_are_outside_the_window(self):
        size = 100 * G
        hist = samples("/", size, [10 * G + d * G for d in range(10)], start=NOW - 90 * DAY)
        self.assertEqual(watch.forecast(hist, [fs("/", 30 * G, size)], now=NOW)[0]["trend"], "unknown")

    def test_turkish(self):
        i18n.set_lang("tr")
        size = 100 * G
        hist = samples("/", size, [50 * G + d * G for d in range(30)])
        [r] = watch.forecast(hist, [fs("/", 80 * G, size)], now=NOW)
        self.assertIn("gün içinde dolu", watch.describe(r))
        self.assertIn("bu gidişle", watch.warnings([r])[0][1])


class ArrowTest(unittest.TestCase):
    def test_arrows_in_both_languages(self):
        filling = {"trend": "filling", "days": 6.2}
        i18n.set_lang("en")
        self.assertEqual(watch.arrow(filling), "↗ 6 days")
        self.assertEqual(watch.arrow({"trend": "filling", "days": 1.2}), "↗ 1 day")
        self.assertEqual(watch.arrow({"trend": "filling", "days": 0.3}), "↗ <1 day")
        self.assertEqual(watch.arrow({"trend": "steady", "days": None}), "→")
        self.assertEqual(watch.arrow({"trend": "shrinking", "days": None}), "↘")
        self.assertEqual(watch.arrow({"trend": "unknown", "days": None}), "")
        self.assertEqual(watch.arrow(None), "")
        i18n.set_lang("tr")
        self.assertEqual(watch.arrow(filling), "↗ 6 gün")


class DiaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sub" / "history.jsonl"

    def test_record_appends_prunes_and_is_readable(self):
        fss = [fs("/", 10 * G, 100 * G), fs("/srv", 1 * G, 50 * G)]
        with mock.patch.object(status, "filesystems", return_value=fss):
            watch.record(now=NOW - 500 * DAY, path=self.path)       # too old, pruned later
            watch.record(now=NOW - DAY, path=self.path)
            with open(self.path, "a") as f:
                f.write("not json\n")
            watch.record(now=NOW, path=self.path)
        h = watch.history(self.path)
        self.assertEqual([s["t"] for s in h], [NOW - DAY, NOW])
        self.assertEqual(h[-1]["fs"]["/srv"], [1 * G, 50 * G])
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o644)

    def test_missing_diary_is_empty(self):
        self.assertEqual(watch.history(self.path), [])

    def test_a_broken_diary_does_not_break_status(self):
        with mock.patch.object(watch, "history", side_effect=RuntimeError("boom")):
            self.assertEqual(watch.current_warnings([fs("/", 1, 2)]), [])

    def test_where_the_diary_lives(self):
        with mock.patch.object(common, "is_root", return_value=True):
            self.assertEqual(str(watch.history_path(for_write=True)), watch.HISTORY)
        with mock.patch.object(common, "is_root", return_value=False), \
             mock.patch.dict(os.environ, {"XDG_STATE_HOME": self.tmp.name}), \
             mock.patch.object(watch, "HISTORY", "/nonexistent/history.jsonl"):
            self.assertEqual(watch.history_path(), Path(self.tmp.name) / "partition-therapist/history.jsonl")


class CliTest(unittest.TestCase):
    def test_demo_watch_exit_codes_and_languages(self):
        r = run_cli("--demo", "watch")
        self.assertEqual(r.returncode, 1, r.stderr)           # / fills up within 14 days
        self.assertIn("full in ~", r.stdout)
        self.assertEqual(run_cli("--demo", "watch", "--days", "3").returncode, 0)
        self.assertIn("doluyor", run_cli("--demo", "status", lang="tr").stdout)
        data = json.loads(run_cli("--demo", "watch", "--json").stdout)
        self.assertEqual({r["target"] for r in data["forecast"]}, {"/", "/boot", "/boot/efi", "/srv/backup"})
        self.assertIn("nothing was written", run_cli("--demo", "watch", "--record").stdout)

    def test_status_warns_about_the_trend(self):
        self.assertIn("/ fills up in ~", run_cli("--demo", "status").stdout)

    def test_status_has_a_trend_column(self):
        out = run_cli("--demo", "status").stdout
        self.assertIn("TREND", out)
        self.assertRegex(out, r"/ +ext4 .* ↗ 6 days")
        self.assertIn("↗ 6 gün", run_cli("--demo", "status", lang="tr").stdout)
        data = json.loads(run_cli("--demo", "status", "--json").stdout)
        self.assertEqual(next(r for r in data["forecast"] if r["target"] == "/")["trend"], "filling")

    def test_no_diary_no_column(self):
        import io
        from contextlib import redirect_stdout
        from partition_therapist import cli
        out = io.StringIO()
        with mock.patch.object(status, "filesystems", return_value=[dict(fs("/", G, 2 * G), fstype="ext4",
                               readonly=False, inode_pct=1.0)]), \
             mock.patch.object(status, "block_devices", return_value=[]), \
             mock.patch.object(status, "raid_arrays", return_value=[]), \
             mock.patch.object(watch, "history", return_value=[]), redirect_stdout(out):
            cli.main(["--lang", "en", "status"])
        self.assertNotIn("TREND", out.getvalue())


class ChartTest(unittest.TestCase):
    NOW = 1_800_000_000
    G = 1024**3

    def draw(self, used, rate, days=range(20, 0, -1), past=None, **kw):
        fs = {"target": "/", "size": 100 * self.G, "used": used * self.G, "avail": (100 - used) * self.G}
        samples = [{"t": self.NOW - k * 86400, "fs": {"/": [(past or used) * self.G, 100 * self.G]}} for k in days]
        return watch.chart(samples, fs, rate and rate * self.G, now=self.NOW, **kw)

    def test_shape(self):
        rows = self.draw(50, 1, width=44, height=6)
        self.assertEqual(len(rows), 6)
        self.assertEqual({len(p) + len(a) for p, a in rows}, {44})
        self.assertIn(len(rows[0][0]), (30, 31))     # 30 of 44 days are behind us

    def test_the_line_stops_when_the_disk_is_full(self):
        top = self.draw(93, 1, width=44, height=10)[0][1]      # full in 7 of the 14 days ahead
        self.assertTrue(top.strip())
        self.assertFalse(top[9:].strip())

    def test_no_rate_no_future(self):
        self.assertFalse("".join(a for _p, a in self.draw(50, None)).strip())

    def test_full_and_empty_stay_inside(self):
        for used, rate in ((100, 1), (0, -1), (1, -5), (99, 500)):
            self.assertEqual(len(self.draw(used, rate, height=5)), 5)

    def test_a_cleanup_is_a_drop(self):
        rows = self.draw(20, None, past=90, height=10)
        self.assertTrue(all(p.strip() for p, _a in rows[1:8]))

    def test_one_page_is_not_a_picture(self):
        self.assertEqual(self.draw(50, 1, days=[3]), [])
        self.assertEqual(self.draw(50, 1, days=[90, 80, 70]), [])     # older than the window


if __name__ == "__main__":
    unittest.main()
