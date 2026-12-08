"""Font oracle census against a live Notion page (first version; refined live).

Run with the .venv python while Notion is up with the debug port:
  .venv\\Scripts\\python.exe tools\\dev\\verify.py [--port 9333] [--no-switch]

1. Baseline (extension disabled) census for each page style (default, serif, mono).
2. Distinct test fonts in all four slots, census again.
3. Compare: only elements that the baseline renders in a slot's Notion stack may change; UI never changes.
Output: test-artifacts/<timestamp>/report.json + summary.txt (+ screenshots).
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
STYLES = ["default", "serif", "mono"]
STYLE_LABEL = {"default": "默认", "serif": "衬线", "mono": "等宽"}
SIGNATURE = {"default": "Segoe UI Variable", "serif": "Lyon-Text", "mono": "iawriter-mono", "code": "SFMono-Regular"}
TEST_SLOTS = {s: {"latin": f"NFH {s} Latin", "cjk": f"NFH {s} CJK"} for s in ["default", "serif", "mono", "code"]}
TEST_SETTINGS = {"schemaVersion": 1, "enabled": True, "slots": TEST_SLOTS}
OFF_SETTINGS = {"schemaVersion": 1, "enabled": False, "slots": TEST_SLOTS}

# Regions in precedence order; page surfaces are 'frame' and 'peek'. The tab-bar selector is a guess.
REGIONS = [("peek", ".notion-peek-renderer"), ("overlay", ".notion-overlay-container"),
           ("sidebar", ".notion-sidebar-container"), ("topbar", ".notion-topbar"),
           ("tabbar", "[class*='tab-bar' i], [class*='tabbar' i]"), ("frame", ".notion-frame")]

CENSUS_JS = """(regions => {
  const out = [], seen = new Map();
  const regionOf = el => { for (const [n, s] of regions) if (el.closest(s)) return n; return 'other'; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
  for (let el = w.currentNode; el; el = w.nextNode()) {
    if (!el.tagName || ['SCRIPT','STYLE','NOSCRIPT'].includes(el.tagName)) continue;
    let direct = '';
    for (const n of el.childNodes) if (n.nodeType === 3 && n.nodeValue.trim()) { direct = n.nodeValue.trim(); break; }
    if (!direct) continue;
    const region = regionOf(el);
    const parts = []; let root = null;
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      parts.push(e.tagName.toLowerCase() + (typeof e.className === 'string' && e.classList[0] ? '.' + e.classList[0] : ''));
      if (e.dataset && e.dataset.blockId) { root = e.dataset.blockId; break; }
    }
    const base = (root || region) + '|' + parts.join('<');
    const n = (seen.get(base) || 0) + 1; seen.set(base, n);
    out.push({ key: base + '#' + n, region, family: getComputedStyle(el).fontFamily, text: direct.slice(0, 30) });
  }
  return out;
})(%s)"""

STYLE_JS = """(() => { const p = document.querySelector('.notion-peek-renderer .notion-page-content, .notion-frame .notion-page-content');
  const f = p ? (p.style.fontFamily || '') : null; return f === null ? null : f.includes('Lyon-Text') ? 'serif' : f.includes('iawriter-mono') ? 'mono' : 'default'; })()"""

CLICK_TEXT_JS = """(t => { const c = [...document.querySelectorAll('[role=menuitem],[role=button],div,span')]
  .filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim() === t))
  .filter(e => e.getBoundingClientRect().width > 0);
  if (!c.length) return null; const r = c[0].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })(%s)"""


def census(c):
    return c.eval(CENSUS_JS % json.dumps(REGIONS))


def current_style(c):
    return c.eval(STYLE_JS)


def set_storage(c, key, value):
    c.eval_isolated(f"chrome.storage.local.set({{{key}: {json.dumps(value)}}})")
    time.sleep(0.6)


def set_page_style(c, style):
    if current_style(c) == style:
        return
    c.click_selector(".notion-topbar-more-button")
    time.sleep(0.5)
    pt = c.eval(CLICK_TEXT_JS % json.dumps(STYLE_LABEL[style]))
    if not pt:
        raise RuntimeError(f"style option {STYLE_LABEL[style]} not found in the page menu")
    c.mouse(*pt)
    time.sleep(0.5)
    c.key("Escape", "Escape", 27)
    time.sleep(0.8)
    if current_style(c) != style:
        raise RuntimeError(f"could not switch page style to {style}")


def expected_changes(style, base, serif_base):
    """key -> slot expected to be applied."""
    exp = {}
    for e in base:
        fam = e["family"]
        if e["region"] not in ("frame", "peek"):
            continue
        if SIGNATURE["code"] in fam.split(",")[0]:
            exp[e["key"]] = "code"
    ref = serif_base if style == "default" else base
    sig = SIGNATURE["serif"] if style == "default" else SIGNATURE[style]
    for e in ref:
        if e["region"] in ("frame", "peek") and sig in e["family"].split(",")[0]:
            exp.setdefault(e["key"], style)
    return exp


def compare(style, base, after, serif_base):
    exp = expected_changes(style, base, serif_base)
    a = {e["key"]: e for e in after}
    fails, ok_changed, ok_same = [], 0, 0
    for e in base:
        got = a.get(e["key"])
        if got is None:
            continue
        slot = exp.get(e["key"])
        if slot:
            if f'NFH {slot} Latin' in got["family"]:
                ok_changed += 1
            else:
                fails.append({"kind": "not-applied", "slot": slot, **_row(e, got)})
        elif got["family"] == e["family"]:
            ok_same += 1
        else:
            fails.append({"kind": "unexpected-change", **_row(e, got)})
    missing = [k for k in exp if k not in a]
    return {"style": style, "elements": len(base), "expected_changed": len(exp), "ok_changed": ok_changed,
            "ok_unchanged": ok_same, "missing_after": missing, "failures": fails}


def _row(b, a):
    return {"key": b["key"], "region": b["region"], "text": b["text"], "before": b["family"], "after": a["family"]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=cdp.PORT)
    p.add_argument("--no-switch", action="store_true", help="only census the current page style")
    a = p.parse_args()

    out = ROOT / "test-artifacts" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    c, target = cdp.active_page(a.port)
    original = c.eval_isolated("chrome.storage.local.get('settings').then(r => r.settings || null)")
    start_style = current_style(c)
    if start_style is None:
        raise SystemExit("no .notion-page-content found; open a page first")
    styles = [start_style] if a.no_switch else STYLES
    base, after = {}, {}
    try:
        set_storage(c, "settings", OFF_SETTINGS)
        for s in styles:
            set_page_style(c, s)
            base[s] = census(c)
            c.screenshot(str(out / f"base-{s}.png"))
        set_storage(c, "settings", TEST_SETTINGS)
        for s in styles:
            set_page_style(c, s)
            after[s] = census(c)
            c.screenshot(str(out / f"after-{s}.png"))
    finally:
        set_storage(c, "settings", original) if original else c.eval_isolated("chrome.storage.local.remove('settings')")
        if not a.no_switch and start_style:
            set_page_style(c, start_style)

    serif_base = base.get("serif", [])
    results = [compare(s, base[s], after[s], serif_base) for s in styles]
    ui_fail = [f for r in results for f in r["failures"] if f["region"] not in ("frame", "peek")]
    report = {"target": target["url"], "start_style": start_style, "results": results,
              "regions": {s: sorted({e["region"] for e in base[s]}) for s in styles}}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"target: {target['url']}"]
    for r in results:
        lines.append(f"[{r['style']}] elements={r['elements']} changed ok={r['ok_changed']}/{r['expected_changed']} "
                     f"unchanged ok={r['ok_unchanged']} failures={len(r['failures'])} missing={len(r['missing_after'])}")
        for f in r["failures"][:15]:
            lines.append(f"    {f['kind']} {f['region']} {f['key']} {f['text']!r}\n      {f['before'][:60]} -> {f['after'][:60]}")
    lines.append(f"UI-region failures: {len(ui_fail)}")
    ok = not ui_fail and all(not r["failures"] for r in results)
    lines.append("RESULT: " + ("PASS" if ok else "FAIL"))
    (out / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print("artifacts:", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
