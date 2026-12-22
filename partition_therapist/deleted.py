"""Files that were deleted but are still open (read-only).

Their space stays taken until the process lets go: `df` counts it, `du` can't see it,
and that is the usual reason the two disagree. Everything here is read from /proc.
Without root only your own processes can be looked into.
"""
from __future__ import annotations

import os
import re
import stat

from .common import human
from .i18n import _

PROC = "/proc"                 # tests point this elsewhere
MIN_SHOW = 50 * 1024**2        # smaller ones aren't worth a line
MIN_WARN = 500 * 1024**2       # this much on one filesystem is worth a warning
SHOW = 8


def _read(path: str) -> str:
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _unit(pid: str) -> str:
    """The systemd service a process belongs to, if it belongs to one."""
    m = re.search(r"/system\.slice/(?:[^/\n]+\.slice/)?([^/\n]+\.service)", _read(f"{PROC}/{pid}/cgroup"))
    return m.group(1) if m else ""


def find(fss: list[dict], min_size: int = MIN_SHOW) -> list[dict]:
    """[{path, size, mount, procs: [{pid, name, unit}]}], biggest first."""
    mounts = {}
    for f in fss:
        try:
            mounts[os.stat(f["target"]).st_dev] = f["target"]
        except OSError:
            continue
    found: dict[tuple[int, int], dict] = {}
    try:
        pids = [p for p in os.listdir(PROC) if p.isdigit()]
    except OSError:
        return []
    for pid in sorted(pids, key=int):
        fd_dir = f"{PROC}/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:          # not ours, or already gone
            continue
        for fd in fds:
            link = f"{fd_dir}/{fd}"
            try:
                target = os.readlink(link)
                if not target.endswith(" (deleted)"):
                    continue
                st = os.stat(link)
            except OSError:
                continue
            size = st.st_blocks * 512
            # nlink 0: really gone. memfd and tmpfs files are not on any filesystem we report
            if st.st_nlink or not stat.S_ISREG(st.st_mode) or size < min_size or st.st_dev not in mounts:
                continue
            item = found.setdefault((st.st_dev, st.st_ino), {
                "path": target[:-len(" (deleted)")], "size": size, "mount": mounts[st.st_dev], "procs": []})
            if pid not in [str(p["pid"]) for p in item["procs"]]:
                item["procs"].append({"pid": int(pid), "name": _read(f"{PROC}/{pid}/comm").strip() or "?",
                                      "unit": _unit(pid)})
    return sorted(found.values(), key=lambda x: (-x["size"], x["path"]))


def holders(item: dict) -> str:
    """'nginx (pid 812), and 2 more'"""
    p = item["procs"][0]
    more = len(item["procs"]) - 1
    return f"{p['name']} (pid {p['pid']})" + (_("del_more", n=more) if more else "")


def hint(item: dict) -> str:
    """How to make the process let go."""
    unit = next((p["unit"] for p in item["procs"] if p["unit"]), "")
    if unit:
        return _("del_restart", unit=unit)
    return _("del_close", name=item["procs"][0]["name"])


def warnings(items: list[dict]) -> list[tuple[str, str]]:
    per: dict[str, int] = {}
    for x in items:
        per[x["mount"]] = per.get(x["mount"], 0) + x["size"]
    return [("warn", _("warn_deleted", target=m, size=human(s))) for m, s in sorted(per.items()) if s >= MIN_WARN]
