"""partition-therapist interactive terminal interface (standard library only: curses)."""
from __future__ import annotations

import curses
import locale
import os
import threading
import time

from . import clean, common, deleted, grow, health, i18n, reflect, status, usage, watch
from .common import human
from .i18n import _

TABS = ["tab_status", "tab_usage", "tab_health", "tab_clean", "tab_grow", "tab_reflect", "tab_watch"]
HELP = ["help_status", "help_usage", "help_status", "help_clean", "help_grow", "help_reflect", "help_status"]

GREEN, YELLOW, RED, CYAN, HEAD, SEL = range(1, 7)

NESTED = 3           # this many of the biggest directories show what is inside them
NESTED_PCT = 10      # and only if they are at least this much of the total


class Tab:
    def __init__(self):
        self.data = None
        self.loading = False
        self.error = None
        self.cursor = 0
        self.scroll = 0
        self.progress = 0


class App:
    def __init__(self, scr):
        self.scr = scr
        self.tab = 0
        self.tabs = [Tab() for _ in TABS]
        self.msg = ""
        self.msg_until = 0.0
        self.usage_path = "/" if common.DEMO else os.getcwd()
        self.usage_inodes = False
        self.clean_sel: set[str] = set()
        self.reflect_sel: set[str] = set()   # note titles
        self.loaders = [self._load_status, self._load_usage, lambda: health.check_all(),
                        lambda: clean.targets(), lambda: grow.proposals(), lambda: reflect.notes(),
                        self._load_watch]

    # ------------------------------------------------------------ data
    def _load_status(self):
        fss = status.filesystems()
        arrays = status.raid_arrays()
        fc = watch.current_forecast(fss)
        ghosts = deleted.find(fss)
        return {"fs": fss, "devs": status.block_devices(), "raid": arrays, "deleted": ghosts,
                "trend": {r["target"]: r for r in fc},
                "warns": status.warnings(fss, arrays=arrays) + watch.warnings(fc) + deleted.warnings(ghosts)}

    def _load_watch(self):
        fss = status.filesystems()
        samples = watch.history()
        return {"samples": samples, "path": watch.history_path(), "fs": fss,
                "fc": watch.explain(watch.forecast(samples, fss)) if samples else []}

    def _load_usage(self):
        t = self.tabs[1]
        return usage.scan(self.usage_path, top_files=10, inodes=self.usage_inodes,
                          progress=lambda n: setattr(t, "progress", n))

    def load(self, i: int):
        t = self.tabs[i]
        if t.loading:
            return
        t.loading, t.error, t.progress = True, None, 0

        def work():
            try:
                t.data = self.loaders[i]()
            except Exception as e:  # never take the interface down
                t.error = str(e)
            t.loading = False
            if i == 3 and t.data:  # drop selections that no longer exist
                valid = {x.id for x in t.data if x.available and x.steps}
                self.clean_sel &= valid
            if i == 5 and t.data is not None:
                self.reflect_sel &= {n.title for n in t.data if not reflect.why_not(n)}

        threading.Thread(target=work, daemon=True).start()

    def flash(self, msg: str, secs: float = 4):
        self.msg, self.msg_until = msg, time.time() + secs

    # ------------------------------------------------------------ drawing
    def put(self, y, x, text, attr=0):
        h, w = self.scr.getmaxyx()
        if 0 <= y < h and x < w - 1:
            try:
                self.scr.addnstr(y, x, text, w - 1 - x, attr)
            except curses.error:
                pass

    @staticmethod
    def pc(p):
        if p is None:
            return curses.A_DIM
        return curses.color_pair(RED if p >= 95 else YELLOW if p >= 85 else GREEN)

    @staticmethod
    def trend_attr(r):
        if not r or r["trend"] != "filling":
            return curses.color_pair(GREEN) if r and r["trend"] == "shrinking" else curses.A_DIM
        if r["days"] <= watch.CRIT_DAYS:
            return curses.color_pair(RED) | curses.A_BOLD
        return curses.color_pair(YELLOW) if r["days"] <= watch.WARN_DAYS else curses.A_DIM

    def bar(self, p, width=20):
        n = round(width * min(p or 0, 100) / 100)
        return [("█" * n, self.pc(p)), ("░" * (width - n), curses.A_DIM)]

    def lines(self) -> list[tuple[list, object]]:
        """Lines of the active tab: (segments, selectable key | None)."""
        t = self.tabs[self.tab]
        B, D = curses.A_BOLD, curses.A_DIM
        if t.error:
            return [([(_("error", e=t.error), curses.color_pair(RED))], None)]
        if t.data is None:
            extra = f" ({_('n_entries', n=t.progress)})" if t.progress else ""
            return [([(_("loading") + extra, D)], None)]
        L = []
        d = t.data

        if self.tab == 0:
            L.append(([(f"{_('col_mount'):<22} {_('col_type'):<6} {_('col_size'):>7} {_('col_used'):>10} {_('col_avail'):>7}  {_('col_use')}", B)], None))
            for f in d["fs"]:
                ino = f"inode {f['inode_pct']:.0f}%" if f["inode_pct"] is not None else ""
                L.append(([(f"{f['target']:<22} {f['fstype']:<6} {human(f['size']):>7} "
                             f"{human(f['used']):>10} {human(f['avail']):>7}  ", 0),
                           *self.bar(f["use_pct"]), (f" {f['use_pct']:5.1f}%  ", self.pc(f["use_pct"])),
                           (f"{watch.arrow(d['trend'].get(f['target'])):<11}", self.trend_attr(d["trend"].get(f["target"]))),
                           (ino, self.pc(f["inode_pct"]))], None))
            kept = [f"{f['target']} {human(f['reserved'])}" for f in d["fs"] if f.get("reserved", 0) >= 1024**3]
            if kept:
                L.append(([(_("fs_reserved", list=", ".join(kept)), D)], None))
            if d["warns"]:
                L.append(([], None))
                for lvl, m in d["warns"]:
                    L.append(([(("✖ " if lvl == "crit" else "⚠ ") + m,
                                curses.color_pair(RED if lvl == "crit" else YELLOW))], None))
            if d.get("deleted"):
                L.append(([], None))
                L.append(([(_("del_title"), B), ("" if common.is_root() else "  " + _("del_own_only"), D)], None))
                for g in d["deleted"][:deleted.SHOW]:
                    L.append(([(f"{human(g['size']):>7}  ", curses.color_pair(YELLOW)),
                               (f"{deleted.holders(g):<28} {g['path']}", 0)], None))
                    L.append(([("         " + deleted.hint(g), curses.color_pair(CYAN))], None))
            if d.get("raid"):
                L.append(([], None))
                L.append(([(_("raid_title"), B)], None))
                rc_col = {"ok": GREEN, "syncing": YELLOW, "degraded": RED, "inactive": RED}
                for ar in d["raid"]:
                    L.append(([(f"{status.raid_row(ar):<48} ", 0),
                               (status.raid_label(ar), curses.color_pair(rc_col[status.raid_health(ar)]) | B)], None))
            L.append(([], None))
            L.append(([(_("dev_title"), B)], None))
            for depth, dev in status.flatten(d["devs"]):
                name = "  " * depth + ("└─" if depth else "") + dev["name"]
                extra = (dev.get("model") or "").strip()
                if dev["type"] == "disk":
                    extra += " " + ("HDD" if dev.get("rota") else "SSD")
                L.append(([(f"{name:<30} {dev['type']:<5} {human(dev['size']):>7} {dev.get('fstype') or '':<12} ", 0),
                           (f"{', '.join(status.mountpoints(dev)):<14} ", curses.color_pair(CYAN)),
                           (extra, D)], None))

        elif self.tab == 1:
            counting = d.get("inodes")
            fmt = i18n.num if counting else human
            wide = 10 if counting else 7
            hdr = f"{d['path']}  " + (_("total_files", n=fmt(d["total"])) if counting
                                      else _("total", size=fmt(d["total"])))
            if t.loading:
                hdr += f"  ({_('scanning_n', n=t.progress)})"
            L.append(([(hdr, B)], None))
            L.append(([("..", curses.color_pair(CYAN))], ".."))
            total = d["total"] or 1
            for i, e in enumerate(d["entries"]):
                p = 100 * e["size"] / total
                name = e["name"] + ("/" if e["is_dir"] else "")
                seg = [(f"{fmt(e['size']):>{wide}} ", 0), *self.bar(p, 15), (f" {p:5.1f}%  ", 0),
                       (name, curses.color_pair(CYAN) if e["is_dir"] else 0)]
                if e["other_fs"]:
                    seg.append(("  " + _("other_fs"), D))
                L.append((seg, e))
                if i >= NESTED or p < NESTED_PCT:
                    continue
                kids = e.get("children") or []
                for j, kid in enumerate(kids):   # same scale as the parent's bar, so they nest
                    n = round(15 * kid["size"] / total)
                    L.append(([(f"{fmt(kid['size']):>{wide}} ", D), ("▒" * n, self.pc(p)), (" " * (15 - n), 0),
                               (f" {100 * kid['size'] / total:5.1f}%  ", D),
                               ("└─ " if j == len(kids) - 1 else "├─ ", D),
                               (kid["name"] + ("/" if kid["is_dir"] else ""), D)], None))
            if d["files"]:
                L.append(([], None))
                L.append(([(_("biggest_files"), B)], None))
                for f in d["files"]:
                    L.append(([(f"{human(f['size']):>7}  {f['path']}", 0)], None))
            if d["errors"]:
                L.append(([], None))
                L.append(([(_("unreadable", n=d["errors"]),
                             curses.color_pair(YELLOW))], None))

        elif self.tab == 2:
            names = {"ok": (_("st_ok"), GREEN), "warn": (_("st_warn"), YELLOW),
                     "fail": (_("st_fail"), RED), "unknown": (_("st_unknown"), 0),
                     "virtual": (_("st_virtual"), 0)}
            for r in d:
                label, col = names[r["status"]]
                L.append(([(f"{r['device']}  ", B), (f"{r['model']}  {human(r['size'])}   ", 0),
                           (label, curses.color_pair(col) | B)], None))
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
                    L.append(([("   " + " · ".join(bits), D)], None))
                for i in r["issues"]:
                    L.append(([("   • " + i, curses.color_pair(YELLOW))], None))
                L.append(([], None))

        elif self.tab == 3:
            for x in d:
                if not x.available:
                    L.append(([(f"    {'-':>7}  {x.name:<28} ", D), (x.note, D)], None))
                    continue
                usable = bool(x.steps)
                on = x.id in self.clean_sel
                box = "[x]" if on else "[ ]" if usable else "   "
                size = human(x.size) if x.size is not None else "?"
                L.append(([(f"{box} ", B), (f"{size:>7}  ", curses.color_pair(GREEN) if usable else D),
                           (f"{x.name:<28} ", 0 if usable else D), (x.note, D)], x if usable else None))
                L.append(([(f"              {x.desc}", D)], None))

        elif self.tab == 4:
            props, notes = d
            for n in notes:
                L.append(([("• " + n, curses.color_pair(YELLOW))], None))
            if not props:
                L.append(([(_("grow_none"), curses.color_pair(GREEN))], None))
            for i, p in enumerate(props, 1):
                if notes or i > 1:
                    L.append(([], None))
                L.append(([(f"[{i}] ", B), ("+" + human(p.gain) + "  ", curses.color_pair(GREEN) | B),
                           (p.desc, 0)], p))
                L += [(segs, None) for segs in self.grow_bars(p)]
                for s in p.plan():
                    L.append(([("      $ " + common.show(s), D)], None))
                if p.missing:
                    L.append(([("      " + _("grow_missing", pkgs=" ".join(p.missing)),
                                curses.color_pair(YELLOW))], None))

        elif self.tab == 5:
            if not d:
                L.append(([(_("reflect_none"), curses.color_pair(GREEN))], None))
            for n in d:
                size = human(n.size) if n.size is not None else ""
                why = reflect.why_not(n)
                on = n.title in self.reflect_sel
                box = "[x]" if on else "[ ]" if not why else "   "
                L.append(([(f"{box} ", B), (f"{size:>7}  ", curses.color_pair(YELLOW)), (n.title, B if not why else 0)],
                          None if why else n))
                L.append(([("              " + n.detail, D)], None))
                if why and why != n.detail:
                    L.append(([("              " + why, curses.color_pair(YELLOW))], None))
                L.append(([("              $ " + n.hint, curses.color_pair(CYAN))], None))
                L.append(([], None))
            L.append(([(_("reflect_footer_tui"), D)], None))

        elif self.tab == 6:
            L.append(([(_("watch_title", days=watch.WINDOW_DAYS), B),
                       ("  " + _("watch_samples", n=len(d["samples"]), path=d["path"]), D)], None))
            L.append(([], None))
            if not d["samples"]:
                L.append(([(_("watch_empty"), curses.color_pair(YELLOW))], None))
                L.append(([("$ sudo systemctl enable --now partition-therapist-watch.timer",
                            curses.color_pair(CYAN))], None))
                L.append(([(_("watch_empty_cron"), D)], None))
            current = min(t.cursor, len(d["fc"]) - 1)
            for i, (f, r) in enumerate(zip(d["fs"], d["fc"])):
                L.append(([(f"{r['target']:<22} ", B), (f"{r['use_pct']:5.1f}%  ", self.pc(r["use_pct"])),
                           (watch.describe(r), self.trend_attr(r))], r))
                if r["grew"]:
                    L.append(([("    " + watch.grew_line(r["grew"]), curses.color_pair(CYAN))], None))
                if i == current:         # one picture at a time: the one under the cursor
                    L += [(segs, None) for segs in self.watch_chart(d["samples"], f, r)]
        return L

    def watch_chart(self, samples, f, r) -> list[list]:
        h, w = self.scr.getmaxyx()
        rows = watch.chart(samples, f, r["rate"], width=min(88, w - 10), height=max(4, min(10, h - 14)))
        if not rows:
            return []
        D = curses.A_DIM
        marks = {0: "100%", len(rows) // 2: "50%", len(rows) - 1: "0%"}
        out = [[(f"{marks.get(i, ''):>5} ", D), ("│", D), (past, curses.color_pair(CYAN)),
                (ahead, self.trend_attr(r))] for i, (past, ahead) in enumerate(rows)]
        past, ahead = map(len, rows[0])
        ago, today = _("chart_ago", n=watch.WINDOW_DAYS), _("chart_today")
        out.append([("      └" + "─" * (past - 1) + "┴" + "─" * ahead, D)])
        out.append([("       " + ago + today.rjust(past - len(ago)) +
                     _("chart_ahead", n=watch.AHEAD_DAYS).rjust(ahead), D)])
        return out + [[]]

    def grow_bars(self, p) -> list[list]:
        """What the target looks like now and what it would look like after."""
        rows = grow.bars(p, min(50, self.scr.getmaxyx()[1] - 28))
        if not rows:
            return []
        green, D = curses.color_pair(GREEN), curses.A_DIM
        labels = (_("grow_now"), _("grow_after"))
        pad = max(map(len, labels))
        out = [[(f"      {label:<{pad}}  ", D), ("▒" * o, D), ("█" * t, green), ("░" * u, D),
                (f"  {human(size)}", curses.A_BOLD)]
               for label, (o, t, u, size) in zip(labels, rows)]
        legend = [(" " * (pad + 8), D), ("■ ", green), (p.target, D)]
        if rows[0][0]:
            legend.append(("   ▒ " + _("grow_others"), D))
        legend.append(("   ░ " + _("grow_unused"), D))
        return out + [legend]

    def pinned(self) -> tuple[str, int] | None:
        """The running total of what is picked. Stays above the footer however long the list is."""
        d = self.tabs[self.tab].data
        if not d or self.tab not in (3, 5):
            return None
        if self.tab == 3:
            key, picked = "selected", [x for x in d if x.id in self.clean_sel]
        else:
            key, picked = "selected_notes", [n for n in d if n.title in self.reflect_sel]
        text = _(key, n=len(picked), size=human(sum(x.size or 0 for x in picked)))
        return text, curses.color_pair(GREEN) | curses.A_BOLD if picked else curses.A_DIM

    def draw(self):
        self.scr.erase()
        h, w = self.scr.getmaxyx()
        # title bar and tabs
        who = _("who_root") if common.is_root() else _("who_user")
        demo = " · demo" if common.DEMO else ""
        self.put(0, 0, f" partition-therapist · {who}{demo} · {i18n.lang()} ".ljust(w),
                 curses.color_pair(HEAD) | curses.A_BOLD)
        x = 1
        for i, name in enumerate(TABS):
            label = f" {i + 1} {_(name)} "
            self.put(1, x, label, curses.A_REVERSE | curses.A_BOLD if i == self.tab else curses.A_DIM)
            x += len(label) + 1

        t = self.tabs[self.tab]
        L = self.lines()
        sel = [i for i, (_s, k) in enumerate(L) if k is not None]
        t.cursor = max(0, min(t.cursor, len(sel) - 1)) if sel else 0
        cur_line = sel[t.cursor] if sel else -1

        pin = self.pinned()
        body_h = max(1, h - 4 - bool(pin))
        if cur_line >= 0:
            # an item is its line and the details under it; show all of it if it fits
            end = (sel[t.cursor + 1] if t.cursor + 1 < len(sel) else len(L)) - 1
            if end >= t.scroll + body_h:
                t.scroll = end - body_h + 1
            t.scroll = min(t.scroll, cur_line)
        t.scroll = max(0, min(t.scroll, max(0, len(L) - body_h)))

        for row, idx in enumerate(range(t.scroll, min(len(L), t.scroll + body_h))):
            segs, _k = L[idx]
            y, cx = row + 3, 1
            if idx == cur_line:
                self.put(y, 0, " " * (w - 1), curses.color_pair(SEL))
            for text, attr in segs:
                self.put(y, cx, text, (curses.color_pair(SEL) | curses.A_BOLD) if idx == cur_line else attr)
                cx += len(text)

        if pin:
            self.put(h - 2, 1, *pin)
        foot = self.msg if time.time() < self.msg_until else f" {_(HELP[self.tab])} · {_('help_common')}"
        self.put(h - 1, 0, foot.ljust(w), curses.A_REVERSE)
        self.scr.refresh()

    # ------------------------------------------------------------ dialogs
    def dialog(self, lines: list[str], require: str | None = None) -> bool:
        h, w = self.scr.getmaxyx()
        room = max(1, h - (5 if require else 4))
        if len(lines) > room:     # the question has to stay on the screen
            lines = lines[:room - 1] + [_("dialog_more", n=len(lines) - room + 1)]
        bw = min(w - 4, max(len(s) for s in lines + [require or ""]) + 6)
        bw = max(bw, 40)
        bh = len(lines) + (5 if require else 4)
        y0, x0 = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        win = curses.newwin(bh, bw, y0, x0)
        win.keypad(True)
        win.bkgd(" ", curses.color_pair(HEAD))
        win.box()
        for i, s in enumerate(lines):
            win.addnstr(1 + i, 2, s, bw - 4)
        if require:
            win.addnstr(len(lines) + 2, 2, _("type_to_confirm", dev=require), bw - 4, curses.A_BOLD)
            curses.echo()
            curses.curs_set(1)
            try:
                typed = win.getstr(len(lines) + 3, 2, 60).decode(errors="ignore").strip()
            finally:
                curses.noecho()
                curses.curs_set(0)
            return typed == require
        win.addnstr(len(lines) + 2, 2, _("continue_q", yn=_("yn")), bw - 4, curses.A_BOLD)
        win.refresh()
        while True:
            k = win.getch()
            if k in (ord("e"), ord("E"), ord("y"), ord("Y")):
                return True
            if k in (ord("h"), ord("H"), ord("n"), ord("N"), 27, 10, 13, ord("q")):
                return False

    def prompt(self, label: str, initial: str = "") -> str | None:
        h, w = self.scr.getmaxyx()
        self.put(h - 1, 0, (label + initial).ljust(w), curses.A_REVERSE)
        curses.echo()
        curses.curs_set(1)
        self.scr.timeout(-1)
        try:
            s = self.scr.getstr(h - 1, len(label), w - len(label) - 2).decode(errors="ignore").strip()
        finally:
            curses.noecho()
            curses.curs_set(0)
            self.scr.timeout(250)
        return s or None

    def run_steps(self, title: str, steps: list[list[str]], run=None):
        """Suspends curses and runs the commands (or `run`) where the user can see them."""
        curses.def_prog_mode()
        curses.endwin()
        print(f"\n=== {title} ===")
        ok = run() if run else common.execute(steps)
        print("\n" + _("done_enter" if ok else "fail_enter"), end="", flush=True)
        try:
            input()
        except EOFError:
            pass
        curses.reset_prog_mode()
        self.scr.clear()
        return ok

    # ------------------------------------------------------------ actions
    def current(self):
        L = self.lines()
        keys = [k for _s, k in L if k is not None]
        t = self.tabs[self.tab]
        return keys[t.cursor] if keys and t.cursor < len(keys) else None

    def usage_go(self, path: str):
        path = os.path.abspath(os.path.expanduser(path))
        if not common.DEMO and not os.path.isdir(path):
            self.flash(" " + _("not_a_dir", path=path))
            return
        self.usage_path = path
        t = self.tabs[1]
        t.data, t.cursor, t.scroll = None, 0, 0
        self.load(1)

    def apply_clean(self):
        d = self.tabs[3].data or []
        chosen = [x for x in d if x.id in self.clean_sel]
        if not chosen:
            self.flash(_("pick_first"))
            return
        if any(x.needs_root for x in chosen) and not common.is_root():
            self.flash(_("tui_root", what=_("what_clean")))
            return
        total = sum(x.size or 0 for x in chosen)
        lines = [_("will_clean"), ""] + \
                [f"  • {x.name} (~{human(x.size)})" for x in chosen] + ["", _("total_approx", size=human(total))]
        if not self.dialog(lines):
            return
        steps = [s for x in chosen for s in x.steps]
        common.log("CLEAN " + ",".join(x.id for x in chosen) + f" est={total}")
        self.run_steps(_("what_clean"), steps)
        self.clean_sel.clear()
        self.reload_all()

    def apply_reflect(self):
        chosen = [n for n in (self.tabs[5].data or []) if n.title in self.reflect_sel]
        if not chosen:
            self.flash(_("pick_first"))
            return
        lines = [_("reflect_will"), ""]
        for n in chosen:
            lines.append(f"  • {n.title}" + (f" (~{human(n.size)})" if n.size else ""))
            lines += [f"      $ {common.show(s)}" for s in n.steps]
        if not self.dialog(lines):
            return
        common.log("REFLECT " + ",".join(n.kind for n in chosen) + f" est={sum(n.size or 0 for n in chosen)}")
        self.run_steps(_("tab_reflect"), [s for n in chosen for s in n.steps],
                       run=lambda: all(reflect.execute(n) for n in chosen))
        self.reflect_sel.clear()
        self.reload_all()

    def apply_grow(self):
        p = self.current()
        if p is None:
            return
        if p.missing:
            self.flash(_("install_first", pkgs=" ".join(p.missing)))
            return
        if not common.is_root():
            self.flash(_("tui_root", what=_("what_grow")))
            return
        lines = [p.desc, "", _("commands")] + ["  $ " + common.show(s) for s in p.plan()] + \
                ["", _("grow_warning", dev=p.target)]
        if not self.dialog(lines, require=p.target):
            self.flash(" " + _("cancelled"))
            return
        common.log(f"GROW {p.kind} {p.target} gain={p.gain}")
        self.run_steps(_("what_grow"), p.plan())
        self.reload_all()

    def reload_all(self):
        for i, t in enumerate(self.tabs):
            if t.data is not None or i == self.tab:
                t.data = None
                self.load(i)

    def key(self, k) -> bool:
        t = self.tabs[self.tab]
        if k in (ord("q"), 27):
            return False
        if ord("1") <= k <= ord(str(len(TABS))):
            self.tab = k - ord("1")
        elif k in (9, curses.KEY_RIGHT):
            self.tab = (self.tab + 1) % len(TABS)
        elif k in (curses.KEY_BTAB, curses.KEY_LEFT):
            self.tab = (self.tab - 1) % len(TABS)
        elif k in (curses.KEY_UP, ord("k")):
            t.cursor = max(0, t.cursor - 1)
        elif k in (curses.KEY_DOWN, ord("j")):
            t.cursor += 1
        elif k == curses.KEY_PPAGE:
            t.cursor = max(0, t.cursor - 10)
        elif k == curses.KEY_NPAGE:
            t.cursor += 10
        elif k == curses.KEY_HOME:
            t.cursor = 0
        elif k == curses.KEY_END:
            t.cursor = 10**9
        elif k == ord("r"):
            t.data = None
            self.load(self.tab)
        elif k == ord("L"):
            i18n.set_lang("tr" if i18n.lang() == "en" else "en")
            for i in (2, 3, 4, 5):  # these carry translated text inside their data
                if self.tabs[i].data is not None:
                    self.tabs[i].data = None
                    self.load(i)
        elif self.tab == 1:
            if k == ord("i"):     # bytes <-> number of files
                self.usage_inodes = not self.usage_inodes
                self.usage_go(self.usage_path)
            elif k in (10, 13, curses.KEY_ENTER):
                e = self.current()
                if e == "..":
                    self.usage_go(os.path.dirname(self.usage_path))
                elif e and e["is_dir"] and not e["other_fs"]:
                    self.usage_go(e["path"])
            elif k in (curses.KEY_BACKSPACE, 127, 8, ord("h")):
                self.usage_go(os.path.dirname(self.usage_path))
            elif k == ord("/"):
                p = self.prompt(_("path_prompt"))
                if p:
                    self.usage_go(p)
        elif self.tab == 3:
            if k == ord(" "):
                x = self.current()
                if x:
                    self.clean_sel ^= {x.id}
                    t.cursor += 1
            elif k == ord("a"):
                self.apply_clean()
        elif self.tab == 4 and k in (ord("a"), 10, 13, curses.KEY_ENTER):
            self.apply_grow()
        elif self.tab == 5:
            if k == ord(" "):
                n = self.current()
                if n:
                    self.reflect_sel ^= {n.title}
                    t.cursor += 1
            elif k == ord("a"):
                self.apply_reflect()
            elif k == ord("i"):
                n = self.current()
                if n:
                    reflect.ignore([n.key])
                    self.reflect_sel.discard(n.title)
                    t.data = [x for x in t.data if x.key != n.key]
                    self.flash(" " + _("reflect_ignored", title=n.title))

        if self.tabs[self.tab].data is None and not self.tabs[self.tab].loading:
            self.load(self.tab)
        return True

    def loop(self):
        self.load(0)
        while True:
            self.draw()
            k = self.scr.getch()
            if k == -1:
                continue
            if k == curses.KEY_RESIZE:
                continue
            if not self.key(k):
                return


def _main(scr):
    curses.curs_set(0)
    curses.use_default_colors()
    for pair, fg, bg in ((GREEN, curses.COLOR_GREEN, -1), (YELLOW, curses.COLOR_YELLOW, -1),
                         (RED, curses.COLOR_RED, -1), (CYAN, curses.COLOR_CYAN, -1),
                         (HEAD, curses.COLOR_BLACK, curses.COLOR_CYAN),
                         (SEL, curses.COLOR_BLACK, curses.COLOR_WHITE)):
        curses.init_pair(pair, fg, bg)
    scr.keypad(True)
    scr.timeout(250)  # redraw periodically while background loads finish
    App(scr).loop()


def main() -> int:
    locale.setlocale(locale.LC_ALL, "")
    os.environ.setdefault("ESCDELAY", "50")
    curses.wrapper(_main)
    return 0
