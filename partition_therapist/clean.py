"""Cleanup targets. Each one shows its estimated gain and the exact commands
first; nothing is deleted without consent."""
from __future__ import annotations

import glob
import json
import os
import re
from dataclasses import asdict, dataclass, field

from .common import du_bytes, have, human, parse_size, run
from .i18n import _

JOURNAL_KEEP = "200M"
SNAP_DIR = "/var/lib/snapd/snaps"


@dataclass
class Target:
    id: str
    name: str
    desc: str
    size: int | None = 0          # estimated bytes freed
    steps: list[list[str]] = field(default_factory=list)
    note: str = ""
    available: bool = True

    def to_dict(self):
        return asdict(self)


def _apt_cache() -> Target:
    size = du_bytes("/var/cache/apt/archives", lambda n: n.endswith(".deb"))
    return Target("apt-cache", _("t_apt_cache"), _("d_apt_cache"), size, [["apt-get", "clean"]] if size else [])


def _autoremove() -> Target:
    p = run(["apt-get", "-s", "autoremove"])
    pkgs = re.findall(r"^Remv (\S+)", p.stdout, re.M)
    size = 0
    if pkgs:
        q = run(["dpkg-query", "-W", "-f", "${Installed-Size}\n", *pkgs])
        size = sum(int(x) for x in q.stdout.split() if x.isdigit()) * 1024
    kernels = [x for x in pkgs if x.startswith("linux-")]
    note = _("n_packages", n=len(pkgs)) + (_("n_kernels", n=len(kernels)) if kernels else "")
    return Target("autoremove", _("t_autoremove"), _("d_autoremove"), size,
                  [["apt-get", "-y", "autoremove", "--purge"]] if pkgs else [], note)


def _journal() -> Target:
    p = run(["journalctl", "--disk-usage"])
    m = re.search(r"take up ([\d.]+\s*[KMGT]?)", p.stdout)
    usage = parse_size(m.group(1)) if m else 0
    gain = max(0, usage - parse_size(JOURNAL_KEEP))
    return Target("journal", _("t_journal"), _("d_journal", keep=JOURNAL_KEEP, now=human(usage)), gain,
                  [["journalctl", f"--vacuum-size={JOURNAL_KEEP}"]] if gain else [],
                  "" if m else _("n_journal_unknown"))


def _snaps() -> Target:
    if not have("snap"):
        return Target("snap", _("t_snap"), "", 0, available=False, note=_("n_no_snap"))
    p = run(["snap", "list", "--all"])
    steps, size = [], 0
    for line in p.stdout.splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 6 and "disabled" in cols[-1].split(","):
            name, rev = cols[0], cols[2]
            try:
                size += os.path.getsize(f"{SNAP_DIR}/{name}_{rev}.snap")
            except OSError:
                pass
            steps.append(["snap", "remove", name, f"--revision={rev}"])
    return Target("snap", _("t_snap"), _("d_snap"), size, steps, _("n_revisions", n=len(steps)))


def _docker() -> Target:
    if not have("docker"):
        return Target("docker", _("t_docker"), "", 0, available=False, note=_("n_no_docker"))
    p = run(["docker", "system", "df", "--format", "{{json .}}"])
    if p.returncode != 0:
        return Target("docker", _("t_docker"), "", None, available=False, note=_("n_docker_denied"))
    size = 0
    for line in p.stdout.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        # volumes are never touched; of the images only the dangling ones go.
        if row.get("Type") in ("Containers", "Build Cache"):
            size += parse_size(row.get("Reclaimable", "0"))
    d = run(["docker", "images", "-f", "dangling=true", "--format", "{{.Size}}"])
    size += sum(parse_size(s) for s in d.stdout.split())
    return Target("docker", _("t_docker"), _("d_docker"), size,
                  [["docker", "system", "prune", "-f"]] if size else [], _("n_estimate"))


def _crash() -> Target:
    files = glob.glob("/var/crash/*.crash")
    size = sum(os.lstat(f).st_blocks * 512 for f in files if os.path.exists(f))
    return Target("crash", _("t_crash"), _("d_crash"), size,
                  [["find", "/var/crash", "-maxdepth", "1", "-type", "f", "-name", "*.crash", "-delete"]]
                  if files else [], _("n_file" if len(files) == 1 else "n_files", n=len(files)))


_ROTATED = re.compile(r"\.(\d+|gz|xz|bz2|old)$")


def _rotated_logs() -> Target:
    size = du_bytes("/var/log", lambda n: bool(_ROTATED.search(n)))
    return Target("oldlogs", _("t_oldlogs"), _("d_oldlogs"), size,
                  [["find", "/var/log", "-type", "f", "-regextype", "posix-extended",
                    "-regex", r".*\.([0-9]+|gz|xz|bz2|old)$", "-delete"]] if size else [])


COLLECTORS = [_apt_cache, _autoremove, _journal, _snaps, _docker, _crash, _rotated_logs]


def targets() -> list[Target]:
    out = []
    for fn in COLLECTORS:
        try:
            out.append(fn())
        except Exception as e:  # one broken target must not take the others down
            name = fn.__name__.strip("_")
            out.append(Target(name, name, "", None, available=False, note=_("n_error", e=e)))
    return out
