r"""Zoomed crops of list/todo/quote/callout/toggle regions at base vs sized (test page only)."""
import base64, glob, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp, verify as V  # noqa: E402,E401

OUT = V.ROOT / "test-artifacts" / "align"
bak = json.load(open(sorted(glob.glob(str(V.ROOT / "test-artifacts" / "user-settings-backup-*.json")))[-1], encoding="utf-8"))
sized = json.loads(json.dumps(bak))
for k, v in {"default": 20, "serif": 20, "mono": 18, "code": 100}.items():
    sized["slots"][k]["size"] = v
REGIONS = {"lists": ("notion-bulleted_list-block", "notion-to_do-block"), "quote-callout": ("notion-quote-block", "notion-callout-block"), "toggle": ("notion-toggle-block", "notion-sub_header-block")}
RECT = """((a, b) => { const f = %s; const A = f.querySelector('.' + a); const all = [...f.querySelectorAll('.' + b)]; const B = all[all.length - 1];
  A.scrollIntoView({block: 'start'}); window.scrollBy(0, 0); const ra = A.getBoundingClientRect(); const rb = B.getBoundingClientRect();
  return [ra.left - 40, ra.top - 6, 520, Math.max(rb.bottom - ra.top + 12, 40)]; })(%%s, %%s)""" % V.VISIBLE_FRAME
c, _ = cdp.active_page()
title = "Notion Font Helper 测试页"
V.require_test_page(c, title)
start = V.page_style(c)
try:
    for style in V.STYLES:
        V.set_page_style(c, style, title=title)
        for label, st in (("base", bak), ("sized", sized)):
            V.set_storage(c, st); time.sleep(0.6)
            for name, (a, b) in REGIONS.items():
                r = c.eval(RECT % (json.dumps(a), json.dumps(b))); time.sleep(0.4)
                r = c.eval(RECT % (json.dumps(a), json.dumps(b)))
                s = c.call("Page.captureScreenshot", format="png", clip={"x": r[0], "y": r[1], "width": r[2], "height": r[3], "scale": 2})
                (OUT / f"crop-{style}-{label}-{name}.png").write_bytes(base64.b64decode(s["data"]))
finally:
    if start: V.set_page_style(c, start, title=title)
    V.set_storage(c, bak)
