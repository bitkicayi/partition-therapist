"""Session notes: things worth thinking about, with the reason and the command.

Unlike `clean`, nothing here runs by itself. These are judgement calls (an environment
someone may still need, a browser that is still open, a kernel kept as a fallback), so the
therapist points at them, and runs one only when you pick it by number and say yes.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import re
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field

from . import common, status, watch
from .common import Saved, du_bytes, have, parse_size, run, show, user_home
from .i18n import _

MIN_ENV = 300 * 1024**2        # venvs / node_modules worth mentioning
MIN_CACHE = 200 * 1024**2      # app caches worth mentioning
MIN_DOWNLOAD = 100 * 1024**2
MIN_DL_COPIES = 10 * 1024**2   # "report (1).pdf" and friends, all together
MIN_FORGOTTEN = 50 * 1024**2   # downloads nobody opened in a year, all together
FORGOTTEN_DAYS = 365
MIN_TRASH = 100 * 1024**2
SCAN_DEPTH = 6
MIN_DUP = 50 * 1024**2         # duplicate files smaller than this aren't worth the hashing
MIN_LOG = 500 * 1024**2
MIN_GAME = 1024**3
MIN_BUILD = 100 * 1024**2      # build output worth mentioning
BUILD_IDLE_DAYS = 30
MIN_OLD = 100 * 1024**2        # old versions / leftover extensions worth mentioning
MIN_AVD = 1024**3
AVD_IDLE_DAYS = 90
GAME_IDLE_DAYS = 180
IMAGE_IDLE_DAYS = 90
MIN_MODEL = 1024**3            # an ai model / dataset worth mentioning
HF_IDLE_DAYS = 30
OLLAMA_DIRS = [".ollama/models", "/usr/share/ollama/.ollama/models"]   # your own, then the system service's
CONDA_ROOTS = ["miniconda3", "anaconda3", "miniforge3", "mambaforge"]
TIMESHIFT_DIRS = ["/timeshift/snapshots", "/run/timeshift/backup/timeshift/snapshots"]   # tests point this elsewhere
MIN_RESERVE = 1024**3          # what `tune2fs -m 1` would have to give back
SYSTEM_MOUNTS = ("/", "/boot", "/usr", "/var", "/tmp", "/opt")   # here the reserve earns its keep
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
    ("VS Code C++ IntelliSense", "code", [".cache/vscode-cpptools"]),
    ("Thumbnail", None, [".cache/thumbnails"]),     # nobody runs a thumbnail; it is rebuilt on demand
]

# self-updating tools that keep every version they ever were: (name, versions dir, the link to the current one)
OLD_VERSIONS = [("Claude Code", ".local/share/claude/versions", ".local/bin/claude")]
VSCODE_EXT_DIRS = [".vscode/extensions", ".vscode-server/extensions", ".cursor/extensions"]


# notes about many things at once: their steps change from run to run, so the kind is their name
LUMPED = {"download-copies", "forgotten-downloads", "trash", "kernels", "flatpak-gl", "docker", "pio-cache"}
_demo_ignored: list[str] = []      # --demo never writes to your home


@dataclass
class Note:
    kind: str          # env | app-cache | download | trash | kernels | flatpak-gl | platformio | pio-cache
                       # | pio-build | build | vscode-ext | old-versions | avd | duplicate | steam | log | docker
                       # | download-copies | forgotten-downloads | ollama | huggingface | conda-env | conda-pkgs
                       # | snapshots | reserve
    title: str
    size: int | None
    detail: str
    hint: str = ""     # the steps as one line to copy; written from steps when not given
    steps: list = field(default_factory=list)   # what --apply runs, after asking
    root: bool = False                          # needs sudo
    blocked: str = ""                           # why it can't run right now (an app is open, …)
    key: str = ""                               # what --ignore remembers: the same in every language and run

    def __post_init__(self):
        if not self.key:     # one note per kind for the lumped ones; otherwise the thing it is about
            lumped = self.kind in LUMPED or not self.steps
            self.key = self.kind if lumped else f"{self.kind}:{self.steps[-1][-1]}"
        if not self.hint and self.steps:   # what you would type: sudo only if you aren't root already
            sudo = "sudo " if self.root and not common.is_root() else ""
            self.hint = " && ".join(sudo + show(s) for s in self.steps)

    def to_dict(self):
        return asdict(self)


def why_not(n: Note) -> str:
    """Empty if the note can run now, as this user; otherwise the reason, ready to print."""
    if not n.steps:
        return _("reflect_no_steps")
    if n.blocked:
        return n.blocked
    if n.root and not common.is_root():
        return _("reflect_needs_root")
    if not common.DEMO:
        home = user_home().rstrip("/") + "/"
        for s in n.steps:
            if s and s[0] == "rm":
                for arg in s[1:]:
                    if not arg.startswith("-") and not (arg.startswith(home) and len(arg) > len(home)):
                        return _("reflect_unsafe", path=arg)
    return ""


def execute(n: Note) -> bool:
    """Runs a note. Under sudo, what is yours still runs as you: no root-owned files left in your home."""
    user = None if n.root else common.sudo_user()
    return common.execute(n.steps, user=user) if user else common.execute(n.steps)


def _days(path: str) -> int:
    try:
        return int((time.time() - os.stat(path).st_mtime) // 86400)
    except OSError:
        return 0


def _tilde(path: str, home: str) -> str:
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def _is_build(path: str, name: str) -> bool:
    """Output a build tool makes and can make again: cargo's target/, cmake, meson, flutter, gradle build/."""
    parent = os.path.dirname(path)
    if name == "target":
        return os.path.exists(os.path.join(parent, "Cargo.toml"))
    if name == "build":
        return (any(os.path.exists(os.path.join(path, f)) for f in ("CMakeCache.txt", "build.ninja"))
                or any(os.path.exists(os.path.join(parent, f))
                       for f in ("pubspec.yaml", "build.gradle", "build.gradle.kts")))
    return False


def walk_home(home: str, depth: int = SCAN_DEPTH, big: list | None = None, builds: list | None = None):
    """Yields (venvs, node_modules dirs, platformio.ini files) under home.
    Hidden directories are skipped, except a hidden venv such as .venv.
    If `big` is a list, (path, size) of files of at least MIN_DUP bytes are added to it.
    If `builds` is a list, build output directories are added to it (and not walked into)."""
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
            elif builds is not None and e.name in ("target", "build") and _is_build(e.path, e.name):
                builds.append(e.path)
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
        steps = [["rm", "-rf", path]]
        if key == "r_venv" and not lock:   # write down what was in it first, so it can come back
            pip = os.path.join(path, "bin/pip")
            freeze = [pip, "freeze"] if os.path.exists(pip) else ["uv", "pip", "freeze", "--python", f"{path}/bin/python"]
            steps.insert(0, Saved(freeze, to=os.path.join(parent, "requirements-lock.txt"), mode=0o644))
        out.append(Note("env", _(key, path=_tilde(path, home)), size, detail, steps=steps))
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
        running = bool(proc) and _running(proc)
        detail = _("r_cache_rebuilt") if not proc else _("r_app_running" if running else "r_app_closed", app=app)
        out.append(Note("app-cache", _("r_app_cache", app=app), size, detail, steps=[["rm", "-rf", *dirs]],
                        key=f"app-cache:{app}",
                        blocked=detail if running else ""))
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
                            steps=[["rm", e.path]]))
    return out


_COPY_SUFFIX = re.compile(r"(?: ?\(\d+\)| \(copy\)| - copy)(?=\.[^.]+$|$)", re.I)


def _top_files(d: str) -> list[os.DirEntry]:
    try:
        return [e for e in os.scandir(d) if e.is_file(follow_symlinks=False)]
    except OSError:
        return []


def _download_copies(d: str) -> tuple[list[str], int]:
    """The same file downloaded twice or more: "report.pdf", "report (1).pdf", "report(2).pdf".
    Same content only, whatever the names say. Big ones are already a duplicate note of their own.
    Returns the extra copies, and how many originals stay."""
    files = []
    for e in _top_files(d):
        try:
            size = e.stat(follow_symlinks=False).st_size
        except OSError:
            continue
        if 0 < size < MIN_DUP:
            files.append((e.path, size))
    extra, pairs = [], []
    for g in duplicates(files):
        # keep the one without " (1)" in its name, then the oldest
        g = sorted(g, key=lambda p: (bool(_COPY_SUFFIX.search(os.path.basename(p))), os.stat(p).st_mtime, p))
        extra += g[1:]
        pairs.append((g[0], g[1:]))
    return extra, len(pairs)


def _download_copy_notes(home) -> list[Note]:
    d = downloads_dir(home)
    extra, kept = _download_copies(d)
    size = sum(os.stat(p).st_size for p in extra)
    if size < MIN_DL_COPIES:
        return []
    names = ", ".join(os.path.basename(p) for p in extra[:3]) + (" …" if len(extra) > 3 else "")
    return [Note("download-copies", _("r_dl_copies", n=len(extra)), size,
                 _("r_dl_copies_detail", dir=_tilde(d, home), names=names, kept=kept),
                 steps=[["rm", *extra]])]


def _forgotten_download_notes(home) -> list[Note]:
    """Downloads nobody opened or changed in a year, together. To the trash, not rm: a year is long,
    but not that long. Big ones already have a note each."""
    d = downloads_dir(home)
    now = time.time()
    copies = set(_download_copies(d)[0])   # the copies note has those; one file, one note
    old = []
    for e in _top_files(d):
        if e.path in copies:
            continue
        try:
            st = e.stat(follow_symlinks=False)
        except OSError:
            continue
        size = st.st_blocks * 512
        idle = (now - max(st.st_atime, st.st_mtime)) / 86400
        if idle >= FORGOTTEN_DAYS and size < MIN_DOWNLOAD:
            old.append((e.path, size, int(idle)))
    total = sum(s for _p, s, _i in old)
    if total < MIN_FORGOTTEN:
        return []
    old.sort(key=lambda x: -x[2])
    oldest = old[0]
    steps = [["gio", "trash", *(p for p, _s, _i in old)]] if have("gio") else [["rm", *(p for p, _s, _i in old)]]
    return [Note("forgotten-downloads", _("r_forgotten", n=len(old), dir=_tilde(d, home)), total,
                 _("r_forgotten_detail", oldest=os.path.basename(oldest[0]), days=oldest[2]) + " · "
                 + _("r_forgotten_trash" if steps[0][0] == "gio" else "r_forgotten_rm"),
                 steps=steps)]


def _trash_notes(home) -> list[Note]:
    t = os.path.join(home, ".local/share/Trash")
    size = du_bytes(t) if os.path.isdir(t) else 0
    if size < MIN_TRASH:
        return []
    return [Note("trash", _("r_trash"), size, _("r_trash_detail"), steps=[["gio", "trash", "--empty"]])]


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
    # every installed package of those versions, by name: image, modules, extra, headers
    q = run(["dpkg-query", "-W", "-f", "${Package}\t${Status}\n", *(f"linux-*{v}*" for v in vers)])
    pkgs = sorted({c[0] for ln in q.stdout.splitlines() if len(c := ln.split("\t")) == 2
                   and c[1].endswith(" installed") and any(v in c[0] for v in vers)})
    return [Note("kernels", _("r_kernels", n=len(spare)), sum(s for _p, s in spare),
                 _("r_kernels_detail", list=", ".join(_KVER.search(p).group(1) for p, _s in spare)),
                 steps=[["apt-get", "purge", *pkgs]] if pkgs else [], root=True)]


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
    return [Note("flatpak-gl", _("r_flatpak_gl", v=ver), None, _("r_flatpak_gl_detail"), steps=[["flatpak", "update"]])]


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
    pio = _pio(home)
    out = []
    for name in sorted({p.split("@")[0] for p in installed} - used):
        out.append(Note("platformio", _("r_pio", name=name), None, _("r_pio_detail"), key=f"platformio:{name}",
                        steps=[[pio, "pkg", "uninstall", "-g", "-p", name], [pio, "system", "prune", "-f"]]))
    return out


def _pio(home: str) -> str:
    pio = os.path.join(home, ".platformio/penv/bin/pio")
    return pio if os.path.exists(pio) else "pio"


def _newest(path: str) -> float:
    """The latest mtime of a directory and what is directly inside it: when it was last built into."""
    t = 0.0
    try:
        t = os.stat(path).st_mtime
        for e in os.scandir(path):
            try:
                t = max(t, e.stat(follow_symlinks=False).st_mtime)
            except OSError:
                pass
    except OSError:
        pass
    return t


def _idle_days(path: str) -> int:
    return int((time.time() - _newest(path)) // 86400)


def _pio_cache_notes(home) -> list[Note]:
    cache = os.path.join(home, ".platformio/.cache")
    size = du_bytes(cache) if os.path.isdir(cache) else 0
    if size < MIN_CACHE:
        return []
    return [Note("pio-cache", _("r_pio_cache"), size, _("r_pio_cache_detail"),
                 steps=[[_pio(home), "system", "prune", "-f"]])]


def _pio_build_notes(home, pios) -> list[Note]:
    out = []
    for ini in sorted(pios):
        d = os.path.join(os.path.dirname(ini), ".pio")
        build = os.path.join(d, "build")
        if not os.path.isdir(d):
            continue
        envs = [e.path for e in os.scandir(build) if e.is_dir()] if os.path.isdir(build) else []
        days = min((_idle_days(e) for e in envs), default=_idle_days(d))
        size = du_bytes(d)
        if size < MIN_BUILD or days < BUILD_IDLE_DAYS:
            continue
        out.append(Note("pio-build", _("r_pio_build", path=_tilde(d, home)), size,
                        _("r_build_detail", days=days), steps=[["rm", "-rf", d]]))
    return out


def _build_notes(home, builds) -> list[Note]:
    out = []
    for d in sorted(builds):
        days = _idle_days(d)
        if days < BUILD_IDLE_DAYS:
            continue
        size = du_bytes(d)
        if size >= MIN_BUILD:
            out.append(Note("build", _("r_build", path=_tilde(d, home)), size, _("r_build_detail", days=days),
                            steps=[["rm", "-rf", d]]))
    return out


_EXT = re.compile(r"^[\w-]+\.[\w.-]+?-\d+\.\d+")   # publisher.name-1.2.3[-platform]


def _vscode_ext_notes(home) -> list[Note]:
    """Extension folders the editor's own list no longer points at: replaced by an update, or uninstalled."""
    out = []
    for rel in VSCODE_EXT_DIRS:
        d = os.path.join(home, rel)
        try:
            with open(os.path.join(d, "extensions.json")) as f:
                live = {e.get("relativeLocation") for e in json.load(f) if isinstance(e, dict)}
            names = os.listdir(d)
        except (OSError, ValueError, TypeError):
            continue
        gone = [os.path.join(d, n) for n in sorted(names)
                if not n.startswith(".") and n not in live and _EXT.match(n) and os.path.isdir(os.path.join(d, n))]
        size = sum(du_bytes(g) for g in gone)
        if not gone or size < MIN_OLD:
            continue
        editor = "Cursor" if rel.startswith(".cursor") else "VS Code"
        running = _running("cursor" if editor == "Cursor" else "code")
        shown = ", ".join(os.path.basename(g) for g in gone[:3]) + (" …" if len(gone) > 3 else "")
        out.append(Note("vscode-ext", _("r_vscode_ext", n=len(gone), editor=editor), size,
                        _("r_vscode_ext_detail", names=shown), steps=[["rm", "-rf", *gone]], key=f"vscode-ext:{rel}",
                        blocked=_("r_app_running", app=editor) if running else ""))
    return out


def _old_version_notes(home) -> list[Note]:
    out = []
    for app, rel, link in OLD_VERSIONS:
        d = os.path.join(home, rel)
        current = os.path.realpath(os.path.join(home, link))
        try:
            old = [e.path for e in os.scandir(d) if os.path.realpath(e.path) != current]
        except OSError:
            continue
        if not os.path.exists(current) or not old:     # without a current one, nothing is "old"
            continue
        size = sum(du_bytes(p) if os.path.isdir(p) else os.lstat(p).st_blocks * 512 for p in old)
        if size < MIN_OLD:
            continue
        out.append(Note("old-versions", _("r_old_versions", n=len(old), app=app), size,
                        _("r_old_versions_detail", link="~/" + link, current=os.path.basename(current)),
                        steps=[["rm", "-rf", *sorted(old)]], key=f"old-versions:{app}"))
    return out


def _avd_notes(home) -> list[Note]:
    d = os.path.join(home, ".android/avd")
    out = []
    try:
        avds = sorted(e.path for e in os.scandir(d) if e.name.endswith(".avd") and e.is_dir())
    except OSError:
        return out
    for avd in avds:
        days, size = _idle_days(avd), du_bytes(avd)
        if size < MIN_AVD or days < AVD_IDLE_DAYS:
            continue
        name = os.path.basename(avd)[:-4]
        ini = os.path.join(d, name + ".ini")
        out.append(Note("avd", _("r_avd", name=name), size, _("r_avd_detail", days=days), key=f"avd:{avd}",
                        steps=[["rm", "-rf", avd] + ([ini] if os.path.exists(ini) else [])]))
    return out


def _open_quietly(path: str):
    """Read without touching the access time: the therapist reading a file is not you opening it,
    and "untouched for a year" must stay true after it looked. O_NOATIME only works on your own files."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOATIME", 0))
    except PermissionError:
        fd = os.open(path, os.O_RDONLY)
    return os.fdopen(fd, "rb")


def _hash(path: str, head_only: bool = False) -> str | None:
    h = hashlib.sha256()
    try:
        with _open_quietly(path) as f:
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
                        steps=[["rm", *extra]], key=f"duplicate:{g[0]}"))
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
                            steps=[["steam", f"steam://uninstall/{appid}"]]))
        break   # the same library is often reachable by several of these paths
    return out


def _snapshot_notes() -> list[Note]:
    """Snapshots hold on to files that were deleted since. Only pointed at: which one to keep is yours."""
    out = _timeshift_notes()
    if have("zfs"):
        rows = [ln.split("\t") for ln in run(["zfs", "list", "-Hp", "-t", "snapshot", "-o", "name,used,creation",
                                              "-s", "creation"]).stdout.splitlines()]
        rows = [r for r in rows if len(r) == 3 and r[1].isdigit() and r[2].isdigit()]
        if rows:     # "used" is what only that snapshot holds; shared blocks come on top
            out.append(_snap_note("zfs", _("r_zfs_snaps", n=len(rows)), sum(int(r[1]) for r in rows),
                                  _day(int(rows[0][2])), "zfs list -t snapshot -o name,used,creation"))
    if not common.is_root():       # lvm and btrfs only talk to root
        return out
    if have("lvs"):
        data = common.run_json(["lvs", "--reportformat", "json", "--units", "b", "--nosuffix", "-O", "lv_time", "-o",
                                "lv_name,vg_name,origin,lv_attr,lv_size,data_percent,lv_time"]) or {}
        lvs = [v for r in data.get("report", []) for v in r.get("lv", []) if v.get("origin")]
        # a classic snapshot takes its whole size from the group; a thin one only what it filled
        size = sum(float(v["lv_size"]) * (1 if v["lv_attr"][:1] in "sS" else float(v["data_percent"] or 0) / 100)
                   for v in lvs if v["lv_attr"][:1] in "sSV")
        lvs = [v for v in lvs if v["lv_attr"][:1] in "sSV"]
        if lvs:
            names = ", ".join(f"{v['vg_name']}/{v['lv_name']}" for v in lvs[:3]) + (" …" if len(lvs) > 3 else "")
            out.append(_snap_note("lvm", _("r_lvm_snaps", n=len(lvs), names=names), int(size),
                                  lvs[0]["lv_time"][:10], "lvs -o lv_name,vg_name,origin,lv_size,data_percent,lv_time"))
    if have("btrfs"):
        for f in status.filesystems():
            if f["fstype"] != "btrfs":
                continue
            made = re.findall(r"\botime (\d{4}-\d\d-\d\d)", run(["btrfs", "subvolume", "list", "-s", f["target"]]).stdout)
            if made:
                out.append(_snap_note(f"btrfs:{f['target']}", _("r_btrfs_snaps", n=len(made), mount=f["target"]), None,
                                      min(made), "snapper list" if have("snapper") else
                                      show(["btrfs", "subvolume", "list", "-s", f["target"]])))
    return out


def _day(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _snap_note(what: str, title: str, size: int | None, oldest: str, hint: str, more: str = "") -> Note:
    sudo = "" if common.is_root() or what == "zfs" else "sudo "
    return Note("snapshots", title, size, _("r_snap_detail", oldest=oldest) + more, hint=sudo + hint,
                key=f"snapshots:{what}")


def _timeshift_notes() -> list[Note]:
    for d in TIMESHIFT_DIRS:       # the second one is only there while timeshift has its disk mounted
        try:
            names = sorted(n for n in os.listdir(d) if re.match(r"\d{4}-\d\d-\d\d_", n))
        except OSError:
            continue
        if names:       # unchanged files are hard links between snapshots: count each once
            parent = os.path.dirname(d)
            size = watch.dir_sizes(parent, 1).get(d) if common.is_root() else None
            return [_snap_note("timeshift", _("r_timeshift", n=len(names)), size, names[0][:10], "timeshift --list",
                               "" if common.is_root() else ". " + _("r_snap_nosize"))]
    return []


def _reserve_notes() -> list[Note]:
    out = []
    for f in status.filesystems():
        gain = f["reserved"] - f["size"] // 100
        if f["readonly"] or f["target"] in SYSTEM_MOUNTS or gain < MIN_RESERVE or not f["source"].startswith("/dev/"):
            continue
        out.append(Note("reserve", _("r_reserve", size=common.human(f["reserved"]), target=f["target"]), gain,
                        _("r_reserve_detail"), steps=[["tune2fs", "-m", "1", f["source"]]], root=True,
                        key=f"reserve:{f['target']}"))
    return out


def _log_notes(home) -> list[Note]:
    out = []
    me = common.sudo_user()     # root can write everywhere; under sudo the question is whose file it is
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
                    out.append(Note("log", _("r_log", path=_tilde(p, home)), size, _("r_log_detail"),
                                    steps=[["tail", "-n", "20", p], ["truncate", "-s", "0", p]],
                                    root=st.st_uid != me.pw_uid if me else not os.access(p, os.W_OK)))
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
                 steps=[["docker", "image", "rm", *(r for r, _d in idle)]], root=common.is_root())]


def _ollama_models(root: str) -> dict[str, tuple[float, dict[str, int]]]:
    """name -> (when it was pulled, {blob digest: size}), read from the manifests; no server needed."""
    out = {}
    base = os.path.join(root, "manifests")
    for d, _dirs, files in os.walk(base):
        for tag in files:
            path = os.path.join(d, tag)
            parts = os.path.relpath(d, base).split(os.sep)     # registry / namespace / model
            if len(parts) < 3:
                continue
            try:
                with open(path) as f:
                    m = json.load(f)
                blobs = {x["digest"]: int(x["size"]) for x in [m.get("config"), *m.get("layers", [])] if x}
                when = os.stat(path).st_mtime
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                continue
            host, repo = parts[0], parts[1:]
            if host == "registry.ollama.ai" and repo[0] == "library":
                repo = repo[1:]
            elif host != "registry.ollama.ai":
                repo = [host, *repo]
            out["/".join(repo) + ":" + tag] = (when, blobs)
    return out


def _ollama_notes(home) -> list[Note]:
    if not have("ollama"):
        return []
    models = {}
    for rel in OLLAMA_DIRS:
        models.update(_ollama_models(os.path.join(home, rel)))   # join keeps an absolute rel as it is
    used = defaultdict(int)
    for _when, blobs in models.values():
        for digest in blobs:
            used[digest] += 1
    out = []
    for name, (when, blobs) in sorted(models.items()):
        # only what goes away with it: layers another tag also uses stay on the disk
        size = sum(s for digest, s in blobs.items() if used[digest] == 1)
        if size < MIN_MODEL:
            continue
        out.append(Note("ollama", _("r_ollama", name=name), size,
                        _("r_ollama_detail", days=int((time.time() - when) // 86400), name=name),
                        steps=[["ollama", "rm", name]]))
    return out


def _huggingface_notes(home) -> list[Note]:
    hub = os.path.join(home, ".cache/huggingface/hub")
    out = []
    try:
        repos = sorted(e.path for e in os.scandir(hub) if e.is_dir(follow_symlinks=False))
    except OSError:
        return out
    for repo in repos:
        kind, _sep, name = os.path.basename(repo).partition("--")
        if kind not in ("models", "datasets") or not name:
            continue
        days = _idle_days(os.path.join(repo, "blobs"))
        if days < HF_IDLE_DAYS:
            continue
        size = du_bytes(repo)
        if size >= MIN_MODEL:
            out.append(Note("huggingface", _("r_hf_models" if kind == "models" else "r_hf_datasets", name=name.replace("--", "/")), size,
                            _("r_hf_detail", days=days), steps=[["rm", "-rf", repo]]))
    return out


def _conda_notes(home) -> list[Note]:
    out = []
    roots = [os.path.join(home, r) for r in CONDA_ROOTS]
    conda = next((p for r in roots if os.path.exists(p := os.path.join(r, "bin/conda"))), None) \
        or ("conda" if have("conda") else None)
    envs = []
    for d in [os.path.join(r, "envs") for r in roots] + [os.path.join(home, ".conda/envs")]:
        try:
            envs += sorted(e.path for e in os.scandir(d) if os.path.isdir(os.path.join(e.path, "conda-meta")))
        except OSError:
            continue
    taken: set[str] = set()      # package lists: never over one that is there, or over each other's
    for env in envs:
        size = du_bytes(env)
        if size < MIN_ENV:
            continue
        name = os.path.basename(env)
        days = _days(os.path.join(env, "conda-meta"))     # when a package was last installed or removed
        if conda:      # write down what was in it first (pip packages too), so it can come back
            keep, i = os.path.join(home, f"conda-{name}.yml"), 2
            while keep in taken or os.path.exists(keep):
                keep, i = os.path.join(home, f"conda-{name}-{i}.yml"), i + 1
            taken.add(keep)
            steps = [Saved([conda, "env", "export", "-p", env], to=keep, mode=0o644),
                     [conda, "env", "remove", "-y", "-p", env]]
            detail = _("r_conda_detail", days=days, file="~/" + os.path.basename(keep))
        else:
            steps = [["rm", "-rf", env]]
            detail = _("r_conda_noconda", days=days)
        out.append(Note("conda-env", _("r_conda_env", path=_tilde(env, home)), size, detail, steps=steps))
    for r in roots:
        pkgs, own = os.path.join(r, "pkgs"), os.path.join(r, "bin/conda")
        if not os.path.isdir(pkgs) or not os.path.exists(own):
            continue
        # only the downloaded archives: unpacked packages are hard linked into the environments
        try:
            size = sum(e.stat().st_size for e in os.scandir(pkgs) if e.name.endswith((".conda", ".tar.bz2")))
        except OSError:
            continue
        if size >= MIN_CACHE:
            out.append(Note("conda-pkgs", _("r_conda_pkgs", path=_tilde(pkgs, home)), size,
                            _("r_conda_pkgs_detail"), steps=[[own, "clean", "--tarballs", "-y"]],
                            key=f"conda-pkgs:{pkgs}"))
    return out


def ignore_path() -> str:
    return os.path.join(user_home(), ".config/partition-therapist/ignore")


def ignored() -> list[str]:
    """The keys you asked not to hear about again."""
    if common.DEMO:
        return list(_demo_ignored)
    try:
        with open(ignore_path()) as f:
            return [ln for ln in f.read().splitlines() if ln]
    except OSError:
        return []


def _save_ignored(keys: list[str]) -> None:
    if common.DEMO:
        _demo_ignored[:] = keys
        return
    p = ignore_path()
    d = os.path.dirname(p)
    made = [x for x in (os.path.dirname(d), d) if not os.path.isdir(x)]
    os.makedirs(d, exist_ok=True)
    with open(p + ".tmp", "w") as f:
        f.writelines(k + "\n" for k in keys)
    os.replace(p + ".tmp", p)
    me = common.sudo_user()     # under sudo the list is still yours
    if me:
        for x in [*made, p]:
            os.chown(x, me.pw_uid, me.pw_gid)


def ignore(keys: list[str]) -> None:
    _save_ignored(list(dict.fromkeys(ignored() + keys)))


def unignore(keys: list[str]) -> None:
    _save_ignored([k for k in ignored() if k not in keys])


def notes() -> list[Note]:
    """Every note, minus the ones you asked not to hear about."""
    skip = set(ignored())
    return [n for n in all_notes() if n.key not in skip]


def all_notes() -> list[Note]:
    home = user_home()
    big: list[tuple[str, int]] = []
    builds: list[str] = []
    venvs, nodes, pios = walk_home(home, big=big, builds=builds)
    out: list[Note] = []
    for fn in (lambda: _env_notes(home, venvs, nodes), lambda: _app_cache_notes(home),
               lambda: _download_notes(home), lambda: _download_copy_notes(home),
               lambda: _forgotten_download_notes(home), lambda: _trash_notes(home), _kernel_notes,
               _flatpak_gl_notes, lambda: _platformio_notes(home, pios), lambda: _pio_cache_notes(home),
               lambda: _pio_build_notes(home, pios), lambda: _build_notes(home, builds),
               lambda: _vscode_ext_notes(home), lambda: _old_version_notes(home), lambda: _avd_notes(home),
               lambda: _dup_notes(home, big), lambda: _steam_notes(home), lambda: _log_notes(home),
               _docker_notes, lambda: _ollama_notes(home), lambda: _huggingface_notes(home),
               lambda: _conda_notes(home), _snapshot_notes, _reserve_notes):
        try:
            out += fn()
        except Exception:  # a note that can't be written is not worth a crash
            continue
    return sorted(out, key=lambda n: -(n.size or 0))
