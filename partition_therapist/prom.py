"""Prometheus text format for node_exporter's textfile collector.

The therapist never opens a port. It writes a file; node_exporter reads it.
SMART stays out on purpose: asking every day would wake disks that went to sleep.
"""
from __future__ import annotations

import os
import tempfile
import time

from . import status

P = "partition_therapist_"
RAID_STATES = ("ok", "syncing", "degraded", "inactive")


def _esc(v: str) -> str:
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _labels(**kw) -> str:
    return "{" + ",".join(f'{k}="{_esc(v)}"' for k, v in kw.items()) + "}"


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def render(fss: list[dict], fc: list[dict], arrays: list[dict], samples: int, now: float | None = None) -> str:
    now = time.time() if now is None else now
    out: list[str] = []

    def family(name, kind, help_, rows):
        if not rows:
            return
        out.append(f"# HELP {P}{name} {help_}")
        out.append(f"# TYPE {P}{name} {kind}")
        out.extend(f"{P}{name}{lab} {_num(v)}" for lab, v in rows)

    fsl = {f["target"]: _labels(mountpoint=f["target"], fstype=f["fstype"]) for f in fss}
    family("filesystem_size_bytes", "gauge", "Size of the filesystem.",
           [(fsl[f["target"]], f["size"]) for f in fss])
    family("filesystem_used_bytes", "gauge", "Used space, as df counts it.",
           [(fsl[f["target"]], f["used"]) for f in fss])
    family("filesystem_avail_bytes", "gauge", "Space available to ordinary users.",
           [(fsl[f["target"]], f["avail"]) for f in fss])
    family("filesystem_inodes_used_ratio", "gauge", "Share of inodes in use, 0 to 1.",
           [(fsl[f["target"]], round(f["inode_pct"] / 100, 4)) for f in fss if f.get("inode_pct") is not None])
    known = [r for r in fc if r["rate"] is not None and r["target"] in fsl]
    family("growth_bytes_per_day", "gauge", "Trend from the diary: bytes gained per day, negative when shrinking.",
           [(fsl[r["target"]], round(r["rate"])) for r in known])
    family("days_until_full", "gauge", "At the current trend. Only for filesystems that are filling.",
           [(fsl[r["target"]], r["days"]) for r in known if r["days"] is not None])
    rows = []
    for a in arrays:
        h = status.raid_health(a)
        rows += [(_labels(array=a["name"], level=a["level"], state=s), 1 if s == h else 0) for s in RAID_STATES]
    family("raid_state", "gauge", "Software raid state from /proc/mdstat; 1 for the current one.", rows)
    family("raid_failed_devices", "gauge", "Members marked (F).",
           [(_labels(array=a["name"]), len(a["failed"])) for a in arrays])
    family("diary_samples", "gauge", "Pages in the watch diary.", [("", samples)])
    family("last_run_timestamp_seconds", "gauge", "When this file was written.", [("", int(now))])
    return "\n".join(out) + "\n"


def write(path: str, text: str) -> None:
    """Atomically, so node_exporter never reads half a file."""
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".partition-therapist.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
