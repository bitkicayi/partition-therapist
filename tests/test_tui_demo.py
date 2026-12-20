"""Drives the curses interface in a pseudo-terminal on the --demo patient."""
import os
import re
import select
import struct
import sys
import time
import unittest

from tests.helpers import ROOT

try:
    import fcntl
    import pty
    import termios
except ImportError:  # pragma: no cover
    pty = None


def drive(keys, lang="en", cols=120, rows=36):
    pid, fd = pty.fork()
    if pid == 0:  # child
        os.environ.update(TERM="xterm-256color", PYTHONPATH=ROOT, PT_LANG=lang)
        os.chdir(ROOT)
        os.execv(sys.executable, [sys.executable, "-m", "partition_therapist", "--demo", "tui"])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    buf = b""

    def pump(t):
        nonlocal buf
        end = time.time() + t
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], 0.05)
            if r:
                try:
                    buf += os.read(fd, 65536)
                except OSError:
                    return

    pump(1.0)
    for k in keys:
        os.write(fd, k)
        pump(0.4)
    pump(0.5)
    _, status = os.waitpid(pid, 0)
    text = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]|\x1b[()][A-Z0-9]|\x1b[=>]", b" ", buf).decode(errors="ignore")
    return status, text


@unittest.skipIf(pty is None, "needs a pty")
class TuiTest(unittest.TestCase):
    def test_walks_every_tab_and_quits(self):
        keys = [b"2", b"\r", b"\x7f", b"3", b"4", b" ", b" ", b"5", b"6", b"\t", b"L", b"q"]
        status, text = drive(keys)
        self.assertEqual(status, 0)
        self.assertNotIn("Traceback", text)
        for word in ("partition-therapist", "Status", "BIGGEST FILES", "WATCH IT", "[x]", "ubuntu-vg",
                     "Reflect", "nostalgia"):
            self.assertIn(word, text)

    def test_status_tab_shows_where_things_are_heading(self):
        status, text = drive([b"q"])
        self.assertEqual(status, 0)
        self.assertIn("↗ 6 days", text)      # the demo / gains 1.1G a day
        self.assertIn("→", text)

    def test_clean_dialog_runs_fake_steps(self):
        # select apt cache, apply, confirm, press Enter after the run, quit
        status, text = drive([b"4", b" ", b"a", b"y", b"\r", b"q"])
        self.assertEqual(status, 0)
        self.assertIn("$ apt-get clean", text)
        self.assertIn("nothing was actually run", text)

    def test_reflect_picks_and_runs_after_asking(self):
        # reflect tab, pick the first note, apply, confirm, Enter after the run, quit
        status, text = drive([b"6", b" ", b"a", b"y", b"\r", b"q"])
        self.assertEqual(status, 0)
        self.assertIn("[x]", text)
        self.assertIn("$ rm /home/deniz/Downloads/ubuntu-24.04-desktop-amd64.iso", text)
        self.assertIn("nothing was actually run", text)
        self.assertIn("Firefox is running", text)     # shown, but not pickable

    def test_total_stays_on_a_short_screen(self):
        for tab, words in ((b"4", "selected: 1 targets"), (b"6", "picked: 1 notes, about 5.7G")):
            status, text = drive([tab, b" ", b"q"], rows=14)
            self.assertEqual(status, 0)
            self.assertIn(words, text)

    def test_last_note_shows_its_details_on_a_short_screen(self):
        status, text = drive([b"6"] + [b"j"] * 12 + [b"q"], rows=14)
        self.assertEqual(status, 0)
        self.assertIn("space picks", text)

    def test_grow_draws_before_and_after(self):
        status, text = drive([b"5", b"q"])
        self.assertEqual(status, 0)
        self.assertIn("█░", text.replace(" ", ""))
        for word in ("now", "after", "462.7G", "unused"):
            self.assertIn(word, text)

    def test_watch_draws_the_diary(self):
        status, text = drive([b"7", b"j", b"q"])
        self.assertEqual(status, 0)
        self.assertNotIn("Traceback", text)
        for word in ("TRENDS", "100%", "30 days ago", "today", "+14 days"):
            self.assertIn(word, text)
        self.assertRegex(text, "[\u2801-\u28ff]{5}")

    def test_usage_shows_what_is_inside(self):
        status, text = drive([b"2", b"q"])
        self.assertEqual(status, 0)
        self.assertIn("├─ lib/", re.sub(" +", " ", text))

    def test_long_dialog_keeps_the_question_on_screen(self):
        status, text = drive([b"6"] + [b" "] * 8 + [b"a", b"y", b"\r", b"q"], rows=14)
        self.assertEqual(status, 0)
        self.assertIn("more lines", text)
        self.assertIn("continue?", text.lower())
        self.assertIn("nothing was actually run", text)

    def test_turkish(self):
        status, text = drive([b"3", b"q"], lang="tr")
        self.assertEqual(status, 0)
        self.assertIn("Sağlık", text)
        self.assertIn("DİKKAT", text)
        self.assertIn("↗ 6 gün", text)


if __name__ == "__main__":
    unittest.main()
