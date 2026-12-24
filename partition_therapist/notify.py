"""Desktop notifications when a disk gets worse, for the person sitting in front of it.

`watch --notify on` writes a small systemd *user* timer that runs `watch --notify check` every
hour. It runs as you, not as root: root's services can't reach your desktop session.

It speaks when something gets worse (fine -> warning -> critical), repeats itself weekly while
something stays critical, and is otherwise quiet. What it already said is kept in notified.json.
"""
from __future__ import annotations

import html
import json
import os
import subprocess
import time
from pathlib import Path

from . import common, i18n, status, watch
from .common import human
from .i18n import _

UNIT = "partition-therapist-notify"
REMIND = 7 * watch.DAY
WARN_PCT, CRIT_PCT = 85.0, 95.0     # the same as status
# A level is only forgotten once things are clearly better, so 94.9 -> 95.1 -> 94.9 is one notification.
SLACK_PCT = 2.0
SLACK_DAYS = 1.5
# like packaging/launcher: this copy, and nothing from the current directory
RUN = "import sys; sys.path.insert(0, sys.argv.pop(1)); from partition_therapist.cli import main; sys.exit(main())"
LEVELS = (None, "warn", "crit")


def unit_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"


def unit_paths() -> list[Path]:
    return [unit_dir() / f"{UNIT}.service", unit_dir() / f"{UNIT}.timer"]


def state_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return base / "partition-therapist" / "notified.json"


# ---------------------------------------------------------------- what is wrong

def _pct_level(pct: float | None, slack: float = 0.0) -> int:
    if pct is None:
        return 0
    return 2 if pct >= CRIT_PCT - slack else 1 if pct >= WARN_PCT - slack else 0


def _days_level(days: float | None, slack: float = 1.0) -> int:
    if days is None:
        return 0
    return 2 if days <= watch.CRIT_DAYS * slack else 1 if days <= watch.WARN_DAYS * slack else 0


def conditions(fss: list[dict], fc: list[dict], arrays: list[dict]) -> list[dict]:
    """Everything it keeps an eye on, fine or not: {key, level, relaxed, title, body}.
    `relaxed` is the level with some slack: how far the remembered level may drop."""
    out = []
    days = {r["target"]: r["days"] for r in fc}
    for f in fss:
        if f["readonly"]:      # it can't get any fuller
            continue
        t, d = f["target"], days.get(f["target"])
        level = max(_pct_level(f["use_pct"]), _days_level(d))
        body = _("notify_space", target=t, pct=f["use_pct"], free=human(f["avail"]))
        if _days_level(d):
            body += " " + (_("notify_days", days=watch._days(d)) if d >= 1 else _("notify_today"))
        g = watch.grew(t) if level else None
        if g:
            body += "\n" + watch.grew_line(g)
        out.append({"key": f"space:{t}", "level": level,
                    "relaxed": max(_pct_level(f["use_pct"], SLACK_PCT), _days_level(d, SLACK_DAYS)),
                    "title": _("notify_t_crit") if level == 2 else _("notify_t_warn"),
                    "body": body + "\n" + _("notify_hint")})
        out.append({"key": f"inodes:{t}", "level": _pct_level(f["inode_pct"]),
                    "relaxed": _pct_level(f["inode_pct"], SLACK_PCT),
                    "title": _("notify_t_inodes"), "body": _("warn_inode", target=t, pct=f["inode_pct"])})
    for a in arrays:
        bad = status.raid_health(a) in ("degraded", "inactive")    # a routine check is nobody's emergency
        out.append({"key": f"raid:{a['name']}", "level": 2 if bad else 0, "relaxed": 2 if bad else 0,
                    "title": _("notify_t_raid"),
                    "body": status.warnings([], arrays=[a])[0][1] if bad else ""})
    return out


# ---------------------------------------------------------------- what was already said

def load_state() -> dict:
    try:
        s = json.loads(state_path().read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(s, dict):
        return {}
    return {k: v for k, v in s.items() if isinstance(v, dict) and v.get("level") in (1, 2)
            and isinstance(v.get("sent"), (int, float))}


def _save_state(s: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(s))
    os.replace(tmp, p)


def due(cond: dict, said: dict | None, now: float) -> bool:
    if not cond["level"]:
        return False
    if said is None or cond["level"] > said["level"]:
        return True
    # a clock that was set back must not silence it for good
    return cond["level"] == 2 and not 0 <= now - said["sent"] < REMIND


def check(now: float | None = None) -> tuple[int, int]:
    """Looks once and speaks if needed. (sent, failed); what failed is tried again next time."""
    now = time.time() if now is None else now
    fss = status.filesystems()
    before = load_state()
    state = dict(before)
    sent = failed = 0
    for c in conditions(fss, watch.current_forecast(fss), status.raid_arrays()):
        said = state.get(c["key"])
        if said and c["relaxed"] < said["level"]:
            if c["relaxed"]:
                said = state[c["key"]] = {"level": c["relaxed"], "sent": said["sent"]}
            else:
                said = state.pop(c["key"]) and None
        if not due(c, said, now):
            continue
        if send(c["title"], c["body"], LEVELS[c["level"]]):
            state[c["key"]] = {"level": c["level"], "sent": int(now)}
            sent += 1
        else:
            failed += 1
    if state != before:
        _save_state(state)
    try:      # after speaking: this one takes a few seconds
        watch.record_home(fss, now)
    except OSError:
        pass
    return sent, failed


def send(title: str, body: str, level: str | None = "warn") -> bool:
    """One desktop notification. The desktop reads the body as markup, so it is escaped."""
    argv = ["notify-send", "-a", "partition-therapist", "-i", "drive-harddisk",
            "-h", "string:desktop-entry:partition-therapist",      # a click opens our .desktop file: the tui
            "-u", "critical" if level == "crit" else "normal", "--", title, html.escape(body, quote=False)]
    try:    # not common.run: under LC_ALL=C notify-send refuses anything that isn't ascii
        return subprocess.run(argv, env=dict(os.environ, LC_ALL="C.UTF-8"), timeout=15,
                              stdout=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---------------------------------------------------------------- the timer

def _quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def units() -> list[str]:
    """The service runs this very copy, however it was installed, and goes quiet if it's removed."""
    pkg = os.path.dirname(os.path.abspath(__file__))
    service = f"""# written by `therapist watch --notify on`; `--notify off` removes it
[Unit]
Description=partition-therapist: tell the desktop if a disk got worse
Documentation=https://github.com/bitkicayi/partition-therapist
ConditionPathExists={(pkg + "/notify.py").replace("%", "%%")}
# right after login the desktop may not be listening yet: try again, but not forever
StartLimitIntervalSec=30min
StartLimitBurst=5

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I -B -c "{RUN}" {_quote(os.path.dirname(pkg)).replace("$", "$$")} --lang {i18n.lang()} watch --notify check
Restart=on-failure
RestartSec=1min
TimeoutStartSec=15min
Nice=19
IOSchedulingClass=idle
"""
    timer = """# written by `therapist watch --notify on`; `--notify off` removes it
[Unit]
Description=partition-therapist: an hourly look at the disks, for the desktop
Documentation=https://github.com/bitkicayi/partition-therapist

[Timer]
OnCalendar=hourly
RandomizedDelaySec=5min
Persistent=true

[Install]
WantedBy=timers.target
"""
    return [service, timer]


def turn_on() -> bool:
    unit_dir().mkdir(parents=True, exist_ok=True)
    for p, text in zip(unit_paths(), units()):
        p.write_text(text)
        print(_("notify_wrote", path=p))
    return common.execute([["systemctl", "--user", "daemon-reload"],
                           ["systemctl", "--user", "enable", "--now", f"{UNIT}.timer"]])


def is_on() -> bool:
    return any(p.exists() for p in unit_paths())


def turn_off() -> bool:
    if not common.execute([["systemctl", "--user", "disable", "--now", f"{UNIT}.timer"]]):
        return False
    for p in [*unit_paths(), state_path()]:
        p.unlink(missing_ok=True)
    return common.execute([["systemctl", "--user", "daemon-reload"]])
