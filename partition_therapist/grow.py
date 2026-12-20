"""Finds space nobody is using and proposes the steps to grow into it.

Two cases:
  1. free space in an LVM volume group (the 22.04/24.04 server installer gives ubuntu-lv
     half the disk, at most 100 GB, and forgets the rest).
  2. unpartitioned space at the end of a disk (a cloud disk resized after install).
Only GROWS. Never shrinks, never deletes.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field, fields

from .common import Saved, have, human, is_root, run_json, show
from .i18n import _
from .status import filesystems

MIN_GAIN = 1024**3          # gaps under 1 GiB are not worth a session
SECTOR = 512
GPT_BACKUP = 34             # sectors reserved for the backup GPT header
SYS_BLOCK = "/sys/block"    # tests point this at a fake tree
BACKUP_ROOT = "/var/lib/partition-therapist/backups"


@dataclass
class Proposal:
    kind: str            # lvm-free | partition-tail
    target: str          # device name the user must type to confirm
    gain: int
    desc: str
    steps: list[list[str]] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # apt packages needed first
    backups: list[list[str]] = field(default_factory=list)  # run before steps; a failed backup stops it
    whole: int = 0       # the disk or volume group the target lives in (0: unknown, no picture)
    size: int = 0        # the target today

    def plan(self) -> list[list[str]]:
        return self.backups + self.steps

    def to_dict(self):
        d = {f.name: getattr(self, f.name) for f in fields(self)}
        d["backups"] = [show(b) for b in self.backups]
        return d


def bars(p: Proposal, width: int = 40) -> list[tuple[int, int, int, int]]:
    """The target before and after, as cells of a bar: [(others, target, unused, target bytes)] * 2.
    Empty when the sizes are unknown or don't add up."""
    others = p.whole - p.size - p.gain
    if p.size <= 0 or p.gain <= 0 or others < 0 or width < 3:
        return []
    o = min(width - 2, max(round(width * others / p.whole), 1 if others * 200 >= p.whole else 0))
    room = width - o
    t = min(room - 1, max(1, round(room * p.size / (p.size + p.gain))))
    return [(o, t, room - t, p.size), (o, room, 0, p.size + p.gain)]


def backup_steps(disk: str | None = None, vg: str | None = None, stamp: str | None = None) -> list[list[str]]:
    """Saves the partition table and/or the lvm metadata before anything is grown.
    Undo with `sfdisk /dev/DISK < DISK.sfdisk` or `vgcfgrestore -f VG.vg VG`."""
    d = os.path.join(BACKUP_ROOT, stamp or time.strftime("%Y%m%d-%H%M%S"))
    out = [["install", "-d", "-m", "700", d]]
    if disk:
        out.append(Saved(["sfdisk", "--dump", f"/dev/{disk}"], f"{d}/{disk}.sfdisk"))
    if vg:
        out.append(["vgcfgbackup", "-f", f"{d}/{vg}.vg", vg])
    return out


def _sys(path: str) -> int | None:
    try:
        with open(path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def _fs_resize_steps(dev: str, fstype: str | None, mnt: str | None) -> tuple[list[list[str]], list[str]]:
    if fstype in ("ext2", "ext3", "ext4"):
        return [["resize2fs", dev]], []
    if fstype == "xfs" and mnt:
        return [["xfs_growfs", mnt]], ([] if have("xfs_growfs") else ["xfsprogs"])
    if fstype == "btrfs" and mnt:
        return [["btrfs", "filesystem", "resize", "max", mnt]], []
    return [], []


def _mounted_lvs() -> list[dict]:
    """Mounted logical volumes: [{lv_path, vg, mnt}], root (/) first."""
    if not (have("lvs") and is_root()):
        return []
    data = run_json(["lvs", "--reportformat", "json", "--units", "b", "--nosuffix",
                     "-o", "lv_path,vg_name,lv_dm_path,lv_size"]) or {}
    rows = (data.get("report") or [{}])[0].get("lv", [])
    by_src = {os.path.realpath(fs["source"]): fs["target"] for fs in filesystems()}
    out = []
    for r in rows:
        mnt = by_src.get(os.path.realpath(r.get("lv_dm_path") or r["lv_path"]))
        if mnt:
            out.append({"lv_path": r["lv_path"], "vg": r["vg_name"], "mnt": mnt,
                        "size": int(float(r.get("lv_size") or 0))})
    return sorted(out, key=lambda x: (x["mnt"] != "/", x["mnt"]))


def _lv_extend_step(lv: dict) -> list[str]:
    # -r grows the filesystem in the same breath (ext4/xfs, online)
    return ["lvextend", "-r", "-l", "+100%FREE", lv["lv_path"]]


def lvm_proposals() -> list[Proposal]:
    if not (have("vgs") and is_root()):
        return []
    data = run_json(["vgs", "--reportformat", "json", "--units", "b", "--nosuffix",
                     "-o", "vg_name,vg_size,vg_free"]) or {}
    lvs = _mounted_lvs()
    out = []
    for vg in (data.get("report") or [{}])[0].get("vg", []):
        free = int(float(vg["vg_free"]))
        if free < MIN_GAIN:
            continue
        cands = [lv for lv in lvs if lv["vg"] == vg["vg_name"]]
        if not cands:
            continue
        lv = cands[0]
        # confirm with vg/lv: lv names repeat across volume groups ("data", "root"…)
        vg_lv = f"{vg['vg_name']}/{os.path.basename(lv['lv_path'])}"
        out.append(Proposal("lvm-free", vg_lv, free,
                            _("grow_lvm", vg=vg["vg_name"], lv=lv["lv_path"], mnt=lv["mnt"]),
                            [_lv_extend_step(lv)], backups=backup_steps(vg=vg["vg_name"]),
                            whole=int(float(vg.get("vg_size") or 0)), size=lv.get("size", 0)))
    return out


def partition_proposals() -> list[Proposal]:
    out = []
    try:
        disks = sorted(os.listdir(SYS_BLOCK))
    except OSError:
        return out
    for disk in disks:
        if disk.startswith(("loop", "ram", "zram", "sr", "dm-", "md")):
            continue
        disk_size = _sys(f"{SYS_BLOCK}/{disk}/size")
        if not disk_size:
            continue
        parts = []
        for name in os.listdir(f"{SYS_BLOCK}/{disk}"):
            base = f"{SYS_BLOCK}/{disk}/{name}"
            if os.path.exists(f"{base}/partition"):
                parts.append((name, _sys(f"{base}/partition"), _sys(f"{base}/start"), _sys(f"{base}/size")))
        parts = [p for p in parts if None not in p]
        if not parts:
            continue
        name, num, start, size = max(parts, key=lambda p: p[2] + p[3])
        if size <= 2:  # an extended MBR partition shell, not a real one
            continue
        tail = (disk_size - (start + size) - GPT_BACKUP) * SECTOR
        if tail < MIN_GAIN:
            continue
        dev = f"/dev/{name}"
        info = run_json(["lsblk", "-J", "-d", "-o", "FSTYPE,MOUNTPOINTS", dev]) or {}
        bd = (info.get("blockdevices") or [{}])[0]
        fstype = bd.get("fstype")
        mnt = next((m for m in (bd.get("mountpoints") or []) if m), None)

        steps = [["growpart", f"/dev/{disk}", str(num)]]
        missing = [] if have("growpart") else ["cloud-guest-utils"]
        if not have("sfdisk"):
            missing.append("fdisk")
        vg_name = None
        desc = _("grow_tail", size=human(tail), disk=f"/dev/{disk}", dev=dev)
        if fstype == "LVM2_member":
            steps.append(["pvresize", dev])
            pv = run_json(["pvs", "--reportformat", "json", "-o", "vg_name", dev]) if have("pvs") else None
            vg_name = (((pv or {}).get("report") or [{}])[0].get("pv") or [{}])[0].get("vg_name")
            cand = [lv for lv in _mounted_lvs() if lv["vg"] == vg_name]
            if cand:
                steps.append(_lv_extend_step(cand[0]))
                desc += _("grow_then_lv", lv=cand[0]["lv_path"], mnt=cand[0]["mnt"])
            else:
                desc += _("grow_lv_manual")
        else:
            fs_steps, fs_missing = _fs_resize_steps(dev, fstype, mnt)
            if not fs_steps:
                desc += _("grow_fs_manual", fs=fstype)
            steps += fs_steps
            missing += fs_missing
        out.append(Proposal("partition-tail", name, tail, desc, steps, missing,
                            backup_steps(disk=disk, vg=vg_name),
                            whole=disk_size * SECTOR, size=size * SECTOR))
    return out


def proposals() -> tuple[list[Proposal], list[str]]:
    notes = []
    if not is_root():
        notes.append(_("grow_root_note"))
    elif not have("vgs"):
        notes.append(_("grow_no_lvm"))
    return partition_proposals() + lvm_proposals(), notes
