import json
import os
import tempfile
import time
import unittest
from unittest import mock

from partition_therapist import i18n, reflect


def write(path, data=b"x", age_days=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    t = time.time() - age_days * 86400
    os.utime(path, (t, t))


def age(path, days):
    t = time.time() - days * 86400
    os.utime(path, (t, t))


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()


class Ollama(Base):
    def manifest(self, name, tag, layers, host="registry.ollama.ai", ns="library"):
        m = {"config": {"digest": "c-" + name + tag, "size": 1},
             "layers": [{"digest": d, "size": s} for d, s in layers]}
        write(f"{self.home}/.ollama/models/manifests/{host}/{ns}/{name}/{tag}", json.dumps(m).encode(), 40)

    def notes(self, installed=True):
        with mock.patch.multiple(reflect, MIN_MODEL=100, OLLAMA_DIRS=[".ollama/models"],
                                 have=lambda c: installed):
            return reflect._ollama_notes(self.home)

    def test_one_note_per_model_counting_only_its_own_layers(self):
        self.manifest("llama", "8b", [("shared", 500), ("a", 1000)])
        self.manifest("llama", "8b-chat", [("shared", 500), ("b", 2000)])
        self.manifest("tiny", "latest", [("c", 10)])
        n8, chat = self.notes()
        self.assertEqual(n8.steps, [["ollama", "rm", "llama:8b"]])
        self.assertEqual((n8.size, chat.size), (1001, 2001))
        self.assertIn("40 days ago", n8.detail)

    def test_names_outside_the_library_keep_their_owner(self):
        self.manifest("qwen", "q4", [("a", 1000)], ns="someone")
        self.manifest("m", "v1", [("b", 1000)], host="hf.co", ns="org")
        self.assertEqual(sorted(n.steps[0][2] for n in self.notes()), ["hf.co/org/m:v1", "someone/qwen:q4"])

    def test_without_ollama_or_with_a_broken_manifest_nothing_is_said(self):
        write(f"{self.home}/.ollama/models/manifests/registry.ollama.ai/library/x/y", b"not json")
        self.assertEqual(self.notes(), [])
        self.manifest("llama", "8b", [("a", 1000)])
        self.assertEqual(self.notes(installed=False), [])


class HuggingFace(Base):
    def repo(self, name, days):
        d = f"{self.home}/.cache/huggingface/hub/{name}"
        write(f"{d}/blobs/abc", os.urandom(5000), days)
        age(f"{d}/blobs", days)
        return d

    def test_old_big_repos_only(self):
        old = self.repo("models--org--big", 90)
        self.repo("models--org--fresh", 1)
        self.repo("datasets--org--data", 45)
        with mock.patch.object(reflect, "MIN_MODEL", 100):
            notes = reflect._huggingface_notes(self.home)
        self.assertEqual([n.title for n in notes], ["hugging face dataset org/data", "hugging face model org/big"])
        self.assertEqual(notes[1].steps, [["rm", "-rf", old]])


class Conda(Base):
    def test_env_is_written_down_before_it_goes(self):
        root = f"{self.home}/miniconda3"
        write(f"{root}/bin/conda")
        write(f"{root}/envs/ml/conda-meta/history", os.urandom(5000))
        write(f"{root}/envs/not-an-env/file", os.urandom(5000))
        write(f"{root}/pkgs/numpy.conda", os.urandom(5000))
        with mock.patch.multiple(reflect, MIN_ENV=100, MIN_CACHE=100):
            env, pkgs = reflect._conda_notes(self.home)
        self.assertEqual(env.steps[0].to, f"{self.home}/conda-ml.yml")
        self.assertEqual(env.steps[1], [f"{root}/bin/conda", "env", "remove", "-y", "-p", f"{root}/envs/ml"])
        self.assertEqual(pkgs.steps, [[f"{root}/bin/conda", "clean", "--tarballs", "-y"]])
        self.assertEqual(pkgs.size, 5000)

    def test_a_package_list_never_overwrites_another(self):
        root = f"{self.home}/miniconda3"
        write(f"{root}/bin/conda")
        write(f"{root}/envs/ml/conda-meta/history", os.urandom(5000))
        write(f"{self.home}/.conda/envs/ml/conda-meta/history", os.urandom(5000))
        write(f"{self.home}/conda-ml.yml")
        with mock.patch.multiple(reflect, MIN_ENV=100):
            notes = reflect._conda_notes(self.home)
        self.assertEqual([os.path.basename(n.steps[0].to) for n in notes], ["conda-ml-2.yml", "conda-ml-3.yml"])

    def test_without_conda_it_says_so_and_removes_the_folder(self):
        write(f"{self.home}/.conda/envs/old/conda-meta/history", os.urandom(5000))
        with mock.patch.multiple(reflect, MIN_ENV=100, have=lambda c: False):
            (n,) = reflect._conda_notes(self.home)
        self.assertEqual(n.steps, [["rm", "-rf", f"{self.home}/.conda/envs/old"]])
        self.assertIn("no list can be saved", n.detail)


if __name__ == "__main__":
    unittest.main()
