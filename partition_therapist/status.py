"""Disks, partitions and mounted filesystems (read-only)."""
from __future__ import annotations

import os

from .common import run_json
from .i18n import _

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


def warnings(fss: list[dict], warn: float = 85.0, crit: float = 95.0) -> list[tuple[str, str]]:
    """List of (level, message); level is 'warn' or 'crit'."""
    out = []
    for f in fss:
        for key, pct in (("warn_use", f["use_pct"]), ("warn_inode", f["inode_pct"])):
            if pct is None:
                continue
            level = "crit" if pct >= crit else "warn" if pct >= warn else None
            if level:
                out.append((level, _(key, target=f["target"], pct=pct)))
    return out
