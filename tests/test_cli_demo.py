"""End-to-end through the real command line, on the --demo patient (nothing real runs)."""
import json
import unittest

from tests.helpers import run_cli


class DemoCliTest(unittest.TestCase):
    def test_status_both_languages(self):
        en = run_cli("--demo", "status")
        self.assertEqual(en.returncode, 1, en.stderr)  # /srv/backup is out of inodes: critical
        self.assertIn("FILESYSTEMS", en.stdout)
        self.assertIn("99.1% of inodes used", en.stdout)
        tr = run_cli("status", "--demo", lang="tr")
        self.assertIn("DOSYA SİSTEMLERİ", tr.stdout)
        self.assertIn("inode kullanımı %99.1", tr.stdout)

    def test_lang_flag_beats_environment(self):
        r = run_cli("--lang", "en", "--demo", "health", lang="tr")
        self.assertIn("WATCH IT", r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_json_is_valid_and_untranslated_keys(self):
        for cmd in ("status", "usage", "health", "clean", "grow", "reflect"):
            r = run_cli("--demo", cmd, "--json", lang="tr")
            self.assertEqual(r.stderr, "", cmd)
            json.loads(r.stdout)
        ids = [t["id"] for t in json.loads(run_cli("--demo", "clean", "--json").stdout)]
        self.assertIn("snap", ids)

    def test_usage_defaults_to_root_in_demo(self):
        r = run_cli("--demo", "usage", "-n", "3")
        self.assertIn("var/", r.stdout)
        self.assertIn("BIGGEST FILES", r.stdout)

    def test_clean_preview_does_not_apply(self):
        r = run_cli("--demo", "clean", "-v")
        self.assertIn("preview only", r.stdout)
        self.assertNotIn("(demo)", r.stdout)
        # shown commands must survive copy-paste into a shell
        self.assertIn("-name '*.crash'", r.stdout)

    def test_clean_apply_asks_per_target(self):
        r = run_cli("--demo", "clean", "--apply", "journal", "snap", stdin="y\nn\n")
        self.assertIn("$ journalctl --vacuum-size=200M", r.stdout)
        self.assertNotIn("$ snap remove", r.stdout)
        self.assertIn("nothing was actually run", r.stdout)

    def test_clean_unknown_target(self):
        r = run_cli("--demo", "clean", "--apply", "feelings")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown target: feelings", r.stdout)

    def test_grow_requires_typing_the_device(self):
        wrong = run_cli("--demo", "grow", "--apply", "1", stdin="yes\n")
        self.assertEqual(wrong.returncode, 1)
        self.assertNotIn("$ lvextend -r", wrong.stdout.split("cancelled")[0].split("type the device")[1])
        right = run_cli("--demo", "grow", "--apply", "1", stdin="ubuntu-vg/ubuntu-lv\n")
        self.assertEqual(right.returncode, 0)
        self.assertIn("nothing was actually run", right.stdout)

    def test_grow_bad_number(self):
        self.assertEqual(run_cli("--demo", "grow", "--apply", "9").returncode, 2)

    def test_reflect_never_runs_anything(self):
        r = run_cli("--demo", "reflect")
        self.assertEqual(r.returncode, 0)
        self.assertIn("SESSION NOTES", r.stdout)
        self.assertIn("nostalgia", r.stdout)
        self.assertNotIn("nothing was actually run", r.stdout)
        self.assertIn("SEANS NOTLARI", run_cli("--demo", "reflect", lang="tr").stdout)

    def test_new_targets_in_demo(self):
        ids = [t["id"] for t in json.loads(run_cli("--demo", "clean", "--json").stdout)]
        for t in ("snap-unused", "flatpak-unused", "orphan-headers", "dev-caches"):
            self.assertIn(t, ids)

    def test_help_is_translated(self):
        self.assertIn("yargılamaz", run_cli("--help", lang="tr").stdout)
        self.assertIn("it listens", run_cli("--lang", "en", "--help", lang="tr").stdout)


if __name__ == "__main__":
    unittest.main()
