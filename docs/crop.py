"""Trims the empty terminal space below the last line of text in the readme screenshots.

Used by `make screens`. Needs pillow (sudo apt install python3-pil); the tool itself doesn't.
"""
import sys

from PIL import Image

PAD = 24  # px of background kept under the last line


def crop(path: str) -> None:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    bg = im.getpixel((2, h - 2))
    px = im.load()
    last = 0
    for y in range(h):
        if any(px[x, y] != bg for x in range(0, w, 2)):
            last = y
    if last and last + PAD < h:
        im.crop((0, 0, w, last + PAD)).save(path, optimize=True)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        crop(p)
