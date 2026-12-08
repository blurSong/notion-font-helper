r"""Render assets/logo.svg in our own headless Firefox, diff it against logo-512.png and build test-artifacts/logo/final-sheet.png."""
import base64
import io
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings_preview as P  # noqa: E402

ROOT = P.ROOT
OUT = ROOT / "test-artifacts" / "logo"
OUT.mkdir(parents=True, exist_ok=True)

s = P.Session("light", 9444, OUT)
try:
    s.viewport(512, 512)
    s.b.call("browsingContext.navigate", context=s.ctx, url=(ROOT / "assets" / "logo.svg").as_uri(), wait="complete")
    import time
    time.sleep(0.8)
    shot = s.b.call("browsingContext.captureScreenshot", context=s.ctx, origin="viewport")["data"]
finally:
    s.close()

svg_png = Image.open(io.BytesIO(base64.b64decode(shot))).convert("RGBA")
svg_png.save(OUT / "svg-render.png")
ref = Image.open(ROOT / "assets" / "logo-512.png").convert("RGBA")
white = Image.new("RGBA", ref.size, "#ffffff")
a = Image.alpha_composite(white, ref).convert("L")
b = Image.alpha_composite(white, svg_png).convert("L")
diff = ImageChops.difference(a, b)
px = list(diff.get_flattened_data()) if hasattr(diff, 'get_flattened_data') else list(diff.getdata())
mean = sum(px) / len(px)
print(f"mean abs diff {mean:.3f}/255; pixels differing >32: {sum(1 for v in px if v > 32)} of {len(px)} ({sum(1 for v in px if v > 32) / len(px):.4%}); max {max(px)}")

sheet = Image.new("RGB", (1180, 900), "#808080")
d = ImageDraw.Draw(sheet)
x = 20
for bg_i, bg in enumerate(("#ffffff", "#2b2b2b")):
    d.rectangle((0, bg_i * 220, 560, bg_i * 220 + 219), fill=bg)
    x = 20
    for n in (16, 32, 48, 128):
        im = Image.open(ROOT / "extension" / "icons" / f"icon{n}.png").convert("RGBA")
        sheet.paste(im, (x, bg_i * 220 + 40), im)
        x += n + 28
    # 4x nearest-neighbour zoom of the 16px icon to judge legibility
    z = Image.open(ROOT / "extension" / "icons" / "icon16.png").convert("RGBA").resize((64, 64), Image.NEAREST)
    sheet.paste(z, (x + 20, bg_i * 220 + 40), z)
sheet.paste(svg_png.convert("RGB").resize((400, 400), Image.LANCZOS), (600, 20))
soc = Image.open(ROOT / "assets" / "social-preview.png").convert("RGB").resize((640, 320), Image.LANCZOS)
sheet.paste(soc, (20, 460))
sheet.save(OUT / "final-sheet.png")
print("sheet:", OUT / "final-sheet.png")
