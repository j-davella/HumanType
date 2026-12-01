"""Generates humantype.ico (a keycap with a text cursor). Needs Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

S = 1024  # draw big, downsample for crisp edges
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# rounded-square background
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=220, fill=(37, 99, 235))
# keycap: darker base + lighter top
d.rounded_rectangle((170, 200, S - 170, S - 150), radius=120, fill=(23, 37, 84))
d.rounded_rectangle((190, 180, S - 190, S - 210), radius=100, fill=(241, 245, 249))

try:
    font = ImageFont.truetype("segoeuib.ttf", 400)
except OSError:
    font = ImageFont.load_default()
text = "Aa"
l, t, r, b = d.textbbox((0, 0), text, font=font)
cx, cy = S // 2 - 40, (180 + S - 210) // 2
d.text((cx - (r - l) / 2 - l, cy - (b - t) / 2 - t), text, font=font, fill=(23, 37, 84))
# text cursor bar after the letters
bx = cx + (r - l) / 2 + 40
d.rounded_rectangle((bx, cy - 170, bx + 44, cy + 170), radius=18, fill=(37, 99, 235))

out = Path(__file__).with_name("humantype.ico")
img.resize((256, 256), Image.LANCZOS).save(
    out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((256, 256), Image.LANCZOS).save(out.with_suffix(".png"))
print("wrote", out)
