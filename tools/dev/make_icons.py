r"""Generate the logo assets (needs Pillow + fontTools in .venv).

  extension/icons/icon{16,32,48,128}.png, assets/logo.svg, assets/logo-512.png, assets/logo-1024.png, assets/social-preview.png

Design: dark rounded tile, white serif 「A」 (Source Han Serif SC Heavy) + blue 「字」 (Source Han Sans SC Bold).
Each glyph is scaled by its ink bounding box; the pair is centred as a unit. Fonts are SIL OFL 1.1.
"""
import os
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
USER_FONTS = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Fonts"
FONT_A = USER_FONTS / "SourceHanSerifSC-Heavy.otf"
FONT_CJK = USER_FONTS / "SourceHanSansSC-Bold.otf"
FONT_LATIN_TITLE = Path(r"C:\Windows\Fonts\Geist-Bold.ttf")
FONT_TAGLINE = USER_FONTS / "SourceHanSansSC-Medium.otf"

TILE = "#191919"
WHITE = "#ffffff"
SOCIAL_BG, SOCIAL_TITLE, SOCIAL_TAG = "#f7f7f5", "#191919", "#787774"
BLUE = "#3d9df5"
RADIUS = 0.225
SMALL = dict(cap=0.44, cjk=0.47, gap=0.03)  # <= 48px
LARGE = dict(cap=0.40, cjk=0.43, gap=0.035)  # >= 128px
SS = 4


class Glyph:
    def __init__(self, path, char):
        self.path = path
        self.font = TTFont(path)
        self.gs = self.font.getGlyphSet()
        self.name = self.font.getBestCmap()[ord(char)]
        pen = BoundsPen(self.gs)
        self.gs[self.name].draw(pen)
        self.xmin, self.ymin, self.xmax, self.ymax = pen.bounds
        self.upem = self.font["head"].unitsPerEm


def layout(size, opt, a, c):
    """Placement for both glyphs on a size x size tile: [(glyph, scale, x_origin, y_baseline)] in output pixels."""
    sa = opt["cap"] * size / (a.ymax - a.ymin)
    sc = opt["cjk"] * size / (c.ymax - c.ymin)
    wa, wc = (a.xmax - a.xmin) * sa, (c.xmax - c.xmin) * sc
    x0 = (size - (wa + opt["gap"] * size + wc)) / 2
    out = []
    for g, s, left in ((a, sa, x0), (c, sc, x0 + wa + opt["gap"] * size)):
        out.append((g, s, left - s * g.xmin, size / 2 + s * (g.ymin + g.ymax) / 2))
    return out


def render(size, opt, a, c):
    big = size * SS
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=RADIUS * big, fill=TILE)
    for (g, s, x, y), color in zip(layout(big, opt, a, c), (WHITE, BLUE)):
        ch = "A" if g is a else "字"
        font = ImageFont.truetype(str(g.path), size=round(s * g.upem))
        d.text((x, y), ch, font=font, fill=color, anchor="ls")
    return img.resize((size, size), Image.LANCZOS)


def svg(a, c, size=512):
    parts = []
    for (g, s, x, y), color in zip(layout(size, LARGE, a, c), (WHITE, BLUE)):
        pen = SVGPathPen(g.gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        g.gs[g.name].draw(TransformPen(pen, (s, 0, 0, -s, x, y)))
        parts.append(f'<path fill="{color}" d="{pen.getCommands()}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
            f'<rect width="{size}" height="{size}" rx="{RADIUS * size:.1f}" fill="{TILE}"/>' + "".join(parts) + "</svg>\n")


def social(logo):
    W, H = 1280, 640
    img = Image.new("RGB", (W, H), SOCIAL_BG)
    ls = 300
    lx, ly = 150, (H - ls) // 2
    tile = logo.resize((ls, ls), Image.LANCZOS)
    img.paste(tile, (lx, ly), tile)
    d = ImageDraw.Draw(img)
    title_f = ImageFont.truetype(str(FONT_LATIN_TITLE), 76)
    tag_f = ImageFont.truetype(str(FONT_TAGLINE), 34)
    title, tag = "Notion Font Helper", "为 Notion 桌面版自定义中西文字体"
    tb = d.textbbox((0, 0), title, font=title_f, anchor="ls")
    gb = d.textbbox((0, 0), tag, font=tag_f, anchor="ls")
    gap = 30
    block_h = (tb[3] - tb[1]) + gap + (gb[3] - gb[1])
    top = (H - block_h) / 2
    x = lx + ls + 64
    d.text((x - tb[0], top - tb[1]), title, font=title_f, fill=SOCIAL_TITLE, anchor="ls")
    d.text((x - gb[0], top + (tb[3] - tb[1]) + gap - gb[1]), tag, font=tag_f, fill=SOCIAL_TAG, anchor="ls")
    return img


def main():
    a, c = Glyph(FONT_A, "A"), Glyph(FONT_CJK, "字")
    icons = ROOT / "extension" / "icons"
    assets = ROOT / "assets"
    icons.mkdir(parents=True, exist_ok=True)
    assets.mkdir(exist_ok=True)
    for n in (16, 32, 48, 128):
        render(n, SMALL if n <= 48 else LARGE, a, c).save(icons / f"icon{n}.png")
    big = render(1024, LARGE, a, c)
    big.save(assets / "logo-1024.png")
    render(512, LARGE, a, c).save(assets / "logo-512.png")
    (assets / "logo.svg").write_text(svg(a, c), encoding="utf-8")
    social(big).save(assets / "social-preview.png")
    for p in sorted(icons.glob("*.png")) + sorted(assets.glob("*")):
        print(p.relative_to(ROOT), p.stat().st_size)


if __name__ == "__main__":
    main()
