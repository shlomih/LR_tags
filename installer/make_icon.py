"""Draws stock_tagger/icon.ico: a price tag with a small landscape on it."""
from pathlib import Path

from PIL import Image, ImageDraw

DARK, TAG, SUN = "#22303c", "#f2b84b", "#fff4d6"
img = Image.new("RGBA", (1024, 1024))
draw = ImageDraw.Draw(img)
draw.rounded_rectangle((24, 24, 1000, 1000), 210, fill=DARK)
draw.polygon([(130, 512), (340, 230), (890, 230), (890, 794), (340, 794)], fill=TAG)
draw.ellipse((252, 462, 352, 562), fill=DARK)
draw.ellipse((700, 320, 800, 420), fill=SUN)
draw.polygon([(410, 710), (570, 450), (670, 610), (730, 540), (840, 710)], fill=DARK)
img.save(Path(__file__).resolve().parent.parent / "stock_tagger" / "icon.ico",
         sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
