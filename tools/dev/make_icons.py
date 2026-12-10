r"""Generate the logo assets (needs Pillow + fontTools in .venv).

  extension/icons/icon{16,32,48,128}.png, assets/logo.svg, assets/logo-512.png, assets/logo-1024.png, assets/social-preview.png

Design: a black-and-white box in perspective (white front face with a black border, black top/left depth faces) with a
black serif "A" (Source Han Serif SC Heavy) on the front. Raster and SVG share one layout (`build`). Font is SIL OFL 1.1.
"""
import math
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
FONT_LATIN_TITLE = Path(r"C:\Windows\Fonts\Geist-Bold.ttf")
FONT_TAGLINE = Path(r"C:\Windows\Fonts\Geist-Regular.ttf")

INK = "#111111"
WHITE = "#ffffff"
FRONT = [(0.25, 0.25), (0.87, 0.21), (0.88, 0.87), (0.26, 0.90)]  # TL, TR, BR, BL
DEPTH = (-0.10, -0.08)
R = 0.035
FACE_R = 0.7 * R
LARGE = dict(stroke=0.055, a_h=0.40)
SMALL = dict(stroke=0.07, a_h=0.44)  # <= 48px
FIT = 0.88
SS = 8


def add(p, q):
    return (p[0] + q[0], p[1] + q[1])


def rounded(points, r):
    """Closed polygon with convex corners rounded by quadratic Béziers: [('M', p), ('L', p), ('Q', c, p), ...]."""
    n = len(points)
    corners = []
    for i, p in enumerate(points):
        prev, nxt = points[i - 1], points[(i + 1) % n]
        e1 = (prev[0] - p[0], prev[1] - p[1])
        e2 = (nxt[0] - p[0], nxt[1] - p[1])
        l1, l2 = math.hypot(*e1), math.hypot(*e2)
        u1, u2 = (e1[0] / l1, e1[1] / l1), (e2[0] / l2, e2[1] / l2)
        theta = math.acos(max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1])))
        t = min(r / math.tan(theta / 2), l1 / 2, l2 / 2)
        corners.append(((p[0] + u1[0] * t, p[1] + u1[1] * t), p, (p[0] + u2[0] * t, p[1] + u2[1] * t)))
    cmds = [("M", corners[0][2])]
    for i in range(1, n + 1):
        a, p, b = corners[i % n]
        cmds.append(("L", a))
        cmds.append(("Q", p, b))
    return cmds


def inset(points, d):
    """Polygon offset inward by d (each edge line moved toward the centroid, neighbours intersected)."""
    n = len(points)
    cx = sum(p[0] for p in points) / n
    cy = sum(p[1] for p in points) / n
    lines = []
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        nx, ny = -dy / ln, dx / ln
        if (cx - a[0]) * nx + (cy - a[1]) * ny < 0:
            nx, ny = -nx, -ny
        lines.append(((a[0] + nx * d, a[1] + ny * d), (dx, dy)))
    out = []
    for i in range(n):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        det = d1[0] * d2[1] - d1[1] * d2[0]
        s = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / det
        out.append((p1[0] + d1[0] * s, p1[1] + d1[1] * s))
    return out


def flatten(cmds, steps=24):
    pts = []
    cur = None
    for c in cmds:
        if c[0] in "ML":
            cur = c[1]
            pts.append(cur)
        else:
            ctrl, end = c[1], c[2]
            for k in range(1, steps + 1):
                t = k / steps
                pts.append(((1 - t) ** 2 * cur[0] + 2 * (1 - t) * t * ctrl[0] + t * t * end[0],
                            (1 - t) ** 2 * cur[1] + 2 * (1 - t) * t * ctrl[1] + t * t * end[1]))
            cur = end
    return pts


def transform_cmds(cmds, f):
    return [(c[0], *[f(p) for p in c[1:]]) for c in cmds]


def polygon_centroid(pts):
    a = cx = cy = 0.0
    for i, p in enumerate(pts):
        q = pts[(i + 1) % len(pts)]
        cr = p[0] * q[1] - q[0] * p[1]
        a += cr
        cx += (p[0] + q[0]) * cr
        cy += (p[1] + q[1]) * cr
    return (cx / (3 * a), cy / (3 * a))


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


def build(size, opt, glyph):
    """Layout in output pixels: silhouette cmds, white-face cmds, and the glyph's (scale, x_origin, y_baseline)."""
    back = lambda p: add(p, DEPTH)
    tl, tr, br, bl = FRONT
    sil = rounded([back(tl), back(tr), tr, br, bl, back(bl)], R)
    face_pts = inset(FRONT, opt["stroke"])
    face = rounded(face_pts, FACE_R)
    flat = flatten(sil)
    xs, ys = [p[0] for p in flat], [p[1] for p in flat]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    k = FIT * size / max(w, h)
    ox = size / 2 - k * (min(xs) + max(xs)) / 2
    oy = size / 2 - k * (min(ys) + max(ys)) / 2
    f = lambda p: (p[0] * k + ox, p[1] * k + oy)
    fc = f(polygon_centroid(face_pts))
    s = opt["a_h"] * size / (glyph.ymax - glyph.ymin)
    gx = fc[0] - s * (glyph.xmin + glyph.xmax) / 2
    gy = fc[1] + s * (glyph.ymin + glyph.ymax) / 2
    return transform_cmds(sil, f), transform_cmds(face, f), (s, gx, gy)


def render(size, opt, glyph):
    big = size * SS
    sil, face, (s, gx, gy) = build(big, opt, glyph)
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon(flatten(sil), fill=INK)
    d.polygon(flatten(face), fill=WHITE)
    d.text((gx, gy), "A", font=ImageFont.truetype(str(glyph.path), size=round(s * glyph.upem)), fill=INK, anchor="ls")
    return img.resize((size, size), Image.LANCZOS)


def num(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def path_d(cmds):
    out = []
    for c in cmds:
        out.append(c[0] + " ".join(f"{num(p[0])} {num(p[1])}" for p in c[1:]))
    return "".join(out) + "Z"


def svg(glyph, size=512):
    sil, face, (s, gx, gy) = build(size, LARGE, glyph)
    pen = SVGPathPen(glyph.gs, ntos=num)
    glyph.gs[glyph.name].draw(TransformPen(pen, (s, 0, 0, -s, gx, gy)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
            f'<path fill="{INK}" d="{path_d(sil)}"/><path fill="{WHITE}" d="{path_d(face)}"/>'
            f'<path fill="{INK}" d="{pen.getCommands()}"/></svg>\n')


def social(logo):
    W, H = 1280, 640
    img = Image.new("RGB", (W, H), "#ffffff")
    ls = 300
    ly = (H - ls) // 2
    tile = logo.resize((ls, ls), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    title_f = ImageFont.truetype(str(FONT_LATIN_TITLE), 76)
    title, tag = "Notion Font Helper", "Custom Latin and CJK fonts for Notion Desktop"
    tb = d.textbbox((0, 0), title, font=title_f, anchor="ls")
    # largest tagline size <= 34 that is no wider than the title
    for tag_size in range(34, 10, -1):
        tag_f = ImageFont.truetype(str(FONT_TAGLINE), tag_size)
        gb = d.textbbox((0, 0), tag, font=tag_f, anchor="ls")
        if gb[2] - gb[0] <= tb[2] - tb[0]:
            break
    # centre the group by visible bounds: the cube's visible left edge and the text block's right edge get equal margins
    visible_left = tile.getchannel("A").getbbox()[0]
    text_w = max(tb[2] - tb[0], gb[2] - gb[0])
    lx = round((W - ls - 64 - text_w - visible_left) / 2)
    img.paste(tile, (lx, ly), tile)
    gap = 30
    block_h = (tb[3] - tb[1]) + gap + (gb[3] - gb[1])
    top = (H - block_h) / 2
    x = lx + ls + 64
    d.text((x - tb[0], top - tb[1]), title, font=title_f, fill="#111111", anchor="ls")
    d.text((x - gb[0], top + (tb[3] - tb[1]) + gap - gb[1]), tag, font=tag_f, fill="#787774", anchor="ls")
    return img


def main():
    a = Glyph(FONT_A, "A")
    icons = ROOT / "extension" / "icons"
    assets = ROOT / "assets"
    icons.mkdir(parents=True, exist_ok=True)
    assets.mkdir(exist_ok=True)
    for n in (16, 32, 48, 128):
        render(n, SMALL if n <= 48 else LARGE, a).save(icons / f"icon{n}.png")
    big = render(1024, LARGE, a)
    big.save(assets / "logo-1024.png")
    render(512, LARGE, a).save(assets / "logo-512.png")
    (assets / "logo.svg").write_text(svg(a), encoding="utf-8")
    social(big).save(assets / "social-preview.png")
    ico_sizes = (256, 128, 64, 48, 32, 24, 16)
    frames = [render(n, SMALL if n <= 48 else LARGE, a) for n in ico_sizes]
    installer = ROOT / "installer"
    installer.mkdir(exist_ok=True)
    frames[0].save(installer / "icon.ico", format="ICO", sizes=[(n, n) for n in ico_sizes], append_images=frames[1:])
    for p in sorted(icons.glob("*.png")) + sorted(assets.glob("*")):
        print(p.relative_to(ROOT), p.stat().st_size)


if __name__ == "__main__":
    main()
