"""Generate the Windows icon from the QR Photography brand artwork."""
from pathlib import Path

from PIL import Image


ASSETS = Path(__file__).resolve().parents[1] / "gallery" / "assets"
SIZES = [(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]

with Image.open(ASSETS / "mark.png") as source:
    source.convert("RGBA").save(ASSETS / "mark.ico", sizes=SIZES)
