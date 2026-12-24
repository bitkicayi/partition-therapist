"""Turns a folder of .deb files into a signed apt repository (flat: one folder, every architecture).

    python3 packaging/apt_repo.py KEY_FINGERPRINT URL DEB_FOLDER OUTPUT_FOLDER

The key must already be in gpg's keyring. Needs apt-ftparchive (apt-utils) and gpg.
"""
import glob
import os
import shutil
import subprocess
import sys

NAME = "partition-therapist"

INDEX = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{name}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:3rem auto;padding:0 1rem}}
pre{{overflow-x:auto;padding:1rem;border:1px solid #8886}}</style>
<h1>{name}, by apt</h1>
<p>once, to meet:</p>
<pre>sudo wget -qO /usr/share/keyrings/{name}.gpg {url}/{name}.gpg
sudo wget -qO /etc/apt/sources.list.d/{name}.sources {url}/{name}.sources
sudo apt update && sudo apt install {name}</pre>
<p>after that, <code>apt upgrade</code> keeps you in touch. signing key:<br><code>{key}</code></p>
<p><a href="https://github.com/bitkicayi/{name}">what is this</a></p>
"""

SOURCES = """Types: deb
URIs: {url}/
Suites: ./
Signed-By: /usr/share/keyrings/{name}.gpg
"""


def build(key: str, url: str, debs: str, out: str) -> None:
    url = url.rstrip("/")
    found = sorted(glob.glob(os.path.join(debs, "*.deb")))
    if not found:
        sys.exit(f"no .deb files in {debs}")
    os.makedirs(out)            # a fresh folder, always
    for d in found:
        shutil.copy(d, out)

    def make(name, argv):
        with open(os.path.join(out, name), "wb") as f:
            subprocess.run(argv, cwd=out, stdout=f, check=True)

    def gpg(*args):
        subprocess.run(["gpg", "--batch", "--yes", "--local-user", key, *args], cwd=out, check=True)

    make("Packages", ["apt-ftparchive", "packages", "."])
    with open(os.path.join(out, "Packages")) as f:      # apt-ftparchive skips a broken .deb and says all is well
        listed = sum(ln.startswith("Package: ") for ln in f)
    if listed != len(found):
        sys.exit(f"{len(found)} .deb files, but only {listed} could be read")
    subprocess.run(["gzip", "-9nk", "Packages"], cwd=out, check=True)
    rel = [x for k, v in (("Origin", NAME), ("Label", NAME), ("Suite", "stable"), ("Architectures", "all"))
           for x in ("-o", f"APT::FTPArchive::Release::{k}={v}")]
    text = subprocess.run(["apt-ftparchive", *rel, "release", "."], cwd=out, stdout=subprocess.PIPE, check=True).stdout
    with open(os.path.join(out, "Release"), "wb") as f:      # written after: it must not list itself
        f.write(text)
    gpg("--clearsign", "-o", "InRelease", "Release")
    gpg("--armor", "--detach-sign", "-o", "Release.gpg", "Release")
    make(f"{NAME}.gpg", ["gpg", "--batch", "--export", key])
    for name, body in ((f"{NAME}.sources", SOURCES), ("index.html", INDEX)):
        with open(os.path.join(out, name), "w") as f:
            f.write(body.format(name=NAME, url=url, key=key))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    build(*sys.argv[1:])
