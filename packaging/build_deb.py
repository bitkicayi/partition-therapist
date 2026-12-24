"""Builds dist/partition-therapist_<version>_all.deb with dpkg-deb. Run from the repo root: make deb"""
import glob
import gzip
import os
import shutil
import subprocess
import sys
import tempfile

import gen_docs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = "usr/lib/partition-therapist"


def put(tree, rel, data, mode=0o644):
    path = os.path.join(tree, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)
    os.chmod(path, mode)


def tree_size_kib(tree):
    total = 0
    for d, _dirs, files in os.walk(tree):
        if os.path.relpath(d, tree).split(os.sep)[0] == "DEBIAN":
            continue
        total += sum(os.lstat(os.path.join(d, f)).st_size for f in files)
    return (total + 1023) // 1024


def main(version, dist=os.path.join(ROOT, "dist")):
    os.umask(0o022)   # 755 directories in the package, whatever the builder's umask
    os.makedirs(dist, exist_ok=True)
    out = os.path.join(dist, f"partition-therapist_{version}_all.deb")
    with tempfile.TemporaryDirectory() as tree:
        os.chmod(tree, 0o755)
        for src in sorted(glob.glob(os.path.join(ROOT, "partition_therapist", "*.py"))):
            with open(src) as f:
                put(tree, f"{LIB}/partition_therapist/{os.path.basename(src)}", f.read())
        with open(os.path.join(ROOT, "packaging", "launcher")) as f:
            put(tree, "usr/bin/partition-therapist", f.read().replace("@LIB@", f"/{LIB}"), 0o755)
        os.symlink("partition-therapist", os.path.join(tree, "usr/bin/therapist"))
        with open(os.path.join(ROOT, "LICENSE")) as f:
            put(tree, "usr/share/doc/partition-therapist/copyright", f.read())
        with open(os.path.join(ROOT, "CHANGELOG.md"), "rb") as f:
            put(tree, "usr/share/doc/partition-therapist/changelog.gz", gzip.compress(f.read(), 9, mtime=0))
        for lang, where in (("en", "usr/share/man/man8"), ("tr", "usr/share/man/tr/man8")):
            put(tree, f"{where}/partition-therapist.8.gz", gzip.compress(gen_docs.man(lang).encode(), 9, mtime=0))
            os.symlink("partition-therapist.8.gz", os.path.join(tree, where, "therapist.8.gz"))
        comp = "usr/share/bash-completion/completions"
        put(tree, f"{comp}/partition-therapist", gen_docs.completion())
        os.symlink("partition-therapist", os.path.join(tree, comp, "therapist"))
        put(tree, "usr/share/zsh/vendor-completions/_partition-therapist", gen_docs.zsh_completion())
        fish = "usr/share/fish/vendor_completions.d"
        put(tree, f"{fish}/partition-therapist.fish", gen_docs.fish_completion())
        os.symlink("partition-therapist.fish", os.path.join(tree, fish, "therapist.fish"))
        with open(os.path.join(ROOT, "packaging", "partition-therapist.desktop")) as f:
            put(tree, "usr/share/applications/partition-therapist.desktop", f.read().replace("@BIN@", "/usr/bin"))
        for extra in sorted(glob.glob(os.path.join(ROOT, "packaging", "systemd", "*"))):
            with open(extra) as f:
                put(tree, f"usr/lib/systemd/system/{os.path.basename(extra)}", f.read().replace("@BIN@", "/usr/bin"))
        with open(os.path.join(ROOT, "packaging", "control")) as f:
            control = f.read().replace("@VERSION@", version).replace("@SIZE@", str(tree_size_kib(tree)))
        put(tree, "DEBIAN/control", control)
        for script in ("postinst", "prerm", "postrm"):
            src = os.path.join(ROOT, "packaging", script)
            if os.path.exists(src):
                with open(src) as f:
                    put(tree, f"DEBIAN/{script}", f.read(), 0o755)
        subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", tree, out], check=True)
    print(out)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or not sys.argv[1]:
        sys.exit("usage: build_deb.py VERSION [FOLDER]")
    if not shutil.which("dpkg-deb"):
        sys.exit("dpkg-deb is missing (it comes with dpkg, so: not on debian/ubuntu?)")
    main(*sys.argv[1:])
