"""Session notes: things worth thinking about, with the reason and the command.

Unlike `clean`, nothing here is ever executed. These are judgement calls (an environment
someone may still need, a browser that is still open, a kernel kept as a fallback), so the
therapist only points at them.
"""
from __future__ import annotations

import os
import re
import shlex
import time
from dataclasses import asdict, dataclass

from .common import du_bytes, have, run, user_home
from .i18n import _

MIN_ENV = 300 * 1024**2        # venvs / node_modules worth mentioning
MIN_CACHE = 200 * 1024**2      # app caches worth mentioning
MIN_DOWNLOAD = 100 * 1024**2
MIN_TRASH = 100 * 1024**2
SCAN_DEPTH = 6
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


def walk_home(home: str, depth: int = SCAN_DEPTH):
    """Yields (venvs, node_modules dirs, platformio.ini files) under home.
    Hidden directories are skipped, except a hidden venv such as .venv."""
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
                if e.is_file() and e.name == "platformio.ini":
                    pios.append(e.path)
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


def notes() -> list[Note]:
    home = user_home()
    venvs, nodes, pios = walk_home(home)
    out: list[Note] = []
    for fn in (lambda: _env_notes(home, venvs, nodes), lambda: _app_cache_notes(home),
               lambda: _download_notes(home), lambda: _trash_notes(home), _kernel_notes,
               _flatpak_gl_notes, lambda: _platformio_notes(home, pios)):
        try:
            out += fn()
        except Exception:  # a note that can't be written is not worth a crash
            continue
    return sorted(out, key=lambda n: -(n.size or 0))
