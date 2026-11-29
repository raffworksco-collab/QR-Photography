"""Render the Q Shutter Windows icon at native icon sizes."""
from pathlib import Path
from PIL import Image, ImageDraw

output = Path("gallery/assets")
scale = 8
image = Image.new("RGBA", (64 * scale, 64 * scale))
draw = ImageDraw.Draw(image)
mint = "#adf4ce"
draw.rounded_rectangle((0, 0, 511, 511), 14 * scale, fill="#0c3528")
draw.line([(120,230),(120,115),(365,115),(365,360),(120,360),(120,270)], fill=mint,width=41)
draw.line([(277,273),(407,406)],fill=mint,width=41)
image.resize((256, 256), Image.Resampling.LANCZOS).save(output / "mark.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
