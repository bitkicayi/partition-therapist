"""Session notes: things worth thinking about, with the reason and the command.

Unlike `clean`, nothing here is ever executed. These are judgement calls (an environment
someone may still need, a browser that is still open, a kernel kept as a fallback), so the
therapist only points at them.
"""
from __future__ import annotations

import calendar
import hashlib
import os
import re
import shlex
import time
from collections import defaultdict
from dataclasses import asdict, dataclass

from .common import du_bytes, have, parse_size, run, user_home
from .i18n import _

MIN_ENV = 300 * 1024**2        # venvs / node_modules worth mentioning
MIN_CACHE = 200 * 1024**2      # app caches worth mentioning
MIN_DOWNLOAD = 100 * 1024**2
MIN_TRASH = 100 * 1024**2
SCAN_DEPTH = 6
MIN_DUP = 50 * 1024**2         # duplicate files smaller than this aren't worth the hashing
MIN_LOG = 500 * 1024**2
MIN_GAME = 1024**3
GAME_IDLE_DAYS = 180
IMAGE_IDLE_DAYS = 90
LOG_DIR = "/var/log"           # tests point this elsewhere
STEAM_LIBS = [".local/share/Steam/steamapps", ".steam/steam/steamapps",
              ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"]
LOCKS = ("requirements-lock.txt", "requirements.txt", "uv.lock", "poetry.lock", "Pipfile.lock",
         "pyproject.toml", "package-lock.json", "yarn.lock", "pnpm-lock.yaml")
NVIDIA_VERSION = "/proc/driver/nvidia/version"   # tests point this elsewhere

# (name, process name for pgrep -x, cache dirs relative to home)
APP_CACHES = [
    ("Brave", "brave", [".cache/BraveSoftware"]),
    ("Chrome", "chrome", [".cache/google-chrome"]),
    ("Chromium", "chromium", [".cache/chromium", "snap/chromium/common/.cache"]),
    ("Firefox", "firefox", [".cache/mozilla/firefox", "snap/firefox/common/.cache"]),
    ("Spotify", "spotify", [".cache/spotify", ".var/app/com.spotify.Client/cache"]),
    ("VS Code", "code", [".config/Code/Cache", ".config/Code/CachedData", ".config/Code/CachedExtensionVSIXs"]),
    ("Slack", "slack", [".config/Slack/Cache", ".config/Slack/Code Cache"]),
    ("Discord", "Discord", [".config/discord/Cache", ".config/discord/Code Cache"]),
    ("Claude", "claude", [".config/Claude/Cache", ".config/Claude/Code Cache"]),
]


@dataclass
class Note:
    kind: str          # env | app-cache | download | trash | kernels | flatpak-gl | platformio
                       # | duplicate | steam | log | docker
    title: str
    size: int | None
    detail: str
    hint: str          # a command, shown and never run

    def to_dict(self):
        return asdict(self)


def _days(path: str) -> int:
    try:
        return int((time.time() - os.stat(path).st_mtime) // 86400)
    except OSError:
        return 0


def _tilde(path: str, home: str) -> str:
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def walk_home(home: str, depth: int = SCAN_DEPTH, big: list | None = None):
    """Yields (venvs, node_modules dirs, platformio.ini files) under home.
    Hidden directories are skipped, except a hidden venv such as .venv.
    If `big` is a list, (path, size) of files of at least MIN_DUP bytes are added to it."""
    venvs, nodes, pios = [], [], []
    stack = [(home, 0)]
    while stack:
        d, lvl = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_symlink():
                    continue
                if e.is_file():
                    if e.name == "platformio.ini":
                        pios.append(e.path)
                    elif big is not None:
                        size = e.stat().st_size
                        if size >= MIN_DUP:
                            big.append((e.path, size))
                if not e.is_dir():
                    continue
            except OSError:
                continue
            if os.path.exists(os.path.join(e.path, "pyvenv.cfg")):
                venvs.append(e.path)
            elif e.name == "node_modules":
                nodes.append(e.path)
            elif not e.name.startswith(".") and lvl + 1 < depth:
                stack.append((e.path, lvl + 1))
    return venvs, nodes, pios


def _env_notes(home, venvs, nodes) -> list[Note]:
    out = []
    for path, key in [(v, "r_venv") for v in venvs] + [(n, "r_node") for n in nodes]:
        size = du_bytes(path)
        if size < MIN_ENV:
            continue
        parent = os.path.dirname(path)
        lock = next((f for f in LOCKS if os.path.exists(os.path.join(parent, f))), None)
        detail = _("r_env_detail", days=_days(path)) + " · " + (
            _("r_env_lock", lock=lock) if lock else _("r_env_nolock"))
        if key == "r_venv" and not lock:
            hint = (f"uv pip freeze --python {shlex.quote(path)}/bin/python > "
                    f"{shlex.quote(parent)}/requirements-lock.txt && rm -rf {shlex.quote(path)}")
        else:
            hint = f"rm -rf {shlex.quote(path)}"
        out.append(Note("env", _(key, path=_tilde(path, home)), size, detail, hint))
    return out


def _running(proc: str) -> bool:
    return run(["pgrep", "-x", proc]).returncode == 0


def _app_cache_notes(home) -> list[Note]:
    out = []
    for app, proc, rels in APP_CACHES:
        dirs = [os.path.join(home, r) for r in rels if os.path.isdir(os.path.join(home, r))]
        size = sum(du_bytes(d) for d in dirs)
        if size < MIN_CACHE:
            continue
        running = _running(proc)
        out.append(Note("app-cache", _("r_app_cache", app=app), size,
                        _("r_app_running" if running else "r_app_closed", app=app),
                        "rm -rf " + " ".join(shlex.quote(d) for d in dirs)))
    return out


def downloads_dir(home: str) -> str:
    try:
        with open(os.path.join(home, ".config/user-dirs.dirs")) as f:
            m = re.search(r'^XDG_DOWNLOAD_DIR="(.+)"', f.read(), re.M)
        if m:
            return m.group(1).replace("$HOME", home)
    except OSError:
        pass
    return os.path.join(home, "Downloads")


def _download_notes(home) -> list[Note]:
    d = downloads_dir(home)
    out = []
    try:
        entries = list(os.scandir(d))
    except OSError:
        return out
    for e in entries:
        try:
            if not e.is_file(follow_symlinks=False):
                continue
            size = e.stat(follow_symlinks=False).st_blocks * 512
        except OSError:
            continue
        if size >= MIN_DOWNLOAD:
            out.append(Note("download", _("r_download", name=e.name), size,
                            _("r_download_detail", days=_days(e.path), dir=_tilde(d, home)),
                            f"rm {shlex.quote(e.path)}"))
    return out


def _trash_notes(home) -> list[Note]:
    t = os.path.join(home, ".local/share/Trash")
    size = du_bytes(t) if os.path.isdir(t) else 0
    if size < MIN_TRASH:
        return []
    return [Note("trash", _("r_trash"), size, _("r_trash_detail"), "gio trash --empty")]


_KVER = re.compile(r"(\d+\.\d+\.\d+-\d+)")


def _kernel_notes() -> list[Note]:
    q = run(["dpkg-query", "-W", "-f", "${Package}\t${Status}\t${Installed-Size}\n", "linux-image-[0-9]*"])
    running = os.uname().release
    spare = []
    for ln in q.stdout.splitlines():
        cols = ln.split("\t")
        if len(cols) == 3 and cols[1].endswith(" installed") and running not in cols[0]:
            spare.append((cols[0], int(cols[2] or 0) * 1024))
    if len(spare) < 2:
        return []
    oldest = sorted(p for p, _s in spare)[:-1]
    vers = [m.group(1) for p in oldest if (m := _KVER.search(p))]
    return [Note("kernels", _("r_kernels", n=len(spare)), sum(s for _p, s in spare),
                 _("r_kernels_detail", list=", ".join(_KVER.search(p).group(1) for p, _s in spare)),
                 "sudo apt purge " + " ".join(f"'linux-*{v}*'" for v in vers))]


def _flatpak_gl_notes() -> list[Note]:
    if not have("flatpak"):
        return []
    try:
        with open(NVIDIA_VERSION) as f:
            m = re.search(r"(\d+\.\d+(?:\.\d+)?)", f.read())
    except OSError:
        return []
    if not m:
        return []
    ver = m.group(1)
    listed = run(["flatpak", "list", "--columns=application"]).stdout.split()
    apps = run(["flatpak", "list", "--app", "--columns=application"]).stdout.split()
    if not apps or f"org.freedesktop.Platform.GL.nvidia-{ver.replace('.', '-')}" in listed:
        return []
    return [Note("flatpak-gl", _("r_flatpak_gl", v=ver), None, _("r_flatpak_gl_detail"), "flatpak update")]


def _platformio_notes(home, pios) -> list[Note]:
    pdir = os.path.join(home, ".platformio/platforms")
    try:
        installed = sorted(os.listdir(pdir))
    except OSError:
        return []
    used = set()
    for ini in pios:
        try:
            with open(ini, errors="ignore") as f:
                used |= {m.split("@")[0].strip() for m in
                         re.findall(r"^\s*platform\s*=\s*(\S+)", f.read(), re.M)}
        except OSError:
            pass
    pio = os.path.join(home, ".platformio/penv/bin/pio")
    pio = pio if os.path.exists(pio) else "pio"
    out = []
    for name in sorted({p.split("@")[0] for p in installed} - used):
        out.append(Note("platformio", _("r_pio", name=name), None, _("r_pio_detail"),
                        f"{_tilde(pio, home)} pkg uninstall -g -p {name} && {_tilde(pio, home)} system prune -f"))
    return out


def _hash(path: str, head_only: bool = False) -> str | None:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            if head_only:
                h.update(f.read(1024**2))
                f.seek(-min(1024**2, os.fstat(f.fileno()).st_size), os.SEEK_END)
                h.update(f.read())
            else:
                for chunk in iter(lambda: f.read(4 * 1024**2), b""):
                    h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def duplicates(files: list[tuple[str, int]]) -> list[list[str]]:
    """Groups of identical files, oldest first: same size, then the same first and last MiB,
    then the same full hash. Hard links to one inode count once; deleting one frees nothing."""
    names = {}   # one name per inode: the shortest, so the answer doesn't depend on directory order
    for path, size in files:
        try:
            st = os.stat(path)
        except OSError:
            continue
        key = (st.st_dev, st.st_ino)
        if key not in names or (len(path), path) < (len(names[key][0]), names[key][0]):
            names[key] = (path, size)
    by_size = defaultdict(list)
    for path, size in names.values():
        by_size[size].append(path)
    groups = []
    for paths in by_size.values():
        if len(paths) < 2:
            continue
        ends = defaultdict(list)
        for p in paths:
            if (h := _hash(p, head_only=True)) is not None:
                ends[h].append(p)
        for cand in ends.values():
            if len(cand) < 2:
                continue
            full = defaultdict(list)
            for p in cand:
                if (h := _hash(p)) is not None:
                    full[h].append(p)
            groups += [sorted(g, key=lambda p: (os.stat(p).st_mtime, p)) for g in full.values() if len(g) > 1]
    return groups


def _dup_notes(home, files) -> list[Note]:
    out = []
    for g in duplicates(files):
        size = os.stat(g[0]).st_size
        extra = g[1:]
        out.append(Note("duplicate", _("r_dup", name=os.path.basename(g[0]), n=len(g)), size * len(extra),
                        _("r_dup_detail", keep=_tilde(g[0], home),
                          copies=", ".join(_tilde(p, home) for p in extra)),
                        "rm " + " ".join(shlex.quote(p) for p in extra)))
    return out


def _acf(text: str, key: str) -> str | None:
    m = re.search(rf'"{key}"\s+"([^"]*)"', text)
    return m.group(1) if m else None


def _steam_notes(home) -> list[Note]:
    out, now = [], time.time()
    for rel in STEAM_LIBS:
        lib = os.path.join(home, rel)
        if not os.path.isdir(lib) or os.path.islink(lib):
            continue
        for name in sorted(os.listdir(lib)):
            if not (name.startswith("appmanifest_") and name.endswith(".acf")):
                continue
            try:
                with open(os.path.join(lib, name), errors="ignore") as f:
                    text = f.read()
            except OSError:
                continue
            size = int(_acf(text, "SizeOnDisk") or 0)
            last = int(_acf(text, "LastPlayed") or 0)
            if size < MIN_GAME:
                continue
            days = int((now - last) // 86400) if last else None
            if days is not None and days < GAME_IDLE_DAYS:
                continue
            appid = _acf(text, "appid") or name[12:-4]
            game = _acf(text, "name") or appid
            out.append(Note("steam", _("r_game", name=game), size,
                            _("r_game_detail", days=days) if days is not None else _("r_game_never"),
                            f"steam steam://uninstall/{appid}"))
        break   # the same library is often reachable by several of these paths
    return out


def _log_notes(home) -> list[Note]:
    out = []
    for root in (LOG_DIR, home):
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x != "journal"
                       and not os.path.islink(os.path.join(d, x))]
            if d.count(os.sep) - root.count(os.sep) >= 3:
                dirs[:] = []
            for fn in files:
                if root == home and not fn.endswith(".log"):
                    continue
                p = os.path.join(d, fn)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                size = st.st_blocks * 512
                if size >= MIN_LOG:
                    sudo = "" if os.access(p, os.W_OK) else "sudo "
                    out.append(Note("log", _("r_log", path=_tilde(p, home)), size, _("r_log_detail"),
                                    f"{sudo}tail -n 20 {shlex.quote(p)}; {sudo}truncate -s 0 {shlex.quote(p)}"))
    return out


def _ts(js: str) -> float | None:
    """A docker timestamp as JSON ("2026-12-06T04:38:00.83Z") to epoch; docker's zero time is None."""
    v = js.strip().strip('"')
    if not v or v.startswith("0001-"):
        return None
    try:
        return calendar.timegm(time.strptime(v[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return None


def _docker_notes() -> list[Note]:
    """Images no container uses (not even a stopped one) that arrived on this machine over
    IMAGE_IDLE_DAYS ago. Arrived, not built: a 2020 image pulled yesterday is not idle,
    and docker's own `prune --filter until=` agrees (it reads the tag time too)."""
    if not have("docker"):
        return []
    ls = run(["docker", "image", "ls", "--no-trunc", "--format", "{{.ID}}\t{{.Repository}}:{{.Tag}}\t{{.Size}}"])
    if ls.returncode != 0:
        return []
    rows = [ln.split("\t") for ln in ls.stdout.splitlines() if ln.count("\t") == 2]
    if not rows:
        return []
    cids = run(["docker", "ps", "-aq"]).stdout.split()
    used = set(run(["docker", "container", "inspect", "--format", "{{.Image}}", *cids]).stdout.split()) if cids else set()
    arrived = {}
    for ln in run(["docker", "image", "inspect", "--format", "{{.Id}} {{json .Metadata.LastTagTime}} {{json .Created}}",
                   *sorted({r[0] for r in rows})]).stdout.splitlines():
        parts = ln.split(" ")
        if len(parts) == 3:
            arrived[parts[0]] = _ts(parts[1]) or _ts(parts[2])
    now, idle, sizes = time.time(), [], {}
    for iid, ref, size in rows:
        if iid in used or arrived.get(iid) is None:
            continue
        days = int((now - arrived[iid]) // 86400)
        if days >= IMAGE_IDLE_DAYS:
            idle.append((iid if ref == "<none>:<none>" else ref, days))
            sizes[iid] = parse_size(size)     # one image under two tags is still one image
    if not idle:
        return []
    idle.sort(key=lambda x: (-x[1], x[0]))
    names = ", ".join(r for r, _d in idle[:3]) + (" …" if len(idle) > 3 else "")
    return [Note("docker", _("r_docker", n=len(sizes)), sum(sizes.values()),
                 _("r_docker_detail", days=min(d for _r, d in idle), names=names),
                 "docker image rm " + " ".join(shlex.quote(r) for r, _d in idle))]


def notes() -> list[Note]:
    home = user_home()
    big: list[tuple[str, int]] = []
    venvs, nodes, pios = walk_home(home, big=big)
    out: list[Note] = []
    for fn in (lambda: _env_notes(home, venvs, nodes), lambda: _app_cache_notes(home),
               lambda: _download_notes(home), lambda: _trash_notes(home), _kernel_notes,
               _flatpak_gl_notes, lambda: _platformio_notes(home, pios), lambda: _dup_notes(home, big),
               lambda: _steam_notes(home), lambda: _log_notes(home), _docker_notes):
        try:
            out += fn()
        except Exception:  # a note that can't be written is not worth a crash
            continue
    return sorted(out, key=lambda n: -(n.size or 0))
