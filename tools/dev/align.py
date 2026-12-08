r"""Alignment shots with the user's real fonts + test sizes, and drag-handle offsets (test page only).

  .venv\Scripts\python.exe tools\dev\align.py [--out DIR]
"""
import argparse
import base64
import glob
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402
import verify as V  # noqa: E402
import shots as S  # noqa: E402

BACKUP = sorted(glob.glob(str(V.ROOT / "test-artifacts" / "user-settings-backup-*.json")))[-1]
SIZES = {"default": 20, "serif": 20, "mono": 18, "code": 100}
HANDLE_JS = """((sel) => { const f = %s; const b = f.querySelector(sel); if (!b) return null; const br = b.getBoundingClientRect();
  const leaf = b.querySelector('.content-editable-leaf-rtl') || b; const lr = leaf.getBoundingClientRect();
  const lh = parseFloat(getComputedStyle(leaf).lineHeight) || lr.height; const textMid = lr.top + Math.min(lh, lr.height) / 2;
  const hs = [...document.querySelectorAll('[aria-label]')].filter(e => /拖动以移动|在下方添加|点击在下方/.test(e.getAttribute('aria-label')) && e.getBoundingClientRect().width > 0);
  return {textMid, block: [br.top, br.height], handles: hs.map(h => { const r = h.getBoundingClientRect(); return [h.getAttribute('aria-label').slice(0, 8), r.top + r.height / 2 - textMid, r.height]; })}; })(%%s)""" % V.VISIBLE_FRAME


def hover_probe(c, sel):
    c.eval("(() => { const f = %s; f.querySelector(%s).scrollIntoView({block: 'center'}); })()" % (V.VISIBLE_FRAME, json.dumps(sel)))
    time.sleep(0.5)
    pt = c.eval("(() => { const f = %s; const b = f.querySelector(%s).querySelector('.content-editable-leaf-rtl'); const r = b.getBoundingClientRect(); return [r.x + 30, r.y + 8]; })()" % (V.VISIBLE_FRAME, json.dumps(sel)))
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=pt[0], y=pt[1])
    time.sleep(0.2)
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=pt[0] + 3, y=pt[1] + 2)
    time.sleep(0.6)
    return c.eval(HANDLE_JS % json.dumps(sel))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(V.ROOT / "test-artifacts" / "align"))
    ap.add_argument("--page-title", default="Notion Font Helper 测试页")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    title = a.page_title
    bak = json.load(open(BACKUP, encoding="utf-8"))
    sized = json.loads(json.dumps(bak))
    for k, v in SIZES.items():
        sized["slots"][k]["size"] = v
    c, _ = cdp.active_page()
    V.require_test_page(c, title)
    start = V.page_style(c)
    probes = {}
    try:
        for style in V.STYLES:
            V.set_page_style(c, style, title=title)
            for label, st in (("base", bak), ("sized", sized)):
                V.set_storage(c, st)
                time.sleep(0.6)
                for i, y in enumerate((0, 600, 1300, 2200)):
                    S.scroll(c, V.VISIBLE_FRAME, y)
                    S.clip_shot(c, V.VISIBLE_FRAME, out / f"{style}-{label}-{i}.png", scale=0.8)
                S.scroll(c, V.VISIBLE_FRAME, 0)
                probes[f"{style}:{label}:h1"] = hover_probe(c, ".notion-header-block")
                probes[f"{style}:{label}:text"] = hover_probe(c, ".notion-text-block")
                S.clip_shot(c, V.VISIBLE_FRAME, out / f"{style}-{label}-hover.png", scale=0.8)
                S.scroll(c, V.VISIBLE_FRAME, 0)
        V.set_page_style(c, "default", title=title)
        V.set_storage(c, sized)
        V.set_small_text(c, True, title)
        time.sleep(0.6)
        for i, y in enumerate((0, 600)):
            S.scroll(c, V.VISIBLE_FRAME, y)
            S.clip_shot(c, V.VISIBLE_FRAME, out / f"small-sized-{i}.png", scale=0.8)
        S.scroll(c, V.VISIBLE_FRAME, 0)
    finally:
        try:
            V.set_small_text(c, False, title)
            if start:
                V.set_page_style(c, start, title=title)
        finally:
            V.set_storage(c, bak)
    (out / "handles.json").write_text(json.dumps(probes, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in probes.items():
        print(k, v and [[h[0], round(h[1], 1)] for h in v["handles"]])


if __name__ == "__main__":
    main()
