r"""Frame-clipped before/after screenshots of the test page with real fonts (never captures the sidebar).

  .venv\Scripts\python.exe tools\dev\shots.py [--out DIR]
"""
import argparse
import base64
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blocks as B  # noqa: E402
import cdp  # noqa: E402
import verify as V  # noqa: E402

REAL = {"schemaVersion": 1, "enabled": True, "slots": {
    "default": {"latin": "", "cjk": "LXGW WenKai"},
    "serif": {"latin": "Georgia", "cjk": "Source Han Serif SC"},
    "mono": {"latin": "JetBrains Mono", "cjk": "Maple Mono NF CN"},
    "code": {"latin": "JetBrains Mono", "cjk": "Maple Mono NF CN"},
}}
SCROLLS = [0, 700, 1500]


def clip_shot(c, root_js, path, scale=0.7):
    b = c.eval("(() => { const r = (%s).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()" % root_js)
    s = c.call("Page.captureScreenshot", format="png", clip={"x": b[0], "y": b[1], "width": b[2], "height": b[3], "scale": scale})
    Path(path).write_bytes(base64.b64decode(s["data"]))


def scroll(c, root_js, y):
    c.eval("(() => { const r = %s; const s = r.matches('.notion-scroller') ? r : r.querySelector('.notion-scroller'); s.scrollTop = %d; })()" % (root_js, y))
    time.sleep(0.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(V.ROOT / "test-artifacts" / "screens"))
    ap.add_argument("--page-title", default="Notion Font Helper 测试页")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    c, _ = cdp.active_page()
    V.require_test_page(c, a.page_title)
    original = c.eval_isolated("chrome.storage.local.get('settings').then(r => r.settings || null)")
    start = V.page_style(c)
    try:
        for style in V.STYLES:
            V.set_page_style(c, style, title=a.page_title)
            for label, s in (("before", None), ("after", REAL)):
                V.set_storage(c, s)
                time.sleep(0.6)
                for y in SCROLLS:
                    scroll(c, V.VISIBLE_FRAME, y)
                    clip_shot(c, V.VISIBLE_FRAME, out / f"{style}-{label}-{y}.png")
            scroll(c, V.VISIBLE_FRAME, 0)
    finally:
        V.set_storage(c, original)
        if start:
            V.set_page_style(c, start, title=a.page_title)
    print("saved to", out)


if __name__ == "__main__":
    main()
