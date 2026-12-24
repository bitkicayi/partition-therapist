import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from partition_therapist import clean, common, history, reflect

from .helpers import run_cli

M = 1024**2
LOG = """2026-12-01T10:00:00 CLEAN journal est=500
2026-12-01T10:00:00 RUN journalctl --vacuum-size=200M
2026-12-01T10:00:01 EXIT 0 journalctl --vacuum-size=200M
2026-12-01T10:00:01 FREED journal 400
2026-12-02T10:00:00 REFLECT pio-cache,trash est=900
2026-12-02T10:00:01 EXIT 0 gio trash --empty
2026-12-03T10:00:00 REFLECT app-cache est=700 key=app-cache:VS Code
2026-12-03T10:00:01 EXIT 1 rm -rf /x
2026-12-03T10:00:01 FREED app-cache 0
2026-12-04T10:00:00 CLEAN docker est=None
2026-12-05T10:00:00 GROW lvm-free vg/lv gain=5
2026-12-05T10:00:01 EXIT 1 lvextend
2026-12-06T10:00:00 RUN systemctl --user daemon-reload
not a log line
"""


class Parse(unittest.TestCase):
    def test_old_and_new_lines(self):
        a, b, c, d = history.parse(LOG)
        self.assertEqual((a["kind"], a["key"], a["est"], a["freed"], a["ok"]), ("clean", "journal", 500, 400, True))
        self.assertEqual((b["items"], b["key"], b["freed"]), (["pio-cache", "trash"], None, None))
        self.assertEqual((c["key"], c["ok"]), ("app-cache:VS Code", False))
        self.assertEqual((d["est"], d["ok"]), (None, True))       # grow's failure is not docker's

    def test_what_track_writes_is_what_parse_reads(self):
        lines = []
        with mock.patch.object(common, "log", lambda m: lines.append("2026-12-01T10:00:00 " + m)), \
                mock.patch.object(history, "_free", side_effect=[1000, 1500]):
            self.assertEqual(history.track("reflect", "env", 600, "env:/home/x/my env", lambda: True), (True, 500))
        e, = history.parse("\n".join(lines))
        self.assertEqual((e["key"], e["est"], e["freed"]), ("env:/home/x/my env", 600, 500))


class CameBack(unittest.TestCase):
    def test_counts_from_the_last_time_it_was_cleaned(self):
        def e(t, kind, key, ok=True):
            return {"t": t, "kind": kind, "key": key, "items": [key], "est": 1, "freed": 900 * M, "ok": ok}
        day = 86400
        evs = [e(9 * day, "reflect", "app-cache:Spotify", ok=False), e(5 * day, "reflect", "app-cache:Spotify"),
               e(day, "reflect", "app-cache:Spotify"), e(day, "clean", "journal"), e(day, "reflect", "env:/gone")]
        note = reflect.Note("app-cache", "x", 1000 * M, "", key="app-cache:Spotify")
        target = clean.Target("journal", "j", "", 10 * M, [["x"]], "")
        with mock.patch.object(reflect, "all_notes", return_value=[note]), \
                mock.patch.object(clean, "targets", return_value=[target]):
            r, = history.came_back(evs, now=10 * day)
        self.assertEqual((r["key"], r["days"], r["size"], r["per_day"]), ("app-cache:Spotify", 5, 1000 * M, 200 * M))

    def test_a_clean_of_several_targets_counts_for_each(self):
        evs = history.parse("2026-12-09T10:00:00 CLEAN journal,docker est=9\n2026-12-01T10:00:00 CLEAN journal est=9\n")
        target = clean.Target("journal", "j", "", 100 * M, [["x"]], "")
        with mock.patch.object(clean, "targets", return_value=[target]):
            r, = history.came_back(evs, now=evs[0]["t"] + 2 * 86400)
        self.assertEqual((r["days"], r["freed"]), (2, None))

    def test_nothing_cleaned_means_nothing_is_scanned(self):
        with mock.patch.object(reflect, "all_notes", side_effect=AssertionError):
            self.assertEqual(history.came_back([]), [])


class Cli(unittest.TestCase):
    def test_demo_both_languages_and_json(self):
        r = run_cli("--demo", "history")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BACK AGAIN", r.stdout)
        self.assertIn("app-cache:Firefox  40 days after you cleaned it", r.stdout)
        self.assertIn("GERİ GELENLER", run_cli("--demo", "history", lang="tr").stdout)
        self.assertEqual(len(json.loads(run_cli("--demo", "history", "--json").stdout)["events"]), 4)

    def test_reads_both_logs_newest_first(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            a.write_text(LOG)
            b.write_text("2026-12-02T12:00:00 CLEAN dev-caches est=5\n")
            with mock.patch.object(history, "paths", return_value=[a, b, Path(d) / "missing"]):
                self.assertEqual([e["items"][0] for e in history.events()],
                                 ["docker", "app-cache", "dev-caches", "pio-cache", "journal"])
