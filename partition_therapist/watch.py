"""Keeps a diary of how full each filesystem is, and reads the trend out of it.

`watch --record` (from a systemd timer or cron) appends one line per run to a JSON-lines file.
`watch` fits a straight line through the last weeks and says when a filesystem fills up at
that rate. A sudden drop (a cleanup, a deleted backup) starts a new trend; until the new one
has enough points, the old rate is used, measured against today's free space.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import time
from pathlib import Path

from . import common, status
from .common import human
from .i18n import _

HISTORY = "/var/lib/partition-therapist/history.jsonl"   # tests point this elsewhere
DAY = 86400
KEEP_DAYS = 400          # older lines are dropped when recording
WINDOW_DAYS = 30         # the trend is read from this much history
MIN_POINTS = 3
MIN_SPAN = 1 * DAY
STEADY = 64 * 1024**2    # under 64 MiB a day either way is "steady"
WARN_DAYS = 30
CRIT_DAYS = 7


def history_path(for_write: bool = False) -> Path:
    """root keeps the diary under /var/lib; everyone else reads it if they can, or keeps their own."""
    if common.is_root() or (not for_write and os.access(HISTORY, os.R_OK)):
        return Path(HISTORY)
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return base / "partition-therapist" / "history.jsonl"


def history(path: Path | None = None) -> list[dict]:
    p = path or history_path()
    out = []
    try:
        with open(p) as f:
            for ln in f:
                try:
                    s = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(s, dict) and isinstance(s.get("t"), (int, float)) and isinstance(s.get("fs"), dict):
                    out.append(s)
    except OSError:
        return []
    return sorted(out, key=lambda s: s["t"])


def record(now: float | None = None, path: Path | None = None) -> dict:
    """Appends one sample for every mounted filesystem; drops samples older than KEEP_DAYS."""
    now = time.time() if now is None else now
    p = path or history_path(for_write=True)
    sample = {"t": int(now), "fs": {f["target"]: [f["used"], f["size"]] for f in status.filesystems()}}
    p.parent.mkdir(parents=True, exist_ok=True)
    old = history(p)
    keep = [s for s in old if s["t"] >= now - KEEP_DAYS * DAY]
    if len(keep) != len(old):
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w") as f:
            f.writelines(json.dumps(s, separators=(",", ":")) + "\n" for s in keep)
        os.chmod(tmp, 0o644)
        os.replace(tmp, p)
    with open(p, "a") as f:
        f.write(json.dumps(sample, separators=(",", ":")) + "\n")
    os.chmod(p, 0o644)
    return sample


def _slope(points: list[tuple[float, int]]) -> float:
    """Least-squares bytes per second."""
    n = len(points)
    mt = sum(t for t, _u in points) / n
    mu = sum(u for _t, u in points) / n
    var = sum((t - mt) ** 2 for t, _u in points)
    return sum((t - mt) * (u - mu) for t, u in points) / var if var else 0.0


def _segments(points: list[tuple[float, int]], size: int) -> list[list[tuple[float, int]]]:
    """Splits where usage dropped noticeably: a cleanup is not a trend."""
    drop = max(1024**3, size // 100)
    segs = [[points[0]]]
    for prev, cur in zip(points, points[1:]):
        if prev[1] - cur[1] > drop:
            segs.append([])
        segs[-1].append(cur)
    return segs


def rate_per_day(points: list[tuple[float, int]], size: int) -> tuple[float | None, int, float]:
    """(bytes per day, points used, days spanned) from the newest segment that has enough of both."""
    if not points:
        return None, 0, 0.0
    for seg in reversed(_segments(points, size)):
        span = seg[-1][0] - seg[0][0]
        if len(seg) >= MIN_POINTS and span >= MIN_SPAN:
            return _slope(seg) * DAY, len(seg), span / DAY
    return None, len(points), (points[-1][0] - points[0][0]) / DAY


def forecast(samples: list[dict], fss: list[dict] | None = None, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    fss = status.filesystems() if fss is None else fss
    recent = [s for s in samples if s["t"] >= now - WINDOW_DAYS * DAY]
    out = []
    for f in fss:
        pts = [(s["t"], s["fs"][f["target"]][0]) for s in recent if f["target"] in s["fs"]]
        rate, n, span = rate_per_day(pts, f["size"])
        r = {"target": f["target"], "use_pct": f["use_pct"], "avail": f["avail"], "rate": rate,
             "samples": n, "span_days": round(span, 1), "trend": "unknown", "days": None, "full_on": None}
        if rate is not None:
            if rate > STEADY:
                r["trend"] = "filling"
                r["days"] = round(f["avail"] / rate, 1) if f["avail"] > 0 else 0.0
                r["full_on"] = _dt.date.fromtimestamp(now + r["days"] * DAY).isoformat()
            else:
                r["trend"] = "shrinking" if rate < -STEADY else "steady"
        out.append(r)
    return out


def warnings(fc: list[dict]) -> list[tuple[str, str]]:
    out = []
    for r in fc:
        if r["days"] is not None and r["days"] <= WARN_DAYS:
            out.append(("crit" if r["days"] <= CRIT_DAYS else "warn",
                        _("warn_forecast", target=r["target"], days=_days(r["days"]), rate=human(r["rate"]))))
    return out


def _days(d: float) -> str:
    return f"{d:.1f}" if d < 10 else f"{d:.0f}"


def describe(r: dict) -> str:
    if r["trend"] == "filling":
        return _("trend_filling", rate=human(r["rate"]), days=_days(r["days"]), date=r["full_on"])
    if r["trend"] == "steady":
        return _("trend_steady")
    if r["trend"] == "shrinking":
        return _("trend_shrinking", rate=human(-r["rate"]))
    return _("trend_unknown", n=r["samples"])


def arrow(r: dict | None) -> str:
    """A few characters for a table cell: ↗ 6 days, → or ↘. Empty while the diary is too thin."""
    if not r or r["trend"] == "unknown":
        return ""
    if r["trend"] == "filling":
        d = r["days"]
        if d < 1:
            return "↗ <" + _("arrow_day")
        return "↗ " + (_("arrow_day") if round(d) == 1 else _("arrow_days", days=f"{d:.0f}"))
    return "→" if r["trend"] == "steady" else "↘"


def current_forecast(fss: list[dict]) -> list[dict]:
    """The forecast if there is a diary, nothing otherwise. Never raises."""
    try:
        return forecast(history(), fss)
    except Exception:  # a broken diary must not break status
        return []


def current_warnings(fss: list[dict]) -> list[tuple[str, str]]:
    """For `status`: trend warnings if there is a diary, nothing otherwise. Never raises."""
    return warnings(current_forecast(fss))
