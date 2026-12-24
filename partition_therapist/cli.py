"""partition-therapist command line."""
from __future__ import annotations

import argparse
import json
import shlex
import os
import re
import sys
import time

from . import __version__, clean, common, deleted, grow, health, history, i18n, notify, prom, reflect, status, usage, watch
from .common import human
from .i18n import _

_TTY = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
PROG = "partition-therapist"


def c(text: str, color: str) -> str:
    if not _TTY:
        return text
    codes = {"red": 31, "green": 32, "yellow": 33, "blue": 34, "dim": 2, "bold": 1, "cyan": 36}
    return f"\033[{codes[color]}m{text}\033[0m"


def pct_color(p: float | None) -> str:
    if p is None:
        return "dim"
    return "red" if p >= 95 else "yellow" if p >= 85 else "green"


def bar(p: float, width: int = 20) -> str:
    n = round(width * min(p, 100) / 100)
    return c("█" * n, pct_color(p)) + c("░" * (width - n), "dim")


def dump(obj) -> None:
    json.dump(obj, sys.stdout, ensure_ascii=False, indent=2, default=str)
    print()


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""


def confirm(prompt: str) -> bool:
    return ask(f"{prompt} {_('yn')} ").lower() in _("yes_answers").split(",")


def need_root(what: str) -> bool:
    if common.is_root():
        return True
    print(c(_("needs_root", what=what, cmd=" ".join([PROG, *sys.argv[1:]])), "red"))
    return False


# ---------------------------------------------------------------- commands

def cmd_status(a) -> int:
    fss = status.filesystems()
    devs = status.block_devices()
    arrays = status.raid_arrays()
    fc = watch.current_forecast(fss)
    trend = {r["target"]: r for r in fc if r["trend"] != "unknown"}
    ghosts = deleted.find(fss)
    warns = status.warnings(fss, arrays=arrays) + watch.warnings(fc) + deleted.warnings(ghosts)
    rc = 1 if any(w[0] == "crit" for w in warns) else 0
    if a.json:
        dump({"filesystems": fss, "devices": devs, "raid": arrays, "deleted": ghosts,
              "warnings": warns, "forecast": fc})
        return rc

    print(c(_("fs_title"), "bold"))
    print(f"  {_('col_mount'):<22} {_('col_type'):<6} {_('col_size'):>7} {_('col_used'):>10} "
          f"{_('col_avail'):>7}  {_('col_use'):<27} {_('col_inode'):>6}" + (f"  {_('col_trend')}" if trend else ""))
    for f in fss:
        ino = f"{f['inode_pct']:.0f}%" if f["inode_pct"] is not None else "-"
        ro = c(" ro", "dim") if f["readonly"] else ""
        print(f"  {f['target']:<22} {f['fstype']:<6} {human(f['size']):>7} {human(f['used']):>10} "
              f"{human(f['avail']):>7}  {bar(f['use_pct'])} {f['use_pct']:>5.1f}% "
              f"{c(f'{ino:>6}', pct_color(f['inode_pct']))}{_trend_cell(trend.get(f['target'])) if trend else ''}{ro}")

    kept = [f"{f['target']} {human(f['reserved'])}" for f in fss if f.get("reserved", 0) >= 1024**3]
    if kept:
        print("  " + c(_("fs_reserved", list=", ".join(kept)), "dim"))

    print(c("\n" + _("dev_title"), "bold"))
    for depth, d in status.flatten(devs):
        name = "  " * depth + ("└─" if depth else "") + d["name"]
        extra = (d.get("model") or "").strip()
        if d["type"] == "disk":
            extra += " " + ("HDD" if d.get("rota") else "SSD") + (f"/{d['tran']}" if d.get("tran") else "")
        mps = ", ".join(status.mountpoints(d))
        print(f"  {name:<30} {d['type']:<5} {human(d['size']):>7} {d.get('fstype') or '':<12} "
              f"{c(f'{mps:<14}', 'cyan')} {c(extra.strip(), 'dim')}")

    if arrays:
        print(c("\n" + _("raid_title"), "bold"))
        rc_col = {"ok": "green", "syncing": "yellow", "degraded": "red", "inactive": "red"}
        for ar in arrays:
            print(f"  {status.raid_row(ar):<48} {c(status.raid_label(ar), rc_col[status.raid_health(ar)])}")

    if ghosts:
        print(c("\n" + _("del_title"), "bold") + ("" if common.is_root() else "  " + c(_("del_own_only"), "dim")))
        for g in ghosts[:deleted.SHOW]:
            size = human(g['size'])
            print(f"  {c(f'{size:>7}', 'yellow')}  {deleted.holders(g):<28} {g['path']}")
            print(f"           {c(deleted.hint(g), 'cyan')}")

    print(c("\n" + _("warn_title"), "bold"))
    if not warns:
        print("  " + c(_("no_warnings"), "green"))
    for lvl, msg in warns:
        print("  " + c(("✖ " if lvl == "crit" else "⚠ ") + msg, "red" if lvl == "crit" else "yellow"))
    return rc


def cmd_usage(a) -> int:
    path = a.path or ("/" if common.DEMO else ".")
    if not common.DEMO and not os.path.isdir(path):
        print(c(_("not_a_dir", path=path), "red"))
        return 2
    if not a.json and sys.stderr.isatty():
        print(c(_("scanning", path=os.path.abspath(path)), "dim"), file=sys.stderr)
    r = usage.scan(path, top_files=a.top, one_fs=not a.all_fs, inodes=a.inodes)
    if a.json:
        r["entries"] = r["entries"][: a.top]
        dump(r)
        return 0
    total = r["total"] or 1
    fmt = i18n.num if a.inodes else human
    total_text = _("total_files", n=fmt(r["total"])) if a.inodes else _("total", size=fmt(r["total"]))
    print(c(f"{r['path']}  {total_text}", "bold"))
    for e in r["entries"][: a.top]:
        p = 100 * e["size"] / total
        name = e["name"] + ("/" if e["is_dir"] else "")
        tag = c("  " + _("other_fs"), "dim") if e["other_fs"] else ""
        print(f"  {fmt(e['size']):>{10 if a.inodes else 7}} {bar(p, 15)} {p:5.1f}%  {c(name, 'cyan') if e['is_dir'] else name}{tag}")
    if r["files"]:
        print(c("\n" + _("biggest_files"), "bold"))
        for f in r["files"]:
            print(f"  {human(f['size']):>7}  {f['path']}")
    if r["errors"]:
        print(c("\n" + _("unreadable", n=r["errors"]), "yellow"))
    return 0


def cmd_health(a) -> int:
    res = health.check_all()
    worst = max([{"fail": 2, "warn": 1}.get(r["status"], 0) for r in res] or [0])
    if a.json:
        dump(res)
        return worst
    colors = {"ok": "green", "warn": "yellow", "fail": "red", "unknown": "dim", "virtual": "dim"}
    for r in res:
        print(f"{c(r['device'], 'bold')}  {r['model']}  {human(r['size'])}   "
              f"{c(_('st_' + r['status']), colors[r['status']])}")
        bits = []
        if r["temp_c"] is not None:
            bits.append(_("h_temp", t=r["temp_c"]))
        if r["power_on_hours"] is not None:
            bits.append(_("h_hours", h=i18n.num(r['power_on_hours'])))
        if r["details"].get("percentage_used") is not None:
            bits.append(_("h_wear", p=r["details"]["percentage_used"]))
        if r["details"].get("written"):
            bits.append(_("h_written", size=human(r["details"]["written"])))
        if bits:
            print("   " + c(" · ".join(bits), "dim"))
        for i in r["issues"]:
            print("   " + c("• " + i, "yellow"))
    return worst


def cmd_clean(a) -> int:
    ts = clean.targets()
    if a.json:
        dump([t.to_dict() for t in ts])
        return 0
    selectable = [t for t in ts if t.available and t.steps]
    total = sum(t.size or 0 for t in selectable)
    print(c(_("clean_title"), "bold") + ("" if a.apply else "  " + c(_("clean_preview"), "dim")))
    for t in ts:
        if not t.available:
            print(f"  {'-':>7}  {c(f'{t.name:<28}', 'dim')} {' ' * 15} {c(t.note, 'dim')}")
            continue
        size = human(t.size) if t.size is not None else "?"
        col = "green" if t.steps else "dim"
        print(f"  {c(f'{size:>7}', col)}  {t.name:<28} {c(f'{t.id:<15}', 'cyan')} {c(t.note, 'dim')}")
        if a.verbose:
            print(f"           {c(t.desc, 'dim')}")
            for s in t.steps[:5]:
                print(f"           {c('$ ' + shlex.join(s), 'dim')}")
            if len(t.steps) > 5:
                print(f"           {c(_('clean_more', n=len(t.steps) - 5), 'dim')}")
    print(c("\n  " + _("clean_total", size=human(total)), "bold"))

    if not a.apply:
        print(c("  " + _("clean_hint"), "dim"))
        return 0
    unknown = set(a.targets) - {t.id for t in ts}
    if unknown:
        print(c(_("unknown_target", ids=", ".join(sorted(unknown))), "red"))
        return 2
    chosen = [t for t in selectable if not a.targets or t.id in a.targets]
    # dev-caches lives in your home and works without sudo; everything else needs root
    if any(t.needs_root for t in chosen) and not need_root(_("what_clean")):
        return 1
    ok, freed, ran = True, 0, 0
    for t in chosen:
        if not a.yes and not confirm("\n" + _("clean_ask", name=t.name, size=human(t.size))):
            continue
        done, got = history.clean_target(t)
        ok &= done
        freed, ran = freed + got, ran + 1
        kw = dict(name=t.name, size=human(t.size), log=common.log_path(), freed=human(got))
        if not done:
            print(c("\n" + _("clean_failed", **kw), "red"))
        else:
            print(c("\n" + _("clean_done_demo" if common.DEMO else "clean_done", **kw), "green"))
    if ran > 1 and not common.DEMO:
        print(c("\n" + _("clean_freed_total", freed=human(freed)), "bold"))
    return 0 if ok else 1


def _trend_cell(r) -> str:
    if not r:
        return ""
    col = "dim"
    if r["trend"] == "filling":
        col = "red" if r["days"] <= watch.CRIT_DAYS else "yellow" if r["days"] <= watch.WARN_DAYS else "dim"
    elif r["trend"] == "shrinking":
        col = "green"
    return "  " + c(watch.arrow(r), col)


def cmd_grow(a) -> int:
    props, notes = grow.proposals()
    if a.json:
        dump({"proposals": [p.to_dict() for p in props], "notes": notes})
        return 0
    for n in notes:
        print(c("• " + n, "yellow"))
    if not props:
        print(c(_("grow_none"), "green"))
        return 0
    for i, p in enumerate(props, 1):
        print(f"{c(f'[{i}]', 'bold')} {c('+' + human(p.gain), 'green')}  {p.desc}")
        for s in p.plan():
            print("      " + c("$ " + common.show(s), "dim"))
        if p.missing:
            print("      " + c(_("grow_missing", pkgs=" ".join(p.missing)), "yellow"))
    if a.apply is None:
        print(c("\n" + _("grow_hint"), "dim"))
        return 0
    if not 1 <= a.apply <= len(props):
        print(c(_("grow_bad_n", n=a.apply), "red"))
        return 2
    p = props[a.apply - 1]
    if p.missing:
        print(c(_("grow_install_first", pkgs=" ".join(p.missing)), "red"))
        return 1
    if not need_root(_("what_grow")):
        return 1
    print(c("\n" + _("grow_warning", dev=p.target), "yellow"))
    if ask(_("grow_type", dev=p.target)) != p.target:
        print(_("cancelled"))
        return 1
    common.log(f"GROW {p.kind} {p.target} gain={p.gain}")
    return 0 if common.execute(p.plan()) else 1


def cmd_reflect(a) -> int:
    if a.ignored or a.unignore:
        return _reflect_ignored(a)
    ns = reflect.notes()
    if a.ignore:
        bad = [i for i in a.ignore if not 1 <= i <= len(ns)]
        if bad:
            print(c(_("reflect_bad_n", n=bad[0]), "red"))
            return 2
        picked = [ns[i - 1] for i in dict.fromkeys(a.ignore)]
        reflect.ignore([n.key for n in picked])
        for n in picked:
            print(c(_("reflect_ignored", title=n.title), "green"))
        print(c(_("reflect_ignored_hint"), "dim"))
        return 0
    if a.json:
        dump([n.to_dict() for n in ns])
        return 0
    if a.apply:     # numbers given: straight to the questions
        return _reflect_apply(ns, a.apply)
    print(c(_("reflect_title"), "bold"))
    if not ns:
        print("  " + c(_("reflect_none"), "green"))
    for i, n in enumerate(ns, 1):
        size = human(n.size) if n.size is not None else ""
        print(f"\n  {c(f'[{i}]', 'bold')} {c(f'{size:>7}', 'yellow')}  {c(n.title, 'bold')}")
        print(f"                {c(n.detail, 'dim')}")
        print(f"                {c('$ ' + n.hint, 'cyan')}")
    hidden = len(reflect.ignored())
    if hidden:
        print(c("\n  " + _("reflect_hidden", n=hidden), "dim"))
    if a.apply is None or not ns:
        print(c("\n  " + _("reflect_footer"), "dim"))
        return 0
    try:
        picks = [int(x) for x in ask("\n" + _("reflect_pick")).replace(",", " ").split()]
    except ValueError:
        print(c(_("reflect_bad_n", n="?"), "red"))
        return 2
    return _reflect_apply(ns, picks)


def _reflect_ignored(a) -> int:
    keys = reflect.ignored()
    if a.unignore:
        bad = [i for i in a.unignore if not 1 <= i <= len(keys)]
        if bad:
            print(c(_("reflect_bad_n", n=bad[0]), "red"))
            return 2
        back = [keys[i - 1] for i in a.unignore]
        reflect.unignore(back)
        for k in back:
            print(c(_("reflect_unignored", what=k), "green"))
        return 0
    if a.json:
        dump(keys)
        return 0
    if not keys:
        print(_("reflect_nothing_ignored"))
    for i, k in enumerate(keys, 1):
        print(f"  {c(f'[{i}]', 'bold')} {k}")
    return 0


def _reflect_apply(ns, picks) -> int:
    bad = [i for i in picks if not 1 <= i <= len(ns)]
    if bad:
        print(c(_("reflect_bad_n", n=bad[0]), "red"))
        return 2
    ok = True
    for i in dict.fromkeys(picks):          # each once, in the order asked
        n = ns[i - 1]
        why = reflect.why_not(n)
        if why:
            print(c("\n" + _("reflect_not_now", i=i, title=n.title, why=why), "yellow"))
            continue
        print(f"\n{c(f'[{i}]', 'bold')} {c(n.title, 'bold')}" + (f"  ~{human(n.size)}" if n.size else ""))
        for s in n.steps:
            print("    " + c("$ " + common.show(s), "cyan"))
        if not confirm(_("reflect_ask")):
            continue
        done, got = history.reflect_note(n)
        ok &= done
        if done:
            msg = _("reflect_ran_demo", i=i, title=n.title) if common.DEMO else \
                _("reflect_ran", i=i, title=n.title, freed=human(got))
            print(c("\n" + msg, "green"))
        else:
            print(c("\n" + _("reflect_failed", i=i, title=n.title, log=common.log_path()), "red"))
    return 0 if ok else 1


def _watch_notify(what: str) -> int:
    if common.DEMO:
        print(_("notify_demo"))
        return 0
    if common.is_root():      # root has no desktop to talk to
        print(c(_("notify_root"), "red"))
        return 1
    if what == "off":
        if not notify.is_on():
            print(_("notify_not_on"))
            return 0
        if not notify.turn_off():
            return 1
        print(c("\n" + _("notify_off"), "green"))
        return 0
    if not common.have("notify-send"):
        print(c(_("notify_missing"), "red"))
        return 1
    if what == "test":
        ok = notify.send(_("notify_t_test"), _("notify_test"))
        print(c(_("notify_sent", n=1), "green") if ok else c(_("notify_failed"), "red"))
        return 0 if ok else 1
    if what == "on":
        if not notify.turn_on():
            return 1
        print(c("\n" + _("notify_on"), "green"))
    sent, failed = notify.check()
    if failed:
        print(c(_("notify_failed"), "red"))
        return 1
    print(_("notify_sent", n=sent) if sent else _("notify_quiet"))
    return 0


def cmd_watch(a) -> int:
    if a.notify:
        return _watch_notify(a.notify)
    if a.record or a.prom:
        # writers, for a timer or cron: they always exit 0, filling disks are reported, not failed on
        if common.DEMO and (a.record or a.prom != "-"):
            print(_("watch_demo_record"))
            return 0
        path = watch.history_path(for_write=a.record)
        if a.record:
            sample = watch.record(path=path, dirs=True)
            print(_("watch_recorded", n=len(sample["fs"]), path=path), file=sys.stderr if a.prom == "-" else sys.stdout)
        hist = watch.history(path)
        fss = status.filesystems()
        fc = watch.forecast(hist, fss)
        if a.prom:
            text = prom.render(fss, fc, status.raid_arrays(), samples=len(hist))
            if a.prom == "-":
                sys.stdout.write(text)
            else:
                prom.write(a.prom, text)
                print(_("watch_prom_written", path=a.prom))
        if a.record:
            for lvl, msg in watch.warnings(fc):
                print(("✖ " if lvl == "crit" else "⚠ ") + msg, file=sys.stderr)
        return 0
    samples = watch.history()
    fc = watch.explain(watch.forecast(samples))
    soon = [r for r in fc if r["days"] is not None and r["days"] <= a.days]
    if a.json:
        dump({"history": str(watch.history_path()), "samples": len(samples), "forecast": fc})
        return 1 if soon else 0
    print(c(_("watch_title", days=watch.WINDOW_DAYS), "bold") + "  " +
          c(_("watch_samples", n=len(samples), path=watch.history_path()), "dim"))
    if not samples:
        print("  " + c(_("watch_empty"), "yellow"))
        print("  " + c("$ sudo systemctl enable --now partition-therapist-watch.timer", "cyan"))
        print("  " + c(_("watch_empty_cron"), "dim"))
        return 0
    colors = {"filling": "yellow", "steady": "green", "shrinking": "green", "unknown": "dim"}
    for r in fc:
        col = "red" if r in soon else colors[r["trend"]]
        print(f"  {r['target']:<22} {r['use_pct']:>5.1f}%  {c(watch.describe(r), col)}")
        if r["grew"]:
            print(f"      {c(watch.grew_line(r['grew']), 'cyan')}")
    if not common.DEMO and watch.locked_out():
        print(c("\n  " + _("grew_needs_root"), "dim"))
    return 1 if soon else 0


def cmd_history(a) -> int:
    evs = history.events()
    back = history.came_back(evs)
    if a.json:
        dump({"events": evs, "came_back": back})
        return 0
    print(c(_("hist_title"), "bold"))
    if not evs:
        print("  " + _("hist_none"))
        return 0
    for e in evs[: a.top]:
        day = time.strftime("%Y-%m-%d %H:%M", time.localtime(e["t"]))
        size = human(e["freed"]) if e["freed"] is not None else "~" + human(e["est"])
        what = watch.tilde(e["key"]) if e["key"] else ", ".join(e["items"])
        tail = "" if e["ok"] else "  " + c(_("hist_failed"), "red")
        print(f"  {day}  {c(f'{size:>7}', 'green')}  {c(e['kind'].ljust(7), 'dim')}  {what}{tail}")
    if len(evs) > a.top:
        print("  " + c(_("hist_more", n=len(evs) - a.top), "dim"))
    print("\n  " + c(_("hist_total", n=len(evs), size=human(sum(e["freed"] or 0 for e in evs))), "bold"))
    if any(e["freed"] is None for e in evs):
        print("  " + c(_("hist_estimate"), "dim"))
    if back:
        print(c("\n" + _("hist_back_title"), "bold"))
        for r in back:
            rate = _("hist_rate", rate=human(r["per_day"])) if r["per_day"] else ""
            age = _("hist_today") if r["days"] < 1 else _("hist_days", days=round(r["days"]))
            size = human(r["size"])
            print(f"  {c(f'{size:>7}', 'yellow')}  {watch.tilde(r['key'])}  {c(age + rate, 'dim')}")
    return 0


def cmd_tui(_a) -> int:
    from .tui import main as tui_main
    return tui_main()


# ---------------------------------------------------------------- argparse

def cmd_help(a) -> int:
    if not a.topic:
        a.root.print_help()
        return 0
    if a.topic.lower() in ("ex", "eski", "eskisevgili", "eski-sevgili"):
        print(_("help_ex"))
        return 0
    sub = a.subs.get(a.topic)
    if sub is None:
        print(c(_("help_unknown", cmd=a.topic, cmds=", ".join(a.subs)), "red"))
        return 2
    sub.print_help()
    return 0


class _Help(argparse.RawDescriptionHelpFormatter):
    """Lists the commands without argparse's extra "COMMAND" line above them."""

    def _format_action(self, action):
        text = super()._format_action(action)
        if isinstance(action, argparse._SubParsersAction):
            text = text.split("\n", 1)[1]
        return text


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # python before 3.12 never translates the "argument KOMUT: " prefix; newer ones say "KOMUT: "
        if i18n.lang() == "tr":
            message = re.sub(r"^argument ([^:]+): ", r"\1: ", message)
        super().error(message)


def _argparse_speaks(lang: str) -> None:
    """argparse's own words ("usage:", "options", its errors) come from gettext; give them ours."""
    table = i18n.ARGPARSE_TR if lang == "tr" else {}
    argparse._ = lambda s: table.get(s, s)


def build_parser() -> argparse.ArgumentParser:
    _argparse_speaks(i18n.lang())
    # --lang / --demo work before or after the subcommand
    common_opts = _Parser(add_help=False)
    common_opts.add_argument("--lang", choices=i18n.LANGS, default=argparse.SUPPRESS, help=_("h_lang"))
    common_opts.add_argument("--demo", action="store_true", default=argparse.SUPPRESS, help=_("h_demo"))

    ap = _Parser(prog=PROG, description=_("app_desc"), parents=[common_opts],
                                 epilog=_("help_epilog"), formatter_class=_Help)
    ap.add_argument("--version", action="version", version=f"{PROG} {__version__}", help=_("h_version"))
    sub = ap.add_subparsers(dest="cmd", metavar=_("help_metavar"), title=_("help_commands"))
    subs: dict[str, argparse.ArgumentParser] = {}

    def add(name, help_key, fn):
        s = sub.add_parser(name, help=_(help_key), description=_(help_key), parents=[common_opts])
        s.set_defaults(fn=fn)
        subs[name] = s
        return s

    s = add("status", "h_status", cmd_status)
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("usage", "h_usage", cmd_usage)
    s.add_argument("path", nargs="?")
    s.add_argument("-n", "--top", type=int, default=15, help=_("h_top"))
    s.add_argument("--all-fs", action="store_true", help=_("h_allfs"))
    s.add_argument("-i", "--inodes", action="store_true", help=_("h_inodes"))
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("health", "h_health", cmd_health)
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("clean", "h_clean", cmd_clean)
    s.add_argument("targets", nargs="*", help=_("h_targets"))
    s.add_argument("--apply", action="store_true", help=_("h_apply_clean"))
    s.add_argument("-y", "--yes", action="store_true", help=_("h_yes"))
    s.add_argument("-v", "--verbose", action="store_true", help=_("h_verbose"))
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("grow", "h_grow", cmd_grow)
    s.add_argument("--apply", type=int, metavar="N", help=_("h_apply_grow"))
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("reflect", "h_reflect", cmd_reflect)
    g = s.add_mutually_exclusive_group()
    g.add_argument("--apply", nargs="*", type=int, metavar="N", help=_("h_reflect_apply"))
    g.add_argument("--ignore", nargs="+", type=int, metavar="N", help=_("h_ignore"))
    g.add_argument("--ignored", action="store_true", help=_("h_ignored"))
    g.add_argument("--unignore", nargs="+", type=int, metavar="N", help=_("h_unignore"))
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("watch", "h_watch", cmd_watch)
    s.add_argument("--record", action="store_true", help=_("h_record"))
    s.add_argument("--prom", metavar="FILE", help=_("h_prom"))
    s.add_argument("--notify", choices=("on", "off", "test", "check"), help=_("h_notify"))
    s.add_argument("--days", type=int, default=14, metavar="N", help=_("h_watch_days"))
    s.add_argument("--json", action="store_true", help=_("h_json"))

    s = add("history", "h_history", cmd_history)
    s.add_argument("-n", "--top", type=int, default=20, help=_("h_top"))
    s.add_argument("--json", action="store_true", help=_("h_json"))

    add("tui", "h_tui", cmd_tui)

    s = add("help", "h_help", cmd_help)
    s.add_argument("topic", nargs="?", metavar=_("help_metavar"))
    s.set_defaults(root=ap, subs=subs)
    return ap


def _pre_lang(argv: list[str]) -> str | None:
    """--lang must be known before the parser is built, so --help is translated too."""
    for i, x in enumerate(argv):
        if x == "--lang" and i + 1 < len(argv):
            return argv[i + 1]
        if x.startswith("--lang="):
            return x.split("=", 1)[1]
    return None


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    i18n.set_lang(_pre_lang(argv))
    a = build_parser().parse_args(argv)
    if getattr(a, "demo", False):
        from . import demo
        demo.install()
    try:
        if not getattr(a, "fn", None):
            if sys.stdout.isatty():
                return cmd_tui(a)
            return cmd_status(argparse.Namespace(json=False))
        return a.fn(a)
    except KeyboardInterrupt:
        print()
        return 130
