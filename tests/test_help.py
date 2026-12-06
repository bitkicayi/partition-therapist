import unittest

from tests.helpers import run_cli


class HelpTest(unittest.TestCase):
    def test_help_command_matches_dash_dash_help(self):
        self.assertEqual(run_cli("help").stdout, run_cli("--help").stdout)

    def test_examples_and_the_last_word(self):
        out = run_cli("help").stdout
        self.assertIn("examples:", out)
        self.assertIn("sudo therapist clean --apply", out)
        self.assertIn("won't text your ex", out)
        self.assertNotIn("\n  COMMAND\n", out)

    def test_one_command_up_close(self):
        r = run_cli("help", "grow")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--apply N", r.stdout)
        self.assertEqual(r.stdout, run_cli("grow", "--help").stdout)

    def test_unknown_command(self):
        r = run_cli("help", "therapy")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no such session: therapy", r.stdout)

    def test_the_ex(self):
        for word, lang, needle in (("ex", "en", "different kind of therapist"), ("eski", "tr", "başka bir terapist")):
            r = run_cli("help", word, lang=lang)
            self.assertEqual(r.returncode, 0)
            self.assertIn(needle, r.stdout)

    def test_turkish_all_the_way_down(self):
        out = run_cli("--help", lang="tr").stdout
        for en in ("usage:", "options:", "positional arguments", "show this help message", "examples:"):
            self.assertNotIn(en, out)
        for tr in ("kullanım:", "seçenekler:", "komutlar:", "örnekler:", "mesaj atmaz"):
            self.assertIn(tr, out)

    def test_turkish_errors(self):
        r = run_cli("statsu", lang="tr")
        self.assertEqual(r.returncode, 2)
        self.assertIn("hata: KOMUT: geçersiz seçim: 'statsu'", r.stderr)
        self.assertNotIn("argument", r.stderr)
        r = run_cli("grow", "--apply", "bir", lang="tr")
        self.assertIn("hata:", r.stderr)

    def test_english_errors_stay_english(self):
        r = run_cli("statsu")
        self.assertIn("error: argument COMMAND: invalid choice", r.stderr)


if __name__ == "__main__":
    unittest.main()
