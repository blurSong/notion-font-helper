"""Generate extension/icons/*.png ("Aa" on a rounded square). Needs Pillow (.venv)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[2] / "extension" / "icons"
SCALE = 8
FONTS = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]


def load_font(px):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


def render(size):
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=(35, 131, 226, 255))
    font = load_font(int(s * (0.62 if size <= 32 else 0.56)))
    d.text((s / 2, s / 2), "Aa", font=font, fill="white", anchor="mm")
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for n in (16, 32, 48, 128):
        render(n).save(OUT / f"icon{n}.png")
        print("wrote", OUT / f"icon{n}.png")
