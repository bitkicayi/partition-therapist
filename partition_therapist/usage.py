"""Per-directory space analysis (ncdu-like, read-only)."""
from __future__ import annotations

import heapq
import os
import stat


CHILDREN = 3     # how many of the biggest things inside each entry are kept


def scan(path: str, top_files: int = 10, one_fs: bool = True, progress=None, inodes: bool = False) -> dict:
    """Disk space taken by each entry directly under `path`.

    With `inodes`, every "size" is a number of files and directories instead of bytes,
    and there is no list of biggest files.

    Returns {path, total, entries:[{name,path,size,is_dir,other_fs,children}], files:[{path,size}], errors}.
    `children` are the few biggest things directly inside an entry: [{name,path,size,is_dir}].
    Hard links are counted once; with `one_fs` other filesystems are not entered.
    """
    path = os.path.abspath(path)
    root_dev = os.lstat(path).st_dev
    seen_inodes: set[tuple[int, int]] = set()
    biggest: list[tuple[int, str]] = []
    errors = 0
    counter = 0

    def weigh(st: os.stat_result) -> int:
        return 1 if inodes else st.st_blocks * 512

    def size_of(p: str, st: os.stat_result, children: list[dict]) -> int:
        nonlocal errors, counter
        if st.st_nlink > 1 and not stat.S_ISDIR(st.st_mode):
            key = (st.st_dev, st.st_ino)
            if key in seen_inodes:
                return 0
            seen_inodes.add(key)
        total = weigh(st)
        if stat.S_ISREG(st.st_mode):
            if len(biggest) < top_files:
                heapq.heappush(biggest, (total, p))
            elif total > biggest[0][0]:
                heapq.heapreplace(biggest, (total, p))
            return total
        if not stat.S_ISDIR(st.st_mode):
            return total
        if one_fs and st.st_dev != root_dev:
            return 0
        dirs: dict[str, int] = {}                 # directly inside p: directory -> size
        loose: list[tuple[int, str]] = []         # directly inside p: its biggest other files
        stack: list[tuple[str, str | None]] = [(p, None)]
        while stack:
            d, child = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                errors += 1
                continue
            with it:
                for e in it:
                    try:
                        est = e.stat(follow_symlinks=False)
                    except OSError:
                        errors += 1
                        continue
                    if est.st_nlink > 1 and not stat.S_ISDIR(est.st_mode):
                        key = (est.st_dev, est.st_ino)
                        if key in seen_inodes:
                            continue
                        seen_inodes.add(key)
                    b = weigh(est)
                    total += b
                    sub = child
                    if child is not None:
                        dirs[child] += b
                    elif stat.S_ISDIR(est.st_mode):
                        sub = e.name
                        dirs[sub] = b
                    elif len(loose) < CHILDREN:
                        heapq.heappush(loose, (b, e.name))
                    elif b > loose[0][0]:
                        heapq.heapreplace(loose, (b, e.name))
                    if stat.S_ISDIR(est.st_mode):
                        if not one_fs or est.st_dev == root_dev:
                            stack.append((e.path, sub))
                    elif stat.S_ISREG(est.st_mode):
                        if len(biggest) < top_files:
                            heapq.heappush(biggest, (b, e.path))
                        elif b > biggest[0][0]:
                            heapq.heapreplace(biggest, (b, e.path))
                    counter += 1
                    if progress and counter % 5000 == 0:
                        progress(counter)
        inside = [(s, n, True) for n, s in dirs.items()] + [(s, n, False) for s, n in loose]
        children += [{"name": n, "path": os.path.join(p, n), "size": s, "is_dir": isdir}
                     for s, n, isdir in heapq.nlargest(CHILDREN, inside) if s]
        return total

    entries = []
    try:
        children = list(os.scandir(path))
    except OSError:
        children = []
        errors += 1
    for e in children:
        try:
            st = e.stat(follow_symlinks=False)
        except OSError:
            errors += 1
            continue
        other_fs = one_fs and st.st_dev != root_dev
        children_of: list[dict] = []
        entries.append({
            "name": e.name,
            "path": e.path,
            "size": 0 if other_fs else size_of(e.path, st, children_of),
            "is_dir": stat.S_ISDIR(st.st_mode),
            "other_fs": other_fs,
            "children": children_of,
        })
    entries.sort(key=lambda x: x["size"], reverse=True)
    files = [] if inodes else [{"path": p, "size": s} for s, p in sorted(biggest, reverse=True)]
    return {
        "path": path,
        "total": sum(x["size"] for x in entries),
        "entries": entries,
        "files": files,
        "errors": errors,
        "inodes": inodes,
    }
