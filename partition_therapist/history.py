"""What you let go of, when, and what came back. Read from the logs clean and reflect already keep.

    2026-12-05T14:22:00 CLEAN journal est=3650722201
    2026-12-05T14:22:00 RUN journalctl --vacuum-size=200M
    2026-12-05T14:22:01 EXIT 0 journalctl --vacuum-size=200M
    2026-12-05T14:22:01 FREED journal 3512345678

Older versions wrote less (no FREED from the tui, no key= for notes); those lines still count.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import time
from pathlib import Path

from . import clean, common, reflect, status

MIN_BACK = 50 * 1024**2      # less than this coming back isn't worth a line
_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d) (CLEAN|REFLECT|FREED|EXIT|GROW) (.*)$")
_START = re.compile(r"^(\S+) est=(\d+|None)(?: key=(.*))?$")


def paths() -> list[Path]:
    """root's log (anyone can read it) and your own."""
    mine = Path(common.user_home()) / ".local/state"
    if not common.is_root():
        mine = Path(os.environ.get("XDG_STATE_HOME") or mine)
    return [Path("/var/log/partition-therapist.log"), mine / "partition-therapist.log"]


def parse(text: str) -> list[dict]:
    """[{t, kind: clean|reflect, items, key, est, freed, ok}], in the order they were written."""
    out: list[dict] = []
    cur = None
    for ln in text.splitlines():
        m = _LINE.match(ln)
        if not m:
            continue
        when, word, rest = m.groups()
        if word in ("CLEAN", "REFLECT"):
            s = _START.match(rest)
            if not s:
                cur = None
                continue
            items = s.group(1).split(",")
            key = s.group(3) or (items[0] if word == "CLEAN" and len(items) == 1 else None)
            cur = {"t": int(_dt.datetime.fromisoformat(when).timestamp()), "kind": word.lower(), "items": items,
                   "key": key, "est": int(s.group(2)) if s.group(2) != "None" else None, "freed": None, "ok": True}
            out.append(cur)
        elif word == "GROW":
            cur = None
        elif cur and word == "EXIT":
            cur["ok"] &= rest.split(" ", 1)[0] == "0"
        elif cur and word == "FREED":
            n = rest.rsplit(" ", 1)[-1]
            cur["freed"] = int(n) if n.isdigit() else None
            cur = None
    return out


def events() -> list[dict]:
    """Every cleanup in both logs, newest first."""
    out = []
    for p in paths():
        try:
            out += parse(p.read_text(errors="replace"))
        except OSError:
            continue
    return sorted(out, key=lambda e: -e["t"])


def _sizes(keys: set[tuple[str, str]]) -> dict[tuple[str, str], int]:
    """How big these are right now. A note too small to be written today isn't in here."""
    out = {}
    if any(k == "clean" for k, _key in keys):
        out.update({("clean", t.id): t.size for t in clean.targets() if t.available and t.size is not None})
    if any(k == "reflect" for k, _key in keys):
        out.update({("reflect", n.key): n.size for n in reflect.all_notes() if n.size is not None})
    return {k: v for k, v in out.items() if k in keys}


def came_back(evs: list[dict], now: float | None = None) -> list[dict]:
    """[{kind, key, freed, days, size, per_day}] for what you cleaned and is growing again, biggest first."""
    now = time.time() if now is None else now
    last: dict[tuple[str, str], dict] = {}
    for e in evs:                       # newest first: the first one seen is the last time
        if not e["ok"]:
            continue
        # a clean of several targets names each of them; a note without a key can't be told apart
        for key in [e["key"]] if e["key"] else e["items"] if e["kind"] == "clean" else []:
            last.setdefault((e["kind"], key), e)
    sizes = _sizes(set(last)) if last else {}
    out = []
    for (kind, key), e in last.items():
        size = sizes.get((kind, key), 0)
        if size < MIN_BACK:
            continue
        days = max((now - e["t"]) / 86400, 0)
        out.append({"kind": kind, "key": key, "freed": e["freed"] if e["key"] else None,
                    "days": round(days, 1), "size": int(size), "per_day": int(size / days) if days >= 1 else None})
    return sorted(out, key=lambda r: -r["size"])


def _free() -> int:
    """What df would call available, over all real filesystems. The estimate's honest twin."""
    try:
        return sum(f["avail"] for f in status.filesystems())
    except Exception:  # measuring must never break cleaning
        return 0


def track(kind: str, item: str, est, key: str | None, work) -> tuple[bool, int]:
    """Runs `work`, and writes down what it was and what the disk saw. (ok, bytes freed)"""
    common.log(f"{kind.upper()} {item} est={est}" + (f" key={key}" if key else ""))
    before = _free()
    ok = work()
    freed = max(0, _free() - before)
    common.log(f"FREED {item} {freed}")
    return ok, freed


def clean_target(t) -> tuple[bool, int]:
    return track("clean", t.id, t.size, None, lambda: common.execute(t.steps))


def reflect_note(n) -> tuple[bool, int]:
    return track("reflect", n.kind, n.size, n.key, lambda: reflect.execute(n))
