import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cp(stdout="", rc=0):
    return subprocess.CompletedProcess([], rc, stdout, "")


def run_cli(*args, stdin=None, lang="en"):
    env = dict(os.environ, PYTHONPATH=ROOT, NO_COLOR="1", PT_LANG=lang)
    return subprocess.run([sys.executable, "-m", "partition_therapist", *args], input=stdin,
                          capture_output=True, text=True, cwd=ROOT, env=env, timeout=60)
