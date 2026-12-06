"""Cleanup targets. Each one shows its estimated gain and the exact commands
first; nothing is deleted without consent."""
from __future__ import annotations

import glob
import json
import os
import re
from dataclasses import asdict, dataclass, field

from .common import du_bytes, have, human, parse_size, run, user_home
from .i18n import _

JOURNAL_KEEP = "200M"
SNAP_DIR = "/var/lib/snapd/snaps"
SNAP_ROOT = "/snap"          # tests point these at fake trees

# caches package managers rebuild on their own; paths relative to the home directory
DEV_CACHES = [".cache/pip", ".cache/uv", ".npm/_cacache", ".cache/yarn", ".cache/go-build",
              ".gradle/caches", ".cargo/registry/cache"]
_KVER = re.compile(r"(\d+\.\d+\.\d+-\d+)")


@dataclass
class Target:
    id: str
    name: str
    desc: str
    size: int | None = 0          # estimated bytes freed
    steps: list[list[str]] = field(default_factory=list)
    note: str = ""
    available: bool = True
    needs_root: bool = True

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


def _snap_meta(name: str) -> dict | None:
    try:
        with open(f"{SNAP_ROOT}/{name}/current/meta/snap.yaml") as f:
            text = f.read()
    except OSError:
        return None
    typ = re.search(r"^type:\s*(\S+)", text, re.M)
    base = re.search(r"^base:\s*(\S+)", text, re.M)
    return {"type": typ.group(1) if typ else "app", "base": base.group(1) if base else None,
            "has_apps": bool(re.search(r"^apps:", text, re.M))}


def unused_snaps() -> tuple[list[str], list[str]]:
    """(content providers nobody is connected to, bases nobody is built on).

    A provider is a snap with no apps of its own (gnome-*, mesa-*, themes): it exists only
    to be plugged into. Snaps with apps are never candidates, whatever their connections.
    """
    names = [ln.split()[0] for ln in run(["snap", "list"]).stdout.splitlines()[1:] if ln.strip()]
    meta = {n: m for n in names if (m := _snap_meta(n))}
    used = set()
    for ln in run(["snap", "connections"]).stdout.splitlines()[1:]:
        cols = ln.split()
        if len(cols) >= 3 and cols[0].startswith("content") and cols[2] != "-":
            plug, slot = cols[1].split(":")[0], cols[2].split(":")[0]
            if plug != slot:
                used.add(slot)
    providers = sorted(n for n, m in meta.items()
                       if m["type"] == "app" and not m["has_apps"] and n not in used)
    still_based = {m["base"] for n, m in meta.items() if n not in providers and m["base"]}
    bases = sorted(n for n, m in meta.items()
                   if m["type"] == "base" and n not in still_based and n != "core")
    return providers, bases


def _snap_unused() -> Target:
    if not have("snap"):
        return Target("snap-unused", _("t_snap_unused"), "", 0, available=False, note=_("n_no_snap"))
    providers, bases = unused_snaps()
    size = sum(os.path.getsize(f) for n in providers + bases for f in glob.glob(f"{SNAP_DIR}/{n}_*.snap"))
    steps = [["snap", "remove", "--purge", *grp] for grp in (providers, bases) if grp]
    return Target("snap-unused", _("t_snap_unused"), _("d_snap_unused"), size, steps,
                  _("n_snaps", n=len(providers) + len(bases)))


_FLATPAK_ROW = re.compile(r"^\s*\d+\.\s+(?:\[.\]\s+)?(\S+)\s+(\S+)\s+r\s*$", re.M)


def _flatpak_unused() -> Target:
    if not have("flatpak"):
        return Target("flatpak-unused", _("t_flatpak_unused"), "", 0, available=False, note=_("n_no_flatpak"))
    # flatpak has no dry run: it lists what it would remove, then we say no.
    out = run(["flatpak", "uninstall", "--unused", "--system"], input="n\n").stdout
    refs = _FLATPAK_ROW.findall(out)
    sizes = {}
    for ln in run(["flatpak", "list", "--system", "--columns=application,branch,size"]).stdout.splitlines():
        cols = ln.split("\t")
        if len(cols) == 3:
            sizes[(cols[0], cols[1])] = parse_size(cols[2])
    size = sum(sizes.get(r, 0) for r in refs)
    return Target("flatpak-unused", _("t_flatpak_unused"), _("d_flatpak_unused"), size,
                  [["flatpak", "uninstall", "--unused", "--system", "-y", "--noninteractive"]] if refs else [],
                  _("n_runtimes", n=len(refs)))


def orphan_headers(running: str | None = None) -> tuple[list[str], int]:
    """Kernel header packages whose kernel is gone (and isn't the running one)."""
    q = run(["dpkg-query", "-W", "-f", "${Package}\t${Status}\t${Installed-Size}\n",
             "linux-image-*", "linux-headers-*", "linux-hwe-*"])
    rows = [ln.split("\t") for ln in q.stdout.splitlines()]
    rows = [r for r in rows if len(r) == 3 and r[1].endswith(" installed")]
    running = running or os.uname().release
    keep = {m.group(1) for r in rows if r[0].startswith("linux-image-") and (m := _KVER.search(r[0]))}
    if m := _KVER.search(running):
        keep.add(m.group(1))
    out, size = [], 0
    for pkg, _status, kib in rows:
        m = _KVER.search(pkg)
        if "headers" in pkg and m and m.group(1) not in keep:
            out.append(pkg)
            size += int(kib or 0) * 1024
    return sorted(out), size


def _orphan_headers() -> Target:
    pkgs, size = orphan_headers()
    return Target("orphan-headers", _("t_orphan_headers"), _("d_orphan_headers"), size,
                  [["apt-get", "-y", "purge", *pkgs]] if pkgs else [], _("n_packages", n=len(pkgs)))


def _dev_caches() -> Target:
    home = user_home()
    found = [(p, du_bytes(p)) for p in (os.path.join(home, c) for c in DEV_CACHES) if os.path.isdir(p)]
    found = [(p, b) for p, b in found if b >= 1024**2]  # an empty cache is not a target
    # explicit absolute paths only; --one-file-system so a symlinked mount can't drag anything else in
    return Target("dev-caches", _("t_dev_caches"), _("d_dev_caches"), sum(b for _p, b in found),
                  [["rm", "-rf", "--one-file-system", p] for p, _b in found],
                  ", ".join(os.path.relpath(p, home) for p, _b in found), needs_root=False)


COLLECTORS = [_apt_cache, _autoremove, _journal, _snaps, _snap_unused, _flatpak_unused, _orphan_headers,
              _docker, _crash, _rotated_logs, _dev_caches]
# the same, by name, without asking the system anything (shell completion, man page)
TARGET_IDS = ["apt-cache", "autoremove", "journal", "snap", "snap-unused", "flatpak-unused", "orphan-headers",
              "docker", "crash", "oldlogs", "dev-caches"]


def targets() -> list[Target]:
    out = []
    for fn in COLLECTORS:
        try:
            out.append(fn())
        except Exception as e:  # one broken target must not take the others down
            name = fn.__name__.strip("_")
            out.append(Target(name, name, "", None, available=False, note=_("n_error", e=e)))
    return out
