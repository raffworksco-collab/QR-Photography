"""Render the Q Frame Windows icon at native icon sizes."""
from pathlib import Path
from PIL import Image, ImageDraw

output = Path("gallery/assets")
factor=8
image=Image.new("RGBA",(40*factor,40*factor))
draw=ImageDraw.Draw(image)
draw.rounded_rectangle((0,0,image.width-1,image.height-1),radius=8*factor,fill="#123d37")
ink="#eff8df"
draw.line([(x*factor,y*factor) for x,y in [(9,17),(9,9),(29,9),(29,29),(9,29),(9,22)]],fill=ink,width=4*factor)
for x,y in [(9,9),(29,9),(29,29),(9,29)]:
    draw.rectangle(((x-2)*factor,(y-2)*factor,(x+2)*factor,(y+2)*factor),fill=ink)
draw.line([(21*factor,22*factor),(32*factor,33*factor)],fill=ink,width=4*factor)
image.resize((256, 256), Image.Resampling.LANCZOS).save(output / "mark.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
