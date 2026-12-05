import pathlib
import re
import string
import unittest

from partition_therapist import i18n

PKG = pathlib.Path(i18n.__file__).parent


def fields(s):
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


class CatalogTest(unittest.TestCase):
    def test_every_message_has_both_languages_with_same_placeholders(self):
        for key, (en, tr) in i18n.MSG.items():
            self.assertTrue(en and tr, key)
            self.assertEqual(fields(en), fields(tr), key)

    def test_every_key_used_in_code_exists(self):
        used = set()
        for f in PKG.glob("*.py"):
            used |= set(re.findall(r'\b_\("([a-z_]+)"', f.read_text()))
        used |= {m for m in re.findall(r'"((?:tab|help)_[a-z]+)"', (PKG / "tui.py").read_text())}
        missing = used - set(i18n.MSG)
        self.assertFalse(missing, missing)

    def test_detect(self):
        self.assertEqual(i18n.detect({"LANG": "tr_TR.UTF-8"}), "tr")
        self.assertEqual(i18n.detect({"LANG": "en_US.UTF-8"}), "en")
        self.assertEqual(i18n.detect({"LC_ALL": "C", "LANG": "tr_TR.UTF-8"}), "en")
        self.assertEqual(i18n.detect({"PT_LANG": "tr", "LC_ALL": "C"}), "tr")
        self.assertEqual(i18n.detect({}), "en")

    def test_switching(self):
        i18n.set_lang("tr")
        self.assertEqual(i18n._("tab_clean"), "Temizlik")
        i18n.set_lang("en")
        self.assertEqual(i18n._("tab_clean"), "Clean")


if __name__ == "__main__":
    unittest.main()
