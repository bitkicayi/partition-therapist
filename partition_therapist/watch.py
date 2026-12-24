"""Keeps a diary of how full each filesystem is, and reads the trend out of it.

`watch --record` (from a systemd timer or cron) appends one line per run to a JSON-lines file.
`watch` fits a straight line through the last weeks and says when a filesystem fills up at
that rate. A sudden drop (a cleanup, a deleted backup) starts a new trend; until the new one
has enough points, the old rate is used, measured against today's free space.

The timer also writes down how big the large directories are (`dirs.jsonl`, next to the diary),
so `watch` can say what grew, not only how fast.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import stat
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
AHEAD_DAYS = 14          # how far into the future the chart looks
DIR_DEPTH = 3            # /var/lib/docker, /home/you/Downloads
MIN_DIR = 100 * 1024**2  # smaller directories aren't written down, smaller growth isn't mentioned
GROW_DAYS = 7            # "what grew" looks this far back
DIR_KEEP_DAYS = 35
HOME_DEPTH = 4           # ~/.var/app/com.spotify.Client/cache
HOME_EVERY = 23 * 3600   # the hourly look writes a page of your home once a day
GROWN = 3                # directories named per filesystem
NETWORK_FS = {"nfs", "nfs4", "cifs"}   # somebody else's disk: not walked every night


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


def _append(p: Path, sample: dict, old: list[dict], cutoff: float, mode: int) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    keep = [s for s in old if s["t"] >= cutoff]
    line = json.dumps(sample, separators=(",", ":")) + "\n"
    if len(keep) != len(old):
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w") as f:
            os.fchmod(f.fileno(), mode)
            f.writelines(json.dumps(s, separators=(",", ":")) + "\n" for s in keep)
        os.replace(tmp, p)
    with open(os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, mode), "a") as f:
        os.fchmod(f.fileno(), mode)
        f.write(line)


def record(now: float | None = None, path: Path | None = None, dirs: bool = False) -> dict:
    """Appends one sample for every mounted filesystem; drops samples older than KEEP_DAYS.
    With `dirs`, also notes the size of the big directories on the local ones."""
    now = time.time() if now is None else now
    p = path or history_path(for_write=True)
    fss = status.filesystems()
    sample = {"t": int(now), "fs": {f["target"]: [f["used"], f["size"]] for f in fss}}
    _append(p, sample, history(p), now - KEEP_DAYS * DAY, 0o644)
    if dirs:     # directory names say more about people than totals do: only the writer can read these
        sizes = {f["target"]: dir_sizes(f["target"]) for f in fss if f.get("fstype") not in NETWORK_FS}
        d = dirs_path(p)
        _append(d, {"t": int(now), "dirs": sizes}, dir_history(d), now - DIR_KEEP_DAYS * DAY, 0o600)
    return sample


def dirs_path(path: Path | None = None) -> Path:
    return (path or history_path()).with_name("dirs.jsonl")


def dir_history(path: Path | None = None) -> list[dict]:
    out = []
    try:
        with open(path or dirs_path()) as f:
            for ln in f:
                try:
                    s = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(s, dict) and isinstance(s.get("t"), (int, float)) and isinstance(s.get("dirs"), dict):
                    out.append(s)
    except OSError:
        return []
    return sorted(out, key=lambda s: s["t"])


def dir_sizes(mount: str, depth: int = DIR_DEPTH) -> dict[str, int]:
    """{directory: bytes} for directories of at least MIN_DIR, down to `depth` levels, on this filesystem only."""
    out: dict[str, int] = {}
    seen: set[int] = set()
    try:
        dev = os.lstat(mount).st_dev
    except OSError:
        return out
    # an explicit stack, so a very deep tree can't run out of recursion
    stack = [(mount, 0, None)]
    order = []           # (path, level, parent index): parents always come before their children
    own: list[int] = []
    while stack:
        d, level, parent = stack.pop()
        me = len(order)
        order.append((d, level, parent))
        own.append(0)
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if st.st_dev != dev:
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        own[me] += st.st_blocks * 512
                        stack.append((e.path, level + 1, me))
                        continue
                    if st.st_nlink > 1:
                        if st.st_ino in seen:
                            continue
                        seen.add(st.st_ino)
                    own[me] += st.st_blocks * 512
        except OSError:
            continue
    for i in range(len(order) - 1, -1, -1):
        d, level, parent = order[i]
        if parent is not None:
            own[parent] += own[i]
        if 0 < level <= depth and own[i] >= MIN_DIR:
            out[d] = own[i]
    return out


def home_path() -> Path:
    """Your own notes about your own home, for when the diary's are root's."""
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return base / "partition-therapist" / "home.jsonl"


def record_home(fss: list[dict], now: float | None = None) -> bool:
    """At most once a day: how big the large directories of your home are, under the mount they're on."""
    now = time.time() if now is None else now
    p, home = home_path(), str(Path.home())
    old = dir_history(p)
    if old and 0 <= now - old[-1]["t"] < HOME_EVERY:
        return False
    mount = _mount_of(home, fss)
    if mount is None:
        return False
    _append(p, {"t": int(now), "dirs": {mount: dir_sizes(home, HOME_DEPTH)}}, old, now - DIR_KEEP_DAYS * DAY, 0o600)
    return True


def _mount_of(path: str, fss: list[dict]) -> str | None:
    try:
        dev = os.stat(path).st_dev
    except OSError:
        return None
    for f in fss:
        try:
            if os.stat(f["target"]).st_dev == dev and f.get("fstype") not in NETWORK_FS:
                return f["target"]
        except OSError:
            continue
    return None


def growth(samples: list[dict], target: str, now: float | None = None) -> dict | None:
    """What got bigger on `target` over the last GROW_DAYS: {days, dirs: [{path, grew}]}, or None."""
    now = time.time() if now is None else now
    pages = [s for s in samples if target in s["dirs"] and s["t"] >= now - (GROW_DAYS + 0.5) * DAY]
    if len(pages) < 2 or pages[-1]["t"] - pages[0]["t"] < MIN_SPAN - 3600:   # the timer's random delay
        return None
    old, new = pages[0]["dirs"][target], pages[-1]["dirs"][target]
    # one that wasn't written down was under MIN_DIR then, so count from there
    grew = {p: s - old.get(p, MIN_DIR) for p, s in new.items()}
    grew = {p: g for p, g in grew.items() if g >= MIN_DIR}
    # "/var grew" says nothing when nearly all of it is "/var/lib/docker grew"
    for p in list(grew):
        if any(q.startswith(p.rstrip("/") + "/") and g >= 0.8 * grew[p] for q, g in grew.items()):
            del grew[p]
    top: list[tuple[str, int]] = []
    for p, g in sorted(grew.items(), key=lambda x: (-x[1], x[0])):
        if not any(p.startswith(q + "/") or q.startswith(p + "/") for q, _g in top):
            top.append((p, g))
    if not top:
        return None
    return {"days": round((pages[-1]["t"] - pages[0]["t"]) / DAY, 1),
            "dirs": [{"path": p, "grew": g} for p, g in top[:GROWN]]}


def explain(fc: list[dict], samples: list[dict] | None = None) -> list[dict]:
    """Adds "grew" to the forecast of every filesystem that is filling up."""
    sources = [dir_history(), _home_history()] if samples is None else [samples]
    for r in fc:
        r["grew"] = grew(r["target"], sources) if r["trend"] == "filling" else None
    return fc


def _home_history() -> list[dict]:
    return [] if common.DEMO or common.is_root() else dir_history(home_path())


def grew(target: str, sources: list[list[dict]] | None = None) -> dict | None:
    """What grew on `target`: from the diary if you may read it, else from the notes about your home."""
    for samples in [dir_history(), _home_history()] if sources is None else sources:
        g = growth(samples, target)
        if g:
            return g
    return None


def _tilde(path: str) -> str:
    home = common.user_home().rstrip("/")
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def grew_line(g: dict) -> str:
    what = ", ".join(f"{_tilde(d['path'])} +{human(d['grew'])}" for d in g["dirs"])
    days = max(1, round(g["days"]))
    return _("grew_day" if days == 1 else "grew_days", days=days, what=what)


def locked_out() -> bool:
    """There are directory notes, but they are root's and you aren't."""
    p = dirs_path()
    return p.exists() and not os.access(p, os.R_OK)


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


def _line(grid: set, x0: int, y0: int, x1: int, y1: int) -> None:
    steps = max(abs(x1 - x0), abs(y1 - y0), 1)
    for i in range(steps + 1):
        grid.add((round(x0 + (x1 - x0) * i / steps), round(y0 + (y1 - y0) * i / steps)))


def chart(samples: list[dict], fs: dict, rate: float | None, now: float | None = None,
          width: int = 60, height: int = 8) -> list[tuple[str, str]]:
    """How full `fs` was over the window and, with a rate, where it is going: braille rows from
    100% down to 0%, each split in (up to today, after today). Empty with fewer than two pages."""
    now = time.time() if now is None else now
    room = fs["used"] + fs["avail"]      # what counts as full: without the blocks reserved for root
    start, total = now - WINDOW_DAYS * DAY, (WINDOW_DAYS + AHEAD_DAYS) * DAY
    pts = []
    for s in samples:
        if start <= s["t"] <= now and fs["target"] in s["fs"]:
            used, size = s["fs"][fs["target"]]
            if size:                     # against the size it had that day
                pts.append((s["t"], used / (size * room / fs["size"])))
    if len(pts) < 2 or not room or width < 4 or height < 1:
        return []
    pts.append((now, fs["used"] / room))
    w, h = width * 2, height * 4         # a braille cell is 2 dots wide and 4 tall

    def dot(t, p):
        return round((w - 1) * (t - start) / total), round((h - 1) * (1 - min(max(p, 0), 1)))

    grid: set[tuple[int, int]] = set()
    for a, b in zip(pts, pts[1:]):
        _line(grid, *dot(*a), *dot(*b))
    if rate is not None:
        secs = AHEAD_DAYS * DAY
        if rate > 0:                     # the line ends where the disk does
            secs = min(secs, fs["avail"] / rate * DAY)
        _line(grid, *dot(now, fs["used"] / room), *dot(now + secs, (fs["used"] + rate * secs / DAY) / room))
    bits = ((0x01, 0x02, 0x04, 0x40), (0x08, 0x10, 0x20, 0x80))
    cells: dict[tuple[int, int], int] = {}
    for x, y in grid:
        cells[x // 2, y // 4] = cells.get((x // 2, y // 4), 0) | bits[x % 2][y % 4]
    rows = ["".join(chr(0x2800 + cells[c, r]) if (c, r) in cells else " " for c in range(width))
            for r in range(height)]
    today = dot(now, 0)[0] // 2 + 1
    return [(r[:today], r[today:]) for r in rows]


def current_forecast(fss: list[dict]) -> list[dict]:
    """The forecast if there is a diary, nothing otherwise. Never raises."""
    try:
        return forecast(history(), fss)
    except Exception:  # a broken diary must not break status
        return []


def current_warnings(fss: list[dict]) -> list[tuple[str, str]]:
    """For `status`: trend warnings if there is a diary, nothing otherwise. Never raises."""
    return warnings(current_forecast(fss))
