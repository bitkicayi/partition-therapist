"""Shared helpers: running commands, sizes, logging, executing steps."""
from __future__ import annotations

import datetime as _dt
import json
import os
import pwd
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .i18n import _

# --demo: a made-up server; nothing real is read or executed.
DEMO = False

# Output we parse must not be localized (snap says "devre dışı" in Turkish).
_ENV = dict(os.environ, LC_ALL="C", LANG="C")


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def is_root() -> bool:
    return os.geteuid() == 0


def user_home() -> str:
    """The home of the person behind the keyboard, also under sudo."""
    who = os.environ.get("SUDO_USER")
    if is_root() and who and who != "root":
        try:
            return pwd.getpwnam(who).pw_dir
        except KeyError:
            pass
    return os.path.expanduser("~")


def run(argv: list[str], timeout: int = 60, input: str | None = None) -> subprocess.CompletedProcess:
    """Runs a read-only command; never raises."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, env=_ENV, timeout=timeout, input=input)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(argv, 127, "", str(e))


def run_json(argv: list[str], timeout: int = 60):
    p = run(argv, timeout)
    try:
        return json.loads(p.stdout) if p.stdout.strip() else None
    except json.JSONDecodeError:
        return None


def human(n: float | int | None) -> str:
    if n is None:
        return "?"
    n = float(n)
    for unit in ("B", "K", "M", "G", "T", "P"):
        if abs(n) < 1024 or unit == "P":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}P"


def parse_size(s: str) -> int:
    """Turns '1.2GB', '376.0M', '48.59MB (100%)', '821.7\u00a0MB' into bytes."""
    m = re.match(r"\s*([\d.]+)[^\dA-Za-z]*([kKmMgGtTpP]?)", s)
    if not m:
        return 0
    try:
        n = float(m.group(1))
    except ValueError:
        return 0
    mult = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4, "P": 1024**5}
    return int(n * mult[m.group(2).upper()])


def log_path() -> Path:
    if is_root():
        return Path("/var/log/partition-therapist.log")
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return base / "partition-therapist.log"


def log(msg: str) -> None:
    if DEMO:
        return
    p = log_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(f"{_dt.datetime.now().isoformat(timespec='seconds')} {msg}\n")
    except OSError:
        pass


class Saved(list):
    """A command whose output is kept in a file. Shown (and logged) as `cmd > file`."""

    def __init__(self, argv=(), to: str | None = None, mode: int = 0o600):
        super().__init__(argv)
        self.to = to
        self.mode = mode     # 0600 for backups of disk layouts; a requirements file can be 0644


def show(argv) -> str:
    to = getattr(argv, "to", None)
    return shlex.join(argv) + (f" > {shlex.quote(to)}" if to else "")


def execute(steps: list[list[str]], stream=None) -> bool:
    """Runs modifying commands one by one, visibly, and logs them. Stops at the first failure."""
    stream = stream or sys.stdout
    for argv in steps:
        line = show(argv)
        print(f"\n$ {line}", file=stream, flush=True)
        if DEMO:
            time.sleep(0.2)
            continue
        log(f"RUN {line}")
        try:
            to = getattr(argv, "to", None)
            if to:
                with open(os.open(to, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, getattr(argv, "mode", 0o600)), "w") as f:
                    rc = subprocess.run(list(argv), stdout=f).returncode
            else:
                rc = subprocess.run(argv).returncode
        except FileNotFoundError:
            rc = 127
            print(_("cmd_not_found", cmd=argv[0]), file=stream)
        log(f"EXIT {rc} {line}")
        if rc != 0:
            print(_("step_failed", rc=rc), file=stream)
            return False
    if DEMO:
        print("\n" + _("demo_ran"), file=stream)
    return True


def du_bytes(path: str, pattern_filter=None) -> int:
    """Disk space taken by files under a directory (symlinks are not followed)."""
    total = 0
    for root, _dirs, files in os.walk(path, onerror=lambda e: None):
        for name in files:
            if pattern_filter and not pattern_filter(name):
                continue
            try:
                st = os.lstat(os.path.join(root, name))
                total += st.st_blocks * 512
            except OSError:
                pass
    return total
