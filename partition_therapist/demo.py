"""--demo: a made-up patient.

A small home server with the classic ubuntu 22.04 problem: the root logical volume
got 100 GB of a 500 GB disk and is 93% full, while 360 GB sit unused in the volume
group. Nothing here touches the real machine; "executed" commands only change this
fake state, so screenshots and recordings show the whole story.
"""
from __future__ import annotations

import time

from . import clean, common, deleted, grow, health, history as past, reflect, status, usage, watch
from .clean import Target
from .grow import Proposal
from .common import Saved
from .reflect import Note
from .i18n import _

G, M, T = 1024**3, 1024**2, 1024**4
LV = "/dev/mapper/ubuntu--vg-ubuntu--lv"

STAMP = "20261205-142200"   # a fixed backup folder, so screenshots don't change every run
_state = {"cleaned": set(), "grown": set()}


# ------------------------------------------------------------------ data
def _clean_specs():
    return [
        ("apt-cache", "t_apt_cache", "d_apt_cache", 612 * M, [["apt-get", "clean"]], ""),
        ("autoremove", "t_autoremove", "d_autoremove", 1.1 * G, [["apt-get", "-y", "autoremove", "--purge"]],
         _("n_packages", n=9) + _("n_kernels", n=3)),
        ("journal", "t_journal", None, 3.4 * G, [["journalctl", "--vacuum-size=200M"]], ""),
        ("snap", "t_snap", "d_snap", 1.7 * G,
         [["snap", "remove", n, f"--revision={r}"] for n, r in
          (("core20", "2105"), ("core22", "1380"), ("lxd", "27948"), ("snapd", "21184"))],
         _("n_revisions", n=4)),
        ("snap-unused", "t_snap_unused", "d_snap_unused", 1.9 * G,
         [["snap", "remove", "--purge", "gnome-3-38-2004", "gnome-42-2204"], ["snap", "remove", "--purge", "core20"]],
         _("n_snaps", n=3)),
        ("flatpak-unused", "t_flatpak_unused", "d_flatpak_unused", 822 * M,
         [["flatpak", "uninstall", "--unused", "--system", "-y", "--noninteractive"]], _("n_runtimes", n=2)),
        ("orphan-headers", "t_orphan_headers", "d_orphan_headers", 110 * M,
         [["apt-get", "-y", "purge", "linux-headers-6.8.0-31-generic", "linux-hwe-6.8-headers-6.8.0-31"]],
         _("n_packages", n=2)),
        ("docker", "t_docker", "d_docker", 4.8 * G, [["docker", "system", "prune", "-f"]], _("n_estimate")),
        ("crash", "t_crash", "d_crash", 240 * M,
         [["find", "/var/crash", "-maxdepth", "1", "-type", "f", "-name", "*.crash", "-delete"]], _("n_files", n=3)),
        ("oldlogs", "t_oldlogs", "d_oldlogs", 820 * M,
         [["find", "/var/log", "-type", "f", "-regextype", "posix-extended",
           "-regex", r".*\.([0-9]+|gz|xz|bz2|old)$", "-delete"]], ""),
        ("dev-caches", "t_dev_caches", "d_dev_caches", 1.3 * G,
         [["rm", "-rf", "--one-file-system", "/home/deniz/.cache/pip"],
          ["rm", "-rf", "--one-file-system", "/home/deniz/.npm/_cacache"]], ".cache/pip, .npm/_cacache"),
    ]


def _freed() -> int:
    return int(sum(s[3] for s in _clean_specs() if s[0] in _state["cleaned"]))


def filesystems() -> list[dict]:
    root_size = 455 * G if "ubuntu-vg/ubuntu-lv" in _state["grown"] else 98 * G
    root_used = int(91.2 * G) - _freed()
    srv_size = int(1.79 * T) if "sda1" in _state["grown"] else int(1.5 * T)

    def fs(source, target, fstype, size, used, inodes, ino_used):
        avail = size - used
        return {"source": source, "target": target, "fstype": fstype, "readonly": False,
                "size": size, "used": used, "avail": avail,
                "use_pct": round(100 * used / size, 1), "inodes": inodes, "inodes_used": ino_used,
                "inode_pct": round(100 * ino_used / inodes, 1) if inodes else None}

    return [
        fs(LV, "/", "ext4", root_size, root_used, 6_400_000, 1_310_000),
        fs("/dev/nvme0n1p2", "/boot", "ext4", 2 * G, int(0.62 * G), 131_072, 1_204),
        fs("/dev/nvme0n1p1", "/boot/efi", "vfat", 1 * G, 6 * M, 0, 0),
        fs("/dev/sda1", "/srv/backup", "ext4", srv_size, int(1.07 * T), 98_000_000, 97_100_000),
    ]


def history() -> list[dict]:
    """A month of diary: / gains about 1.1G a day (docker logs, probably), the rest sits still."""
    now = int(time.time())
    out = []
    for k in range(30, 0, -1):
        wobble = (k * 7919) % 97 * M          # real disks don't move in straight lines
        out.append({"t": now - k * 86400 + 3600, "fs": {
            "/": [int(91.2 * G - 1.1 * G * (k - 1)) + wobble, 98 * G],
            "/boot": [int(0.62 * G), 2 * G],
            "/boot/efi": [6 * M, 1 * G],
            "/srv/backup": [int(1.07 * T) - wobble, int(1.5 * T)],
        }})
    return out


def ghosts(fss=None, min_size=0) -> list[dict]:
    return [{"path": "/var/log/nginx/access.log.1", "size": int(1.4 * G), "mount": "/",
             "procs": [{"pid": 812, "name": "nginx", "unit": "nginx.service"}]}]


def dir_history(path=None) -> list[dict]:
    now = int(time.time())
    then = {"/var/lib/docker": int(13.2 * G), "/var/log/nginx": int(1.4 * G), "/home/deniz": int(22.4 * G)}
    today = {"/var/lib/docker": int(19.4 * G), "/var/log/nginx": int(2.1 * G), "/home/deniz": int(22.45 * G)}
    return [{"t": now - 7 * 86400 + 3600, "dirs": {"/": then}}, {"t": now - 60, "dirs": {"/": today}}]


def cleanups() -> list[dict]:
    now = int(time.time())

    def e(days, kind, key, est, freed):
        return {"t": now - days * 86400, "kind": kind, "items": [key.split(":")[0]], "key": key,
                "est": int(est), "freed": int(freed), "ok": True}
    return [e(12, "clean", "journal", 3.1 * G, 3.0 * G), e(12, "clean", "docker", 5.2 * G, 6.1 * G),
            e(40, "reflect", "app-cache:Firefox", 1.4 * G, 1.4 * G), e(41, "clean", "apt-cache", 800 * M, 790 * M)]


def block_devices() -> list[dict]:
    def dev(name, typ, size, fstype=None, mps=None, model=None, rota=False, tran=None, children=None):
        d = {"name": name, "path": f"/dev/{name}", "type": typ, "size": int(size), "fstype": fstype,
             "mountpoints": mps or [None], "model": model, "rota": rota, "tran": tran, "uuid": None}
        if children:
            d["children"] = children
        return d

    lv_size = 462.7 * G if "ubuntu-vg/ubuntu-lv" in _state["grown"] else 100 * G
    sda1 = 1.82 * T if "sda1" in _state["grown"] else 1.5 * T
    return [
        dev("nvme0n1", "disk", 500.1 * G, model="Samsung SSD 980 500GB", tran="nvme", children=[
            dev("nvme0n1p1", "part", 1 * G, "vfat", ["/boot/efi"]),
            dev("nvme0n1p2", "part", 2 * G, "ext4", ["/boot"]),
            dev("nvme0n1p3", "part", 462.7 * G, "LVM2_member", children=[
                dev("ubuntu--vg-ubuntu--lv", "lvm", lv_size, "ext4", ["/"]),
            ]),
        ]),
        dev("sda", "disk", 1.82 * T, model="WDC WD20EFRX-68EUZN0", rota=True, tran="sata", children=[
            dev("sda1", "part", sda1, "ext4", ["/srv/backup"]),
        ]),
    ]


# directory -> [(name, size, is_dir, other_fs)]
_TREE = {
    "/": [("var", 39.3 * G, 1, 0), ("home", 22.9 * G, 1, 0), ("usr", 9.8 * G, 1, 0), ("snap", 6.1 * G, 1, 0),
          ("opt", 3.2 * G, 1, 0), ("root", 2.1 * G, 1, 0), ("tmp", 380 * M, 1, 0), ("etc", 14 * M, 1, 0),
          ("boot", 0, 1, 1), ("srv", 0, 1, 1)],
    "/var": [("lib", 27.1 * G, 1, 0), ("log", 8.9 * G, 1, 0), ("cache", 3.1 * G, 1, 0),
             ("crash", 240 * M, 1, 0), ("backups", 12 * M, 1, 0), ("tmp", 2 * M, 1, 0)],
    "/var/lib": [("docker", 19.4 * G, 1, 0), ("snapd", 6.4 * G, 1, 0), ("mysql", 1.1 * G, 1, 0),
                 ("apt", 210 * M, 1, 0)],
    "/var/log": [("journal", 3.6 * G, 1, 0), ("nginx", 2.1 * G, 1, 0), ("syslog.1", 1.2 * G, 0, 0),
                 ("syslog", 980 * M, 0, 0), ("kern.log.2.gz", 410 * M, 0, 0), ("auth.log", 96 * M, 0, 0)],
    "/home": [("deniz", 22.5 * G, 1, 0), ("ops", 400 * M, 1, 0)],
    "/home/deniz": [("backups-final-FINAL-v3", 9.2 * G, 1, 0), (".cache", 7.9 * G, 1, 0),
                    ("projects", 4.1 * G, 1, 0), ("i-will-sort-this-later", 1.3 * G, 1, 0),
                    (".bash_history", 2 * M, 0, 0)],
}
_FILES = [
    ("/home/deniz/backups-final-FINAL-v3/db-dump-do-not-delete.sql", 6.8 * G),
    ("/var/lib/docker/overlay2/3f9c1e…/diff/opt/model.bin", 3.1 * G),
    ("/home/deniz/.cache/pip/wheels/torch-2.1.0-cp310-linux_x86_64.whl", 2.4 * G),
    ("/var/log/syslog.1", 1.2 * G),
    ("/var/log/syslog", 980 * M),
    ("/home/deniz/i-will-sort-this-later/IMG_0001-copy-copy.mov", 870 * M),
    ("/var/lib/mysql/ibdata1", 640 * M),
    ("/var/log/kern.log.2.gz", 410 * M),
    ("/var/lib/snapd/snaps/core22_1380.snap", 77 * M),
    ("/var/log/auth.log", 96 * M),
]


# where the backup disk's inodes went: directory -> [(name, files and folders, is_dir, other_fs)]
_COUNTS = {
    "/srv/backup": [("maildir-archive", 88_400_000, 1, 0), ("node-backups", 8_100_000, 1, 0),
                    ("photos", 590_000, 1, 0), ("db", 10_000, 1, 0)],
}


def scan(path: str, top_files: int = 10, one_fs: bool = True, progress=None, inodes: bool = False) -> dict:
    path = path.rstrip("/") or "/"
    tree = _COUNTS if inodes else _TREE

    def inside(p):
        return [{"name": n, "path": f"{p}/{n}", "size": int(s), "is_dir": bool(d)}
                for n, s, d, _o in tree.get(p, [])[:usage.CHILDREN]]

    entries = [{"name": n, "path": (path.rstrip("/") + "/" + n), "size": int(s), "is_dir": bool(d),
                "other_fs": bool(o), "children": inside(path.rstrip("/") + "/" + n)}
               for n, s, d, o in tree.get(path, [])]
    prefix = path.rstrip("/") + "/"
    files = [] if inodes else [{"path": p, "size": int(s)} for p, s in _FILES if p.startswith(prefix)][:top_files]
    return {"path": path, "total": sum(e["size"] for e in entries), "entries": entries,
            "files": files, "errors": 0, "inodes": inodes}


def check_all() -> list[dict]:
    return [
        {"device": "/dev/nvme0n1", "model": "Samsung SSD 980 500GB", "size": int(500.1 * G), "status": "ok",
         "temp_c": 38, "power_on_hours": 9_412, "issues": [],
         "details": {"percentage_used": 7, "media_errors": 0, "critical_warning": 0, "available_spare": 100}},
        {"device": "/dev/sda", "model": "WDC WD20EFRX-68EUZN0", "size": int(1.82 * T), "status": "warn",
         "temp_c": 41, "power_on_hours": 38_211, "issues": ["Current_Pending_Sector = 8"],
         "details": {"Reallocated_Sector_Ct": 0, "Current_Pending_Sector": 8, "Offline_Uncorrectable": 0}},
    ]


def targets() -> list[Target]:
    out = []
    for tid, name, desc, size, steps, note in _clean_specs():
        done = tid in _state["cleaned"]
        d = _("d_journal", keep="200M", now=common.human(3.6 * G)) if desc is None else _(desc)
        out.append(Target(tid, _(name), d, 0 if done else int(size), [] if done else steps, note,
                          needs_root=tid != "dev-caches"))
    return out


def proposals():
    out = []
    if "ubuntu-vg/ubuntu-lv" not in _state["grown"]:
        out.append(Proposal("lvm-free", "ubuntu-vg/ubuntu-lv", int(362.7 * G),
                            _("grow_lvm", vg="ubuntu-vg", lv="/dev/ubuntu-vg/ubuntu-lv", mnt="/"),
                            [["lvextend", "-r", "-l", "+100%FREE", "/dev/ubuntu-vg/ubuntu-lv"]],
                            backups=grow.backup_steps(vg="ubuntu-vg", stamp=STAMP),
                            whole=int(462.7 * G), size=int(100 * G)))
    if "sda1" not in _state["grown"]:
        out.append(Proposal("partition-tail", "sda1", int(0.32 * T),
                            _("grow_tail", size=common.human(0.32 * T), disk="/dev/sda", dev="/dev/sda1"),
                            [["growpart", "/dev/sda", "1"], ["resize2fs", "/dev/sda1"]],
                            backups=grow.backup_steps(disk="sda", stamp=STAMP),
                            whole=int(1.82 * T), size=int(1.5 * T)))
    return out, []


def notes() -> list[Note]:
    h = "/home/deniz"
    return sorted([
        Note("env", _("r_venv", path="~/projects/robot-arm/.venv"), int(4.6 * G),
             _("r_env_detail", days=212) + " · " + _("r_env_nolock"),
             steps=[Saved(["uv", "pip", "freeze", "--python", f"{h}/projects/robot-arm/.venv/bin/python"],
                          to=f"{h}/projects/robot-arm/requirements-lock.txt", mode=0o644),
                    ["rm", "-rf", f"{h}/projects/robot-arm/.venv"]]),
        Note("app-cache", _("r_app_cache", app="Firefox"), int(1.1 * G), _("r_app_running", app="Firefox"),
             steps=[["rm", "-rf", f"{h}/snap/firefox/common/.cache"]], key="app-cache:Firefox", blocked=_("r_app_running", app="Firefox")),
        Note("download", _("r_download", name="ubuntu-24.04-desktop-amd64.iso"), int(5.7 * G),
             _("r_download_detail", days=341, dir="~/Downloads"),
             steps=[["rm", f"{h}/Downloads/ubuntu-24.04-desktop-amd64.iso"]]),
        Note("env", _("r_node", path="~/projects/old-dashboard/node_modules"), int(870 * M),
             _("r_env_detail", days=430) + " · " + _("r_env_lock", lock="package-lock.json"),
             steps=[["rm", "-rf", f"{h}/projects/old-dashboard/node_modules"]]),
        Note("kernels", _("r_kernels", n=3), int(1.6 * G),
             _("r_kernels_detail", list="6.8.0-31, 6.8.0-40, 6.8.0-45"),
             steps=[["apt-get", "purge", "linux-image-6.8.0-31-generic", "linux-modules-6.8.0-31-generic",
                     "linux-image-6.8.0-40-generic", "linux-modules-6.8.0-40-generic"]], root=True),
        Note("ollama", _("r_ollama", name="llama3.1:8b"), int(4.6 * G),
             _("r_ollama_detail", days=203, name="llama3.1:8b"), steps=[["ollama", "rm", "llama3.1:8b"]]),
        Note("trash", _("r_trash"), int(640 * M), _("r_trash_detail"), steps=[["gio", "trash", "--empty"]]),
        Note("docker", _("r_docker", n=4), int(2.3 * G),
             _("r_docker_detail", days=143, names="postgres:13, node:16 …"),
             steps=[["docker", "image", "rm", "postgres:13", "node:16", "redis:6", "mongo:4.4"]]),
        Note("download-copies", _("r_dl_copies", n=7), int(212 * 1024**2),
             _("r_dl_copies_detail", dir="~/Downloads", names="syllabus (1).pdf, syllabus (2).pdf, lab-report(1).docx …",
               kept=4),
             steps=[["rm", *(f"/home/you/Downloads/{n}" for n in (
                 "syllabus (1).pdf", "syllabus (2).pdf", "lab-report(1).docx", "photos (1).zip", "photos (2).zip",
                 "invoice-march (1).pdf", "bootloader(1).bin"))]]),
        Note("duplicate", _("r_dup", name="wedding.mov", n=2), int(3.2 * G),
             _("r_dup_detail", keep="~/Videos/wedding.mov", copies="~/Desktop/wedding (1).mov"),
             steps=[["rm", f"{h}/Desktop/wedding (1).mov"]]),
        Note("pio-build", _("r_pio_build", path="~/projects/greenhouse/.pio"), int(640 * M),
             _("r_build_detail", days=97), steps=[["rm", "-rf", f"{h}/projects/greenhouse/.pio"]]),
        Note("vscode-ext", _("r_vscode_ext", n=6, editor="VS Code"), int(910 * M),
             _("r_vscode_ext_detail", names="ms-python.python-2024.2.1, ms-vscode.cpptools-1.19.9-linux-x64, "
               "ms-toolsai.jupyter-2024.1.0 …"),
             steps=[["rm", "-rf", f"{h}/.vscode/extensions/ms-python.python-2024.2.1"]]),
], key=lambda n: -(n.size or 0))


# ------------------------------------------------------------------ wiring
def _execute(steps, stream=None):
    ok = _real_execute(steps, stream)
    for tid, *_rest, tsteps, _note in _clean_specs():
        if any(s in steps for s in tsteps):
            _state["cleaned"].add(tid)
    for p in proposals()[0]:
        if any(s in steps for s in p.steps):
            _state["grown"].add(p.target)
    return ok


_real_execute = common.execute


def install() -> None:
    common.DEMO = True
    common.is_root = lambda: True
    common.execute = _execute
    status.filesystems = filesystems
    status.block_devices = block_devices
    deleted.find = ghosts
    status.raid_arrays = lambda path=None: []   # the demo server keeps it simple: no raid
    watch.history = lambda path=None: history()
    watch.dir_history = dir_history
    past.events = cleanups
    usage.scan = scan
    health.check_all = check_all
    clean.targets = targets
    grow.proposals = proposals
    reflect.all_notes = notes
