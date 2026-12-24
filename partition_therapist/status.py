"""Disks, partitions and mounted filesystems (read-only)."""
from __future__ import annotations

import os
import re

from .common import run_json
from .i18n import _

MDSTAT = "/proc/mdstat"   # tests point this elsewhere

REAL_FS = {
    "ext2", "ext3", "ext4", "xfs", "btrfs", "vfat", "exfat", "ntfs", "ntfs3",
    "fuseblk", "zfs", "f2fs", "jfs", "reiserfs", "nfs", "nfs4", "cifs",
}


def filesystems() -> list[dict]:
    """Mounted real filesystems: size, usage and inode info."""
    data = run_json(["findmnt", "-J", "-l", "-o", "SOURCE,TARGET,FSTYPE,OPTIONS"]) or {}
    out, seen = [], set()
    for fs in data.get("filesystems", []):
        if fs.get("fstype") not in REAL_FS:
            continue
        target = fs["target"]
        try:
            st = os.statvfs(target)
            dev = os.stat(target).st_dev
        except OSError:
            continue
        if dev in seen:  # skip bind-mount duplicates
            continue
        seen.add(dev)
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        used = total - st.f_bfree * st.f_frsize
        ino_total = st.f_files
        ino_used = st.f_files - st.f_ffree
        out.append({
            "source": fs["source"],
            "target": target,
            "fstype": fs["fstype"],
            "readonly": "ro" in (fs.get("options") or "").split(","),
            "size": total,
            "used": used,
            "avail": free,
            # what ext4 keeps for root (5% unless told otherwise): free, but not for you
            "reserved": max(0, st.f_bfree - st.f_bavail) * st.f_frsize if fs["fstype"].startswith("ext") else 0,
            "use_pct": round(100 * used / (used + free), 1) if (used + free) else 0.0,
            "inodes": ino_total,
            "inodes_used": ino_used,
            "inode_pct": round(100 * ino_used / ino_total, 1) if ino_total else None,
        })
    return sorted(out, key=lambda f: f["target"])


def block_devices() -> list[dict]:
    """lsblk tree (loop devices excluded)."""
    data = run_json([
        "lsblk", "-J", "-b", "-e", "7",
        "-o", "NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,ROTA,TRAN,UUID",
    ]) or {}
    return data.get("blockdevices", [])


def flatten(devs: list[dict], depth: int = 0) -> list[tuple[int, dict]]:
    rows = []
    for d in devs:
        rows.append((depth, d))
        rows.extend(flatten(d.get("children", []), depth + 1))
    return rows


def mountpoints(dev: dict) -> list[str]:
    return [m for m in (dev.get("mountpoints") or []) if m]


_MD_HEAD = re.compile(r"^(md\w+) : (\w+)(?: \(\S+\))? ?(raid\d+|linear|multipath)?\s*(.*)$")
_MD_MAP = re.compile(r"\[(\d+)/(\d+)\] \[([U_]+)\]")
_MD_SYNC = re.compile(r"(recovery|resync|reshape|check|repair)\s*=\s*([\d.]+)%")


def raid_arrays(path: str | None = None) -> list[dict]:
    """Software raid (mdadm) arrays from /proc/mdstat. Needs no root."""
    try:
        with open(path or MDSTAT) as f:
            text = f.read()
    except OSError:
        return []
    out = []
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip().splitlines()
        for i, ln in enumerate(lines):
            m = _MD_HEAD.match(ln)
            if not m:
                continue
            name, state, level, rest = m.groups()
            members = re.findall(r"(\w+)\[\d+\](\([A-Z]\))?", rest)
            tail = " ".join(lines[i + 1:])
            mp, sync = _MD_MAP.search(tail), _MD_SYNC.search(tail)
            out.append({
                "name": name,
                "state": state,                        # active | inactive
                "level": level or "",
                "devices": [d for d, flag in members if flag not in ("(F)", "(S)")],
                "failed": [d for d, flag in members if flag == "(F)"],
                "spares": [d for d, flag in members if flag == "(S)"],
                "total": int(mp.group(1)) if mp else None,
                "up": int(mp.group(2)) if mp else None,
                "map": mp.group(3) if mp else "",
                "sync": {"action": sync.group(1), "pct": float(sync.group(2))} if sync else None,
            })
    return out


def raid_health(a: dict) -> str:
    """ok | degraded | syncing | inactive"""
    if a["state"] != "active":
        return "inactive"
    if a["failed"] or (a["total"] is not None and a["up"] < a["total"]):
        return "degraded"
    if a["sync"]:
        return "syncing"
    return "ok"


def raid_label(a: dict) -> str:
    h = raid_health(a)
    if h == "syncing":
        return _("raid_syncing", action=a["sync"]["action"], pct=a["sync"]["pct"])
    return {"ok": _("raid_ok"), "degraded": _("raid_degraded"), "inactive": _("raid_inactive")}[h]


def raid_row(a: dict) -> str:
    devs = " ".join(a["devices"] + [d + "(F)" for d in a["failed"]] + [d + "(S)" for d in a["spares"]])
    return f"{a['name']:<8} {a['level']:<8} {('[' + a['map'] + ']') if a['map'] else '':<8} {devs}"


def warnings(fss: list[dict], warn: float = 85.0, crit: float = 95.0,
             arrays: list[dict] | None = None) -> list[tuple[str, str]]:
    """List of (level, message); level is 'warn' or 'crit'."""
    out = []
    for a in raid_arrays() if arrays is None else arrays:
        h = raid_health(a)
        if h == "degraded":
            msg = _("warn_raid_degraded", md=a["name"], level=a["level"], up=a["up"], total=a["total"], map=a["map"])
            if a["failed"]:
                msg += _("warn_raid_failed", devs=", ".join(a["failed"]))
            if a["sync"]:
                msg += _("warn_raid_sync_tail", action=a["sync"]["action"], pct=a["sync"]["pct"])
            out.append(("crit", msg))
        elif h == "syncing":
            out.append(("warn", _("warn_raid_sync", md=a["name"], level=a["level"],
                                  action=a["sync"]["action"], pct=a["sync"]["pct"])))
        elif h == "inactive":
            out.append(("crit", _("warn_raid_inactive", md=a["name"])))
    for f in fss:
        for key, pct in (("warn_use", f["use_pct"]), ("warn_inode", f["inode_pct"])):
            if pct is None:
                continue
            level = "crit" if pct >= crit else "warn" if pct >= warn else None
            if level:
                out.append((level, _(key, target=f["target"], pct=pct)))
    return out
