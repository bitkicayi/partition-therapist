import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from partition_therapist import i18n, reflect
from tests.helpers import cp
from tests.test_reflect import mkfile


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = self.tmp.name


class DuplicateTest(Base):
    def test_copies_are_found_and_the_oldest_is_kept(self):
        a = os.path.join(self.home, "Downloads/film.mkv")
        mkfile(a, 3000)
        b = os.path.join(self.home, "Videos/film (1).mkv")
        os.makedirs(os.path.dirname(b))
        shutil.copy(a, b)
        os.utime(a, (time.time() - 1000, time.time() - 1000))
        # same size, different bytes: not a copy
        mkfile(os.path.join(self.home, "Videos/other.mkv"), 3000)
        # a hard link to the original frees nothing when deleted
        os.link(a, os.path.join(self.home, "Downloads/film-link.mkv"))
        big = []
        with mock.patch.object(reflect, "MIN_DUP", 1000):
            reflect.walk_home(self.home, big=big)
            [n] = reflect._dup_notes(self.home, big)
        self.assertEqual(n.size, 3000)
        self.assertIn("keeps the oldest, ~/Downloads/film.mkv", n.detail)
        self.assertEqual(n.hint, "rm '%s'" % b)

    def test_same_ends_different_middle(self):
        head, tail = os.urandom(1024**2), os.urandom(1024**2)
        paths = []
        for i, mid in enumerate((b"a" * 10, b"b" * 10)):
            p = os.path.join(self.home, f"f{i}")
            with open(p, "wb") as f:
                f.write(head + mid + tail)
            paths.append((p, os.path.getsize(p)))
        self.assertEqual(reflect.duplicates(paths), [])


def acf(appid, name, size, last_played):
    return (f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n'
            f'\t"SizeOnDisk"\t\t"{size}"\n\t"LastPlayed"\t\t"{last_played}"\n}}\n')


class SteamTest(Base):
    def test_idle_big_games_only(self):
        lib = os.path.join(self.home, ".local/share/Steam/steamapps")
        os.makedirs(lib)
        now = int(time.time())
        games = {
            "220": ("Half-Life 2", 6 * 1024**3, now - 400 * 86400),   # idle and big
            "440": ("Team Fortress 2", 30 * 1024**3, now - 3 * 86400),  # played this week
            "570": ("Tiny Game", 200 * 1024**2, now - 900 * 86400),    # too small to care
            "730": ("Backlog Simulator", 2 * 1024**3, 0),               # never played
        }
        for appid, (name, size, last) in games.items():
            with open(os.path.join(lib, f"appmanifest_{appid}.acf"), "w") as f:
                f.write(acf(appid, name, size, last))
        notes = {n.title: n for n in reflect._steam_notes(self.home)}
        self.assertEqual(sorted(notes), ["steam game Backlog Simulator", "steam game Half-Life 2"])
        hl = notes["steam game Half-Life 2"]
        self.assertIn("400 days", hl.detail)
        self.assertEqual(hl.hint, "steam steam://uninstall/220")
        self.assertIn("never played", notes["steam game Backlog Simulator"].detail)


class LogTest(Base):
    def test_big_logs_in_var_log_and_home(self):
        logdir = os.path.join(self.home, "varlog")
        mkfile(os.path.join(logdir, "syslog"), 4096 * 8)
        mkfile(os.path.join(logdir, "journal/x/system.journal"), 4096 * 8)   # clean's job
        mkfile(os.path.join(logdir, "small.log"), 10)
        mkfile(os.path.join(self.home, "robot/serial.log"), 4096 * 8)
        mkfile(os.path.join(self.home, "robot/data.bin"), 4096 * 8)          # not a log
        with mock.patch.object(reflect, "LOG_DIR", logdir), mock.patch.object(reflect, "MIN_LOG", 4096 * 4):
            titles = sorted(n.title for n in reflect._log_notes(self.home))
        self.assertEqual(titles, ["log file ~/robot/serial.log", "log file ~/varlog/syslog"])


DAY = 86400


def stamp(days_ago):
    return time.strftime("%Y-%m-%d %H:%M:%S +0000 UTC", time.localtime(time.time() - days_ago * DAY))


class DockerTest(Base):
    def run(self, result=None):
        with mock.patch.object(reflect, "have", return_value=True):
            return super().run(result)

    def fake(self, images, containers):
        def run(argv, timeout=60, input=None):
            if argv[:3] == ["docker", "image", "ls"]:
                return cp("\n".join("\t".join(i) for i in images) + "\n")
            return cp("\n".join(containers) + "\n")
        return mock.patch.object(reflect, "run", side_effect=run)

    def test_old_unused_images_only(self):
        images = [
            ("aaa", "postgres:13", stamp(400), "374MB"),      # old, unused
            ("bbb", "node:16", stamp(200), "1.1GB"),          # old, unused
            ("ccc", "nginx:latest", stamp(300), "142MB"),     # old but a container uses it
            ("ddd", "myapp:dev", stamp(5), "800MB"),          # unused but new
        ]
        with self.fake(images, ["nginx:latest"]):
            [n] = reflect._docker_notes()
        self.assertEqual(n.title, "2 docker images nothing uses")
        self.assertAlmostEqual(n.size / 1024**2, 374 + 1.1 * 1024, delta=1)
        self.assertIn("400 days old: postgres:13, node:16", n.detail)
        self.assertEqual(n.hint, 'docker image prune -a --filter "until=2160h"')

    def test_docker_not_reachable(self):
        with mock.patch.object(reflect, "run", return_value=cp("", rc=1)):
            self.assertEqual(reflect._docker_notes(), [])


class BothLanguagesTest(Base):
    def test_new_notes_render_in_turkish(self):
        i18n.set_lang("tr")
        lib = os.path.join(self.home, ".steam/steam/steamapps")
        os.makedirs(lib)
        with open(os.path.join(lib, "appmanifest_1.acf"), "w") as f:
            f.write(acf("1", "Oyun", 2 * 1024**3, 0))
        [n] = reflect._steam_notes(self.home)
        self.assertIn("steam oyunu", n.title)
        self.assertIn("hiç oynanmamış", n.detail)


if __name__ == "__main__":
    unittest.main()
