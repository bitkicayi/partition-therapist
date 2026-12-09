import os
import tempfile
import time
import unittest
from unittest import mock

from partition_therapist import i18n, reflect


def write(path, data, age_days=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    t = time.time() - age_days * 86400
    os.utime(path, (t, t))


class DownloadCopies(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.dl = f"{self.home}/Downloads"

    def tearDown(self):
        self.tmp.cleanup()

    def notes(self, **limits):
        with mock.patch.multiple(reflect, **{"MIN_DL_COPIES": 1, **limits}):
            return reflect._download_copy_notes(self.home)

    def test_keeps_the_one_without_a_number_even_if_younger(self):
        a = os.urandom(3000)
        write(f"{self.dl}/report (1).pdf", a, age_days=9)
        write(f"{self.dl}/report.pdf", a, age_days=2)
        write(f"{self.dl}/report(2).pdf", a, age_days=1)
        write(f"{self.dl}/other.pdf", os.urandom(3000))
        (n,) = self.notes()
        self.assertEqual(n.kind, "download-copies")
        self.assertEqual(n.steps, [["rm", f"{self.dl}/report (1).pdf", f"{self.dl}/report(2).pdf"]])
        self.assertEqual(n.size, 6000)
        self.assertIn("2 files downloaded more than once", n.title)
        self.assertIn("the original of each of the 1 stays", n.detail)

    def test_same_name_pattern_different_content_is_not_a_copy(self):
        write(f"{self.dl}/scan.jpg", os.urandom(2000))
        write(f"{self.dl}/scan (1).jpg", os.urandom(2000))
        self.assertEqual(self.notes(), [])

    def test_same_content_different_names_is_a_copy(self):
        a = os.urandom(2000)
        write(f"{self.dl}/ders-notu.pdf", a, age_days=5)
        write(f"{self.dl}/Ders Notu Final.pdf", a, age_days=1)
        (n,) = self.notes()
        self.assertEqual(n.steps, [["rm", f"{self.dl}/Ders Notu Final.pdf"]])

    def test_small_total_is_not_mentioned(self):
        a = os.urandom(2000)
        write(f"{self.dl}/x.pdf", a)
        write(f"{self.dl}/x (1).pdf", a)
        self.assertEqual(self.notes(MIN_DL_COPIES=10 * 1024**2), [])

    def test_big_copies_are_left_to_the_duplicates_note(self):
        a = os.urandom(3000)
        write(f"{self.dl}/big.iso", a)
        write(f"{self.dl}/big (1).iso", a)
        self.assertEqual(self.notes(MIN_DUP=1000), [])

    def test_subfolders_and_empty_files_are_ignored(self):
        a = os.urandom(2000)
        write(f"{self.dl}/x.pdf", a)
        write(f"{self.dl}/old/x.pdf", a)
        write(f"{self.dl}/empty", b"")
        write(f"{self.dl}/empty (1)", b"")
        self.assertEqual(self.notes(), [])

    def test_no_downloads_folder(self):
        self.assertEqual(self.notes(), [])


class Forgotten(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.dl = f"{self.home}/Downloads"

    def tearDown(self):
        self.tmp.cleanup()

    def notes(self, gio=True, **limits):
        with mock.patch.multiple(reflect, **{"MIN_FORGOTTEN": 1, **limits}), \
             mock.patch.object(reflect, "have", return_value=gio):
            return reflect._forgotten_download_notes(self.home)

    def test_year_old_files_go_to_the_trash_together(self):
        write(f"{self.dl}/syllabus-2024.pdf", os.urandom(5000), age_days=500)
        write(f"{self.dl}/cv-old.docx", os.urandom(5000), age_days=400)
        write(f"{self.dl}/today.pdf", os.urandom(5000), age_days=3)
        (n,) = self.notes()
        self.assertEqual(n.kind, "forgotten-downloads")
        self.assertEqual(n.steps[0][:2], ["gio", "trash"])
        self.assertEqual(sorted(n.steps[0][2:]), [f"{self.dl}/cv-old.docx", f"{self.dl}/syllabus-2024.pdf"])
        self.assertIn("2 downloads untouched for a year", n.title)
        self.assertIn("syllabus-2024.pdf, 500 days", n.detail)
        self.assertIn("change your mind", n.detail)

    def test_opened_recently_is_not_forgotten(self):
        p = f"{self.dl}/still-reading.pdf"
        write(p, os.urandom(5000), age_days=600)
        os.utime(p, (time.time() - 86400, time.time() - 600 * 86400))   # read yesterday
        self.assertEqual(self.notes(), [])

    def test_without_gio_it_says_rm_is_for_good(self):
        write(f"{self.dl}/a.pdf", os.urandom(5000), age_days=500)
        (n,) = self.notes(gio=False)
        self.assertEqual(n.steps[0][0], "rm")
        self.assertIn("for good", n.detail)

    def test_big_ones_and_copies_have_their_own_notes(self):
        a = os.urandom(5000)
        write(f"{self.dl}/x.pdf", a, age_days=500)
        write(f"{self.dl}/x (1).pdf", a, age_days=500)      # a copy: the copies note has it
        write(f"{self.dl}/huge.iso", os.urandom(40000), age_days=500)
        with mock.patch.object(reflect, "MIN_DOWNLOAD", 30000):   # sizes are in disk blocks
            (n,) = self.notes()
        self.assertEqual(n.steps[0][2:], [f"{self.dl}/x.pdf"])

    def test_small_total_is_not_mentioned(self):
        write(f"{self.dl}/a.pdf", os.urandom(5000), age_days=500)
        self.assertEqual(self.notes(MIN_FORGOTTEN=50 * 1024**2), [])


class Turkish(unittest.TestCase):
    def test_messages_exist_in_turkish(self):
        i18n.set_lang("tr")
        try:
            self.assertIn("indirilmiş", i18n._("r_dl_copies", n=3))
            self.assertIn("çöpe", i18n._("r_forgotten_trash"))
        finally:
            i18n.set_lang("en")


class Quietly(unittest.TestCase):
    def test_hashing_does_not_touch_the_access_time(self):
        with tempfile.TemporaryDirectory() as d:
            p = f"{d}/old.pdf"
            write(p, os.urandom(5000), age_days=500)
            before = os.stat(p).st_atime
            reflect._hash(p)
            reflect._hash(p, head_only=True)
            self.assertEqual(os.stat(p).st_atime, before)
