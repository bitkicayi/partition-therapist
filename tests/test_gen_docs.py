import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from partition_therapist import clean, i18n
from tests.helpers import ROOT

sys.path.insert(0, os.path.join(ROOT, "packaging"))
import gen_docs  # noqa: E402

COMMANDS = ["status", "usage", "health", "clean", "grow", "reflect", "watch", "tui", "help"]


class ManTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang("en")

    def test_every_command_and_target_is_in_both_pages(self):
        for lang in i18n.LANGS:
            page = gen_docs.man(lang)
            for c in COMMANDS:
                self.assertIn(f"\\fB{c}\\fR", page, (lang, c))
            for t in clean.TARGET_IDS:
                self.assertIn(f"\\fB{t.replace('-', chr(92) + '-')}\\fR", page, (lang, t))
            self.assertNotIn("\\fBhelp ex", page)   # some things you find on your own

    def test_the_date_can_be_pinned(self):
        os.environ["SOURCE_DATE_EPOCH"] = "0"
        try:
            self.assertIn('"1970-01-01"', gen_docs.man("en"))
        finally:
            del os.environ["SOURCE_DATE_EPOCH"]

    @unittest.skipUnless(shutil.which("groff"), "groff is not here")
    def test_groff_has_nothing_to_say(self):
        for lang in i18n.LANGS:
            r = subprocess.run(["groff", "-k", "-man", "-ww", "-z"], input=gen_docs.man(lang).encode(),
                               capture_output=True)
            self.assertEqual((r.returncode, r.stderr.decode()), (0, ""), lang)


class TargetIdsTest(unittest.TestCase):
    def test_the_list_matches_the_code(self):
        with open(os.path.join(ROOT, "partition_therapist", "clean.py")) as f:
            ids = set(re.findall(r'Target\("([a-z-]+)"', f.read()))
        self.assertEqual(ids, set(clean.TARGET_IDS))


@unittest.skipUnless(shutil.which("bash"), "no bash")
class CompletionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.script = os.path.join(cls.tmp.name, "pt.bash")
        with open(cls.script, "w") as f:
            f.write(gen_docs.completion())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def complete(self, *words):
        probe = ('source "$1"; shift; COMP_WORDS=("$@"); COMP_CWORD=$((${#COMP_WORDS[@]}-1)); '
                 'COMPREPLY=(); _partition_therapist; printf "%s\\n" "${COMPREPLY[@]}"')
        r = subprocess.run(["bash", "-c", probe, "-", self.script, "therapist", *words],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.stderr, "")
        return [w for w in r.stdout.splitlines() if w]

    def test_commands_and_targets(self):
        self.assertEqual(self.complete("cl"), ["clean"])
        self.assertEqual(self.complete("--lang", "tr", "gr"), ["grow"])
        self.assertEqual(self.complete("--lang", ""), ["en", "tr"])
        self.assertEqual(self.complete("clean", "--apply", "sn"), ["snap", "snap-unused"])
        self.assertEqual(self.complete("help", "w"), ["watch"])
        self.assertEqual(self.complete("watch", "--r"), ["--record"])

    def test_numbers_are_left_alone(self):
        self.assertEqual(self.complete("grow", "--apply", ""), [])
        self.assertEqual(self.complete("watch", "--days", ""), [])
        self.assertEqual(self.complete("usage", "-n", ""), [])

    def test_prom_completes_files(self):
        self.assertEqual(self.complete("watch", "--prom", "READ"), ["README.md"])

    def test_usage_completes_directories(self):
        self.assertEqual(sorted(self.complete("usage", "pa")), ["packaging", "partition_therapist"])


def _filter(words, cur):
    return sorted(w for w in words if w.startswith(cur))


@unittest.skipUnless(shutil.which("zsh"), "no zsh")
class ZshTest(unittest.TestCase):
    """zsh's own machinery needs a terminal; its helpers are stubbed and the logic is run for real."""
    STUBS = (r'_describe() { local n=${@[-1]}; print -l -- ${${(P)n}%%:*} }; '
             r'compadd() { while [[ $1 == -* && $1 != -- ]]; do shift; done; [[ $1 == -- ]] && shift; '
             r'print -l -- "$@" }; _files() { print -- "_files $*" }; ')

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.script = os.path.join(cls.tmp.name, "_partition-therapist")
        with open(cls.script, "w") as f:
            f.write(gen_docs.zsh_completion())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def complete(self, *words):
        cur = words[-1]
        probe = self.STUBS + 'words=(therapist "${@:2}"); CURRENT=${#words}; PREFIX=$words[-1]; source "$1"'
        r = subprocess.run(["zsh", "-f", "-c", probe, "-", self.script, *words], capture_output=True, text=True)
        self.assertEqual(r.stderr, "")
        return _filter(r.stdout.split(), cur) if not r.stdout.startswith("_files") else r.stdout.split()

    def test_syntax(self):
        self.assertEqual(subprocess.run(["zsh", "-n", self.script]).returncode, 0)

    def test_commands_targets_and_numbers(self):
        self.assertEqual(self.complete("cl"), ["clean"])
        self.assertEqual(self.complete("--lang", ""), ["en", "tr"])
        self.assertEqual(self.complete("--lang", "tr", "gr"), ["grow"])
        self.assertEqual(self.complete("clean", "sn"), ["snap", "snap-unused"])
        self.assertEqual(self.complete("watch", "--r"), ["--record"])
        self.assertEqual(self.complete("watch", "--days", ""), [])
        self.assertEqual(self.complete("watch", "--prom", ""), ["_files"])
        self.assertEqual(self.complete("usage", ""), ["_files", "-/"])


@unittest.skipUnless(shutil.which("fish"), "no fish")
class FishTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.script = os.path.join(cls.tmp.name, "partition-therapist.fish")
        with open(cls.script, "w") as f:
            f.write(gen_docs.fish_completion())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def complete(self, line):
        r = subprocess.run(["fish", "--no-config", "-c", 'source $argv[1]; complete -C"$argv[2]"', self.script, line],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.stderr, "")
        return sorted(ln.split("\t")[0] for ln in r.stdout.splitlines() if ln)

    def test_syntax(self):
        self.assertEqual(subprocess.run(["fish", "--no-execute", self.script]).returncode, 0)

    def test_both_names_and_the_usual_suspects(self):
        self.assertEqual(self.complete("therapist cl"), ["clean"])
        self.assertEqual(self.complete("partition-therapist cl"), ["clean"])
        self.assertEqual(self.complete("therapist --lang "), ["en", "tr"])
        self.assertEqual(self.complete("therapist clean sn"), ["snap", "snap-unused"])
        self.assertEqual(self.complete("therapist watch --r"), ["--record"])
        self.assertEqual(self.complete("therapist watch --prom READ"), ["README.md"])


if __name__ == "__main__":
    unittest.main()
