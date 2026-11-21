"""Render the Q Shutter Windows icon at native icon sizes."""
from pathlib import Path
from PIL import Image, ImageDraw

output = Path("gallery/assets")
scale = 8
image = Image.new("RGBA", (64 * scale, 64 * scale))
draw = ImageDraw.Draw(image)
mint = "#adf4ce"
draw.rounded_rectangle((0, 0, 511, 511), 14 * scale, fill="#0c3528")
draw.ellipse((84, 84, 396, 396), outline=mint, width=7 * scale)
draw.line([(40 * scale, 41 * scale), (51 * scale, 52 * scale)], fill=mint, width=7 * scale)
draw.line([(14 * scale, 30 * scale), (30 * scale, 30 * scale), (38 * scale, 16 * scale)], fill=mint, width=26)
draw.line([(30 * scale, 30 * scale), (39 * scale, 45 * scale)], fill=mint, width=26)
image.resize((256, 256), Image.Resampling.LANCZOS).save(output / "mark.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
