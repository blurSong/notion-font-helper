"""Font oracle census against the live test page.

  .venv\\Scripts\\python.exe tools\\dev\\verify.py [--port 9333] [--page-title "Notion Font Helper 测试页"] [--quick]

The test page must be open in the visible Notion tab. For every page style (默认/衬线/等宽) the script takes a
baseline census (no settings), then census runs for four scenarios:
  a_all       all four slots set to fake names
  b_code      only code
  c_serif     only serif
  d_disabled  enabled:false with all slots set (must equal baseline)
plus a live-update latency probe (e). An element must change iff Notion renders it in the page font of the
reference style (serif stack in the serif baseline, for default pages too) or in the code stack, and its slot is set;
everything else (all UI regions) must stay identical. Extra states: database views, side peek, the page "…" menu.
Settings and page styles are always restored. Text is only recorded for page surfaces (test page / its peek);
UI regions record fonts only. Output: test-artifacts/<timestamp>/{report.json,summary.txt}.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blocks as B  # noqa: E402
import cdp  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
STYLES = ["default", "serif", "mono"]
STYLE_LABEL = {"default": "默认", "serif": "衬线体", "mono": "等宽体"}
SLOTS = ["default", "serif", "mono", "code"]
PAGE_SIG = {"serif": "Lyon-Text", "mono": "iawriter-mono"}
CODE_SIG = "SFMono-Regular"
PAGE_REGIONS = ("frame", "peek")
VIEWS = ["表格", "看板", "画廊", "列表"]


def settings_with(**slots):
    return {"schemaVersion": 2, "enabled": True,
            "slots": {s: ({"latin": f"NFH {s} Latin", "cjk": f"NFH {s} CJK"} if s in slots else {"latin": "", "cjk": ""}) for s in SLOTS}}


NOTION_PX = {"default": 16, "serif": 17, "mono": 15}
NOTION_SMALL_PX = {"default": 14, "serif": 15, "mono": 14}
SIZE_SCENARIO = {"schemaVersion": 2, "enabled": True, "slots": {
    "default": {"latin": "", "cjk": "", "size": 20}, "serif": {"latin": "", "cjk": "", "size": 20},
    "mono": {"latin": "", "cjk": "", "size": 18}, "code": {"latin": "", "cjk": "", "size": 100}}}
SIZE_TOL = 0.1
ALL = settings_with(**{s: 1 for s in SLOTS})
SCENARIOS = {
    "a_all": ALL,
    "b_code": settings_with(code=1),
    "c_serif": settings_with(serif=1),
    "d_disabled": {**ALL, "enabled": False},
}

# Regions in precedence order. UI regions are never read for text. Hidden tabs (aria-hidden roots) are skipped.
REGIONS = [("peek", ".notion-peek-renderer"), ("overlay", ".notion-overlay-container"),
           ("sidebar", ".notion-sidebar-container"), ("topbar", ".notion-topbar"),
           ("frame", ".notion-frame"), ("tabbar", "[role=tab]")]

CENSUS_JS = """((regions, only) => {
  const out = [], seen = new Map();
  const hidden = [...document.querySelectorAll('[aria-hidden=true]')].filter(h => h.matches('.notion-frame,.notion-peek-renderer,.notion-topbar') || h.querySelector('.notion-frame,.notion-peek-renderer,.notion-topbar'));
  const regionOf = el => { for (const [n, s] of regions) if (el.closest(s)) return n; return 'other'; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
  for (let el = w.currentNode; el; el = w.nextNode()) {
    if (!el.tagName || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'svg'].includes(el.tagName)) continue;
    let direct = '';
    for (const n of el.childNodes) if (n.nodeType === 3 && n.nodeValue.trim()) { direct = n.nodeValue.trim(); break; }
    if (!direct) continue;
    if (hidden.some(h => h.contains(el))) continue;
    const region = regionOf(el);
    if (only && !only.includes(region)) continue;
    const parts = []; let root = null;
    for (let e = el; e && e !== document.body && parts.length < 9; e = e.parentElement) {
      parts.push(e.tagName.toLowerCase() + (typeof e.className === 'string' && e.classList[0] ? '.' + e.classList[0] : ''));
      if (e.dataset && e.dataset.blockId) { root = e.dataset.blockId; break; }
    }
    const base = (root || region) + '|' + parts.join('<');
    const n = (seen.get(base) || 0) + 1; seen.set(base, n);
    const page = region === 'frame' || region === 'peek';
    const cs = getComputedStyle(el);
    out.push({ key: base + '#' + n, region, family: cs.fontFamily, size: parseFloat(cs.fontSize), lh: cs.lineHeight, text: page ? direct.slice(0, 30) : null,
      inContent: !!el.closest('.notion-page-content'), psize: el.parentElement ? parseFloat(getComputedStyle(el.parentElement).fontSize) : null });
  }
  return out;
})(%s, %s)"""

VISIBLE_FRAME = "[...document.querySelectorAll('.notion-frame')].find(f => !f.closest('[aria-hidden=true]'))"
VISIBLE_PEEK = "[...document.querySelectorAll('.notion-peek-renderer')].find(f => !f.closest('[aria-hidden=true]') && f.getBoundingClientRect().width > 0 && f.getBoundingClientRect().x < innerWidth)"


def sleep(s):
    time.sleep(s)


SCROLL_JS = """((_, y) => { const r = %s; const s = r && (r.matches('.notion-scroller') ? r : r.querySelector('.notion-scroller'));
  if (!s) return null; if (y === null) return [s.scrollTop, s.scrollHeight, s.clientHeight]; s.scrollTop = y; return s.scrollTop; })"""


def census(c, only=None):
    """Census while scrolling the visible page surfaces top to bottom (Notion virtualizes long pages); union by key."""
    seen = {}
    surfaces = [VISIBLE_FRAME] + ([VISIBLE_PEEK] if c.eval("!!(%s)" % VISIBLE_PEEK) else [])
    for surf in surfaces:
        js = SCROLL_JS % surf
        info = c.eval(js + "(0, null)")
        positions = [0]
        if info:
            top, height, view = info
            positions = list(range(0, max(int(height - view), 0) + 1, max(int(view * 0.6), 100)))
            if positions[-1] < height - view:
                positions.append(int(height - view))
        for y in positions:
            if info:
                c.eval(js + f"(0, {y})")
                sleep(0.25)
            for e in c.eval(CENSUS_JS % (json.dumps(REGIONS), json.dumps(only))):
                seen.setdefault(e["key"], e)
        if info:
            c.eval(js + "(0, 0)")
    return list(seen.values())


def page_title(c):
    return c.eval("(() => { const f = %s; const h = f && f.querySelector('h1'); return h ? h.textContent : null; })()" % VISIBLE_FRAME)


def require_test_page(c, title):
    got = page_title(c)
    if got != title:
        raise SystemExit(f"aborting: active page title is not {title!r}")


def set_storage(c, settings):
    if settings is None:
        c.eval_isolated("chrome.storage.local.remove('settings')")
    else:
        c.eval_isolated("chrome.storage.local.set({settings: %s})" % json.dumps(settings))
    sleep(0.5)


def page_style(c, surface="frame"):
    root = VISIBLE_FRAME if surface == "frame" else VISIBLE_PEEK
    return c.eval("(() => { const s = %s; const p = s && s.querySelector('.notion-page-content'); if (!p) return null;"
                  " const f = p.style.fontFamily || ''; return f.includes('Lyon-Text') ? 'serif' : f.includes('iawriter-mono') ? 'mono' : 'default'; })()" % root)


def open_actions_menu(c, surface):
    if surface == "frame":
        sel = "[...document.querySelectorAll('[aria-label=\"操作\"]')].find(e => !e.closest('[aria-hidden=true]'))"
    else:
        sel = "[...(%s).querySelectorAll('[aria-label=\"操作\"]')][0]" % VISIBLE_PEEK
    pt = c.eval("(() => { const b = %s; if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()" % sel)
    if not pt:
        raise RuntimeError("actions button not found for " + surface)
    c.mouse(*pt)
    sleep(0.8)


def close_menus(c):
    for _ in range(3):
        if not c.eval("!!document.querySelector('.notion-overlay-container [role=dialog],.notion-overlay-container [role=menu]')"):
            break
        c.key("Escape", "Escape", 27)
        sleep(0.4)


def set_page_style(c, style, surface="frame", title=None):
    if title and surface == "frame":
        require_test_page(c, title)
    if page_style(c, surface) == style:
        return
    close_menus(c)
    open_actions_menu(c, surface)
    for _ in range(3):
        B.click_text(c, "外观和布局")
        sleep(1.2)
        if B._find_text(c, STYLE_LABEL[style], "body", True):
            break
    B.click_text(c, STYLE_LABEL[style])
    sleep(0.8)
    close_menus(c)
    sleep(0.6)
    if page_style(c, surface) != style:
        raise RuntimeError(f"could not switch {surface} style to {style}")


def scroll_db_into_view(c):
    js = SCROLL_JS % VISIBLE_FRAME
    reveal = "(() => { const f = %s; const b = f && f.querySelector('.notion-collection_view-block'); if (!b) return false; b.scrollIntoView({block: 'center'}); return true; })()" % VISIBLE_FRAME
    y = 0
    while not c.eval(reveal):
        c.eval(js + f"(0, {y})")
        sleep(0.5)
        info = c.eval(js + "(0, null)")
        if not info or y > info[1]:
            raise RuntimeError("database block not found while scrolling the page")
        y += max(int(info[2] * 0.6), 100)
    sleep(1.0)


def switch_view(c, name):
    scroll_db_into_view(c)
    if c.eval("[...document.querySelectorAll('.notion-collection_view-block [role=tab]')].some(t => t.textContent.trim() === %s && t.getAttribute('aria-selected') === 'true')" % json.dumps(name)):
        return
    B.click_text(c, name, scope=".notion-collection_view-block")
    sleep(1.2)


def open_peek(c):
    switch_view(c, "表格")
    find = ("(() => { const f = %s; const e = [...f.querySelectorAll('.notion-collection_view-block *')].find(e => e.children.length === 0 && e.textContent.trim().startsWith('条目一'));"
            " const r = e.getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2]; })()" % VISIBLE_FRAME)
    for dx in (0, 6, 12, 18, 24, 30):
        if dx:
            c.key("Escape", "Escape", 27)
            sleep(0.3)
        pt = c.eval(find)
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=pt[0] + dx, y=pt[1])
        sleep(0.7)
        if B._find_text(c, "打开", "body", True):
            break
    B.click_text(c, "打开")
    sleep(2)
    if not c.eval("!!(%s)" % VISIBLE_PEEK):
        raise RuntimeError("peek did not open")


def close_peek(c):
    if c.eval("!!(%s)" % VISIBLE_PEEK):
        pt = c.eval("(() => { const p = %s; const r = p.getBoundingClientRect(); return [r.x + 22, r.y + 21]; })()" % VISIBLE_PEEK)
        c.mouse(*pt)
        sleep(1.2)


def slot_for(e, style, ref_by_key):
    """Slot the element must get under the oracle, or None."""
    if e["region"] not in PAGE_REGIONS:
        return None
    first = e["family"].split(",")[0]
    if CODE_SIG in first:
        return "code" if e.get("inContent", True) else None
    if style in PAGE_SIG:
        return style if PAGE_SIG[style] in first else None
    r = ref_by_key.get(e["key"])
    return style if r and PAGE_SIG["serif"] in r["family"].split(",")[0] else None


def compare(style, scenario, settings, base, after, ref):
    ref_by_key = {e["key"]: e for e in ref}
    a = {e["key"]: e for e in after}
    on = settings["enabled"]
    fails, changed_ok, same_ok, expect = [], 0, 0, 0
    for e in base:
        got = a.get(e["key"])
        if got is None:
            continue
        slot = slot_for(e, style, ref_by_key)
        want = slot if on and slot and settings["slots"][slot]["latin"] else None
        if want:
            expect += 1
            if got["family"].split(",")[0].strip() == f'"NFH {want} Latin"':
                changed_ok += 1
            else:
                fails.append({"kind": "not-applied", "slot": want, **_row(e, got)})
        elif got["family"] == e["family"]:
            same_ok += 1
        else:
            fails.append({"kind": "unexpected-change", **_row(e, got)})
    return {"style": style, "scenario": scenario, "elements": len(base), "expected_changed": expect, "ok_changed": changed_ok,
            "ok_unchanged": same_ok, "failures": fails}


def classify_sizes(bases):
    """key -> 'rel' | 'offset' (container +/- constant px, e.g. simple-table cells) | 'fixed' | 'ambiguous' from the default/serif/mono baselines (serif/default ~ 17/16, mono/default ~ 15/16)."""
    d, se, mo = ({e["key"]: e for e in bases[s]} for s in ("default", "serif", "mono"))
    out = {}
    for k, e in d.items():
        if k not in se or k not in mo:
            continue
        a, b, c3 = e["size"], se[k]["size"], mo[k]["size"]
        if abs(b / a - 17 / 16) <= 0.003 * 17 / 16 and abs(c3 / a - 15 / 16) <= 0.003 * 15 / 16:
            out[k] = "rel"
        elif abs((b - a) - 1) < 0.05 and abs((c3 - a) + 1) < 0.05:
            out[k] = "offset"
        elif a == b == c3:
            out[k] = "fixed"
        else:
            out[k] = "ambiguous"
    return out


def compare_size(style, label, base, after, classes, container_base, small=False):
    """Container-relative elements scale by target/container_base (code elements additionally by 100/85); everything else is unchanged.
    target = U, or round(U * 0.875) on small-text pages."""
    a = {e["key"]: e for e in after}
    u = SIZE_SCENARIO["slots"][style]["size"]
    target = round(u * 0.875) if small else u
    fails, ok, ambiguous = [], 0, []
    for e in base:
        got = a.get(e["key"])
        if got is None:
            continue
        cls = classes.get(e["key"]) if e["region"] in PAGE_REGIONS else "ui"
        if e["region"] in PAGE_REGIONS and CODE_SIG in e["family"].split(",")[0] and cls != "rel":
            if e.get("inContent", True) and got.get("psize"):
                want = got["psize"] * SIZE_SCENARIO["slots"]["code"]["size"] / 100
                cls = "code-relative"
            else:
                want = e["size"]
                cls = "outside-content"
            if abs(got["size"] - want) <= SIZE_TOL:
                ok += 1
            else:
                fails.append({"kind": "size", "class": cls, "region": e["region"], "key": e["key"], "text": e["text"], "before": e["size"], "want": round(want, 2), "after": got["size"]})
            continue
        if cls == "ambiguous" or (cls is None and e["region"] in PAGE_REGIONS):
            ambiguous.append({"key": e["key"], "region": e["region"], "text": e["text"], "before": e["size"], "after": got["size"]})
            continue
        want = e["size"]
        if cls == "rel":
            want = e["size"] * target / container_base
            if CODE_SIG in e["family"].split(",")[0]:
                want *= 100 / 85
        elif cls == "offset":
            want = e["size"] + target - container_base
        if abs(got["size"] - want) <= SIZE_TOL:
            ok += 1
        else:
            fails.append({"kind": "size", "class": cls, "region": e["region"], "key": e["key"], "text": e["text"], "before": e["size"], "want": round(want, 2), "after": got["size"]})
    return {"style": style, "scenario": label, "elements": len(base), "ok": ok, "ambiguous": ambiguous, "failures": fails}


def page_px(c):
    return c.eval("(() => { const f = %s; const p = f && f.querySelector('.notion-page-content'); return p ? parseFloat(p.style.fontSize) : null; })()" % VISIBLE_FRAME)


def set_small_text(c, on, title):
    """Toggle 小字号 in the page "…" menu (test page only)."""
    require_test_page(c, title)
    style = page_style(c)
    if (page_px(c) == NOTION_SMALL_PX[style]) == on:
        return
    close_menus(c)
    open_actions_menu(c, "frame")
    for _ in range(3):
        B.click_text(c, "外观和布局")
        sleep(1.2)
        if B._find_text(c, "小字号", "body", True):
            break
    B.click_text(c, "小字号")
    sleep(0.8)
    close_menus(c)
    sleep(0.6)
    if (page_px(c) == NOTION_SMALL_PX[style]) != on:
        raise RuntimeError("could not toggle 小字号")


def _row(b, a):
    return {"key": b["key"], "region": b["region"], "text": b["text"], "before": b["family"], "after": a["family"]}


def size_pass(c, order, title, out):
    """Size oracle: classify elements from the three no-settings baselines, then run the size scenario (normal and small text)."""
    results, dump = [], {}
    bases = {}
    for style in order:
        set_page_style(c, style, title=title)
        set_storage(c, None)
        bases[style] = census(c)
    classes = classify_sizes(bases)
    for small in (False, True):
        label = "size-small" if small else "size"
        set_small_text(c, small, title)
        for style in order:
            set_page_style(c, style, title=title)
            set_storage(c, None)
            base = census(c)
            container_base = page_px(c)
            set_storage(c, SIZE_SCENARIO)
            sleep(0.3)
            after = census(c)
            results.append(compare_size(style, label, base, after, classes, container_base, small))
            dump[f"{label}:{style}"] = {"base": base, "after": after}
        set_small_text(c, False, title)
    set_storage(c, None)
    (out / "census-size.json").write_text(json.dumps({"classes": classes, "census": dump}, ensure_ascii=False), encoding="utf-8")
    return results


def latency(c, title):
    require_test_page(c, title)
    probe = "document.querySelector('.notion-frame:not([aria-hidden=true] .notion-frame) .notion-page-block h1, .notion-page-block h1')"
    set_storage(c, None)
    out = []
    for i in range(3):
        c.eval("window.__nfh_t = null; (() => { const p = %s; const iv = setInterval(() => { if (getComputedStyle(p).fontFamily.includes('NFH')) { window.__nfh_t = performance.timeOrigin + performance.now(); clearInterval(iv); } }, 2); })()" % probe)
        t0 = c.eval_isolated("(async () => { const t = performance.timeOrigin + performance.now(); await chrome.storage.local.set({settings: %s}); return t; })()" % json.dumps(settings_with(default=1, serif=1, mono=1)))
        sleep(0.6)
        t1 = c.eval("window.__nfh_t")
        out.append(None if t1 is None else round(t1 - t0, 1))
        set_storage(c, None)
    return out


# ---- typography probe (CSS.getPlatformFontsForNode) ----
PUNCT_CHARS = "\u201c\u201d\u2018\u2019\u2014\u2026\u00b7"
WEIGHT_WORDS = [("extralight", 200), ("ultralight", 200), ("extrabold", 800), ("ultrabold", 800), ("semibold", 600), ("demibold", 600),
                ("thin", 100), ("hairline", 100), ("light", 300), ("medium", 500), ("bold", 700), ("black", 900), ("heavy", 900)]
PROBE_VARIANTS = {  # slot -> (container inline style, extra classes)
    "default": "font-size:16px;line-height:1.5",
    "serif": "font-size:17px;line-height:1.6;font-family:Lyon-Text, Georgia, serif",
    "mono": "font-size:15px;line-height:1.6;font-family:iawriter-mono, Nitti, monospace",
}


def parse_style(style):
    t = "".join(ch for ch in (style or "").lower() if ch.isalnum())
    weight = next((w for word, w in WEIGHT_WORDS if word in t), 400)
    normal = not any(x in t for x in ("condensed", "narrow", "compressed", "expanded", "extended", "wide"))
    return weight, ("italic" in t or "oblique" in t), normal


def face_groups(rows):
    """{italic: {weight: [fullName, postscript]}} over normal-width faces, first per weight."""
    groups = {False: {}, True: {}}
    for full, ps, style in rows:
        w, it, normal = parse_style(style)
        if normal:
            groups[it].setdefault(w, (full, ps))
    return groups


def expected_cjk_face(rows, weight, lighter):
    """Postscript name the browser should pick for a non-italic request, or None when it falls back to synthetic bold."""
    g = face_groups(rows)[False]
    ws = sorted(g)
    if not ws:
        return None
    if lighter:
        for i, w in enumerate(ws):
            lo = 1 if i == 0 else w
            hi = 1000 if i == len(ws) - 1 else ws[i + 1] - 1
            if w < 500 and hi >= 600:
                hi = 599
            if lo <= weight <= hi:
                return g[w][1]
    cands = ws
    if weight in g:
        return g[weight][1]
    if weight < 400:
        order = [w for w in reversed(cands) if w < weight] + [w for w in cands if w > weight]
    elif weight > 500:
        order = [w for w in cands if w > weight] + [w for w in reversed(cands) if w < weight]
    else:
        order = [w for w in cands if weight < w <= 500] + [w for w in reversed(cands) if w < weight] + [w for w in cands if w > 500]
    return g[order[0]][1] if order else None


def probe_settings(user, punct, lighter):
    s = json.loads(json.dumps(user))
    s["typography"] = {"cjkPunctuation": punct, "cjkLighterWeights": lighter}
    s["schemaVersion"] = 3
    s["enabled"] = True
    return s


PROBE_JS = """(variants => { document.getElementById('nfh-probe')?.remove(); const root = document.createElement('div'); root.id = 'nfh-probe';
  root.style.cssText = 'position:fixed;left:0;top:0;opacity:0;pointer-events:none;z-index:-1';
  for (const [slot, style] of Object.entries(variants)) { const d = document.createElement('div'); d.className = 'notion-page-content'; d.style.cssText = style; d.dataset.slot = slot;
    const spans = [['latin', 'Hello World', 400, false], ['punct', %s, 400, false], ['cjk400', '春水碧于天', 400, false], ['cjk500', '春水碧于天', 500, false], ['cjk600', '春水碧于天', 600, false],
                   ['cjk700', '春水碧于天', 700, false], ['cjk900', '春水碧于天', 900, false], ['cjkitalic', '春水碧于天', 400, true]];
    for (const [k, t, w, it] of spans) { const sp = document.createElement('span'); sp.dataset.k = k; sp.textContent = t; sp.style.fontWeight = w; if (it) sp.style.fontStyle = 'italic'; d.append(sp, document.createElement('br')); }
    root.append(d); }
  document.body.append(root); })(%s)"""


def font_probe(c, user, faces):
    """Probe containers live OUTSIDE Notion's React tree; returns a list of {check, ok, detail}."""
    out = []
    c.call("DOM.enable")
    c.call("CSS.enable")
    c.eval(PROBE_JS % (json.dumps(PUNCT_CHARS), json.dumps(PROBE_VARIANTS)))
    try:
        for punct in (True, False):
            for lighter in (True, False):
                set_storage(c, probe_settings(user, punct, lighter))
                sleep(1.0)
                root = c.call("DOM.getDocument", depth=0)["root"]["nodeId"]

                def fonts(slot, k):
                    nid = c.call("DOM.querySelector", nodeId=root, selector=f'#nfh-probe [data-slot="{slot}"] [data-k="{k}"]')["nodeId"]
                    return c.call("CSS.getPlatformFontsForNode", nodeId=nid)["fonts"]

                for slot in PROBE_VARIANTS:
                    cfg = user["slots"][slot]
                    cjk_rows = next((r for f, r in faces.items() if f.lower() == cfg["cjk"].lower()), None)
                    lat_rows = next((r for f, r in faces.items() if f.lower() == cfg["latin"].lower()), None) if cfg["latin"] else None
                    if not cjk_rows:
                        continue
                    cjk_ps = {r[1] for r in cjk_rows}
                    lat_ps = {r[1] for r in lat_rows} if lat_rows else set()
                    tag = f"[{slot} punct={'on' if punct else 'off'} lighter={'on' if lighter else 'off'}]"

                    def add(name, ok, detail):
                        out.append({"check": f"{tag} {name}", "ok": bool(ok), "detail": detail})

                    if lat_rows:
                        f = fonts(slot, "latin")
                        add("Latin letters -> latin font", f and all(x["postScriptName"] in lat_ps for x in f), [x["postScriptName"] for x in f])
                        f = fonts(slot, "punct")
                        got = {x["postScriptName"] for x in f}
                        if punct:
                            add("ambiguous punctuation -> CJK font", f and got <= cjk_ps, sorted(got))
                        else:
                            add("ambiguous punctuation -> latin font", f and got <= lat_ps, sorted(got))
                    for w in (400, 500, 600, 700, 900):
                        f = fonts(slot, f"cjk{w}")
                        want = expected_cjk_face(cjk_rows, w, lighter)
                        got = [x["postScriptName"] for x in f]
                        if want:
                            add(f"Chinese {w} -> {want}", got == [want], got)
                        else:
                            add(f"Chinese {w} -> browser fallback (synthetic bold)", f and all(g in cjk_ps for g in got), got)
                    f = fonts(slot, "cjkitalic")
                    add("italic Chinese still in the CJK font", f and all(x["postScriptName"] in cjk_ps for x in f), [x["postScriptName"] for x in f])
    finally:
        c.eval("document.getElementById('nfh-probe')?.remove()")
    return out


IC_PROBE = """((vars) => { const host = document.querySelector('.notion-app-inner') || document.body;
  const out = {}; for (const [k, prop, v] of vars) { const d = document.createElement('div'); d.style.cssText = 'display:none;' + prop + ':var(' + v + ')';
  host.appendChild(d); out[k] = getComputedStyle(d)[prop === 'color' ? 'color' : 'backgroundColor']; d.remove(); } return out; })(%s)"""

IC_CENSUS = """(() => { const f = %s; if (!f) return null; const out = {inline: [], code: [], ui: []};
  const cs = (e) => { const s = getComputedStyle(e); return [s.color, s.backgroundColor, s.paddingLeft, s.paddingRight, s.fontSize, s.fontFamily]; };
  for (const e of f.querySelectorAll('.notion-page-content span[style*="SFMono-Regular"][style*="border-radius"]')) {
    const b = e.closest('[data-block-id]'); const st = e.getAttribute('style');
    out.inline.push({key: ((b && b.className.match(/notion-[a-z_0-9]+-block/)) || ['?'])[0] + '|' + e.textContent.trim(), style: st,
      cs: cs(e), parent: getComputedStyle(e.parentElement).color, colorVar: (st.match(/(?:^|;)\\s*color:\\s*var\\((--[a-zA-Z-]+)/) || [])[1] || null,
      bgVar: (st.match(/background:\\s*var\\((--[a-zA-Z-]+)/) || [])[1] || null, hasFill: /(?:^|;)\\s*fill:/.test(st)}); }
  let i = 0; for (const blk of f.querySelectorAll('.notion-code-block')) for (const e of [blk, ...blk.querySelectorAll('*')]) { if (i++ > 80) break; out.code.push({key: 'code' + i, cs: cs(e)}); }
  i = 0; for (const root of [document.querySelector('.notion-sidebar'), document.querySelector('.notion-topbar')]) if (root) for (const e of root.querySelectorAll('*')) { if (i++ > 160) break; out.ui.push({key: 'ui' + i, cs: cs(e)}); }
  return out; })()"""

IC_SCENARIOS = {
    "S0_defaults": {"inlineCode": {"color": "default", "background": "default"}},
    "S1_inherit_none": {"inlineCode": {"color": "inherit", "background": "none"}},
    "S2_blue_gray": {"inlineCode": {"color": "blue", "background": "gray"}},
    "S3_off_blue_gray": {"enabled": False, "inlineCode": {"color": "blue", "background": "gray"}},
}


def ic_census(c):
    seen = {"inline": {}, "code": {}, "ui": {}}
    js = SCROLL_JS % VISIBLE_FRAME
    info = c.eval(js + "(0, null)")
    positions = [0]
    if info:
        top, height, view = info
        positions = list(range(0, max(int(height - view), 0) + 1, max(int(view * 0.6), 100)))
        if positions[-1] < height - view:
            positions.append(int(height - view))
    for y in positions:
        if info:
            c.eval(js + f"(0, {y})")
            sleep(0.3)
        got = c.eval(IC_CENSUS % VISIBLE_FRAME)
        for k in seen:
            for e in got[k]:
                seen[k].setdefault(e["key"], e)
    if info:
        c.eval(js + "(0, 0)")
    return seen


def ic_resolved(c):
    vars_ = [["red", "color", "--c-redTexSec"], ["blue", "color", "--c-bluTexSec"], ["gray_bg", "background-color", "--ca-graBacSecTra"],
             ["yellow_bg", "background-color", "--ca-yelBacSecTra"], ["default_bg", "background-color", "--ca-bacIntTra"]]
    return c.eval(IC_PROBE % json.dumps(vars_))


def ic_px(v):
    return float(v[:-2])


def ic_check(scenario, base, after, res, ignore_font=False):
    """Compare one scenario against the master-off baseline; returns a list of (key, detail) failures."""
    fails = []
    inline_s = scenario.get("inlineCode", {})
    on = scenario.get("enabled", True)
    color, bg = inline_s.get("color", "default"), inline_s.get("background", "default")
    for key, b in base["inline"].items():
        a = after["inline"].get(key)
        if a is None:
            fails.append((key, "missing in scenario"))
            continue
        want = list(b["cs"])
        recolor = on and b["colorVar"] == "--c-redTexSec" and not b["hasFill"] and color != "default"
        rebg = on and b["bgVar"] == "--ca-bacIntTra" and bg != "default"
        if recolor:
            want[0] = a["parent"] if color == "inherit" else res[color]
        if rebg and bg == "none":
            want[1] = "rgba(0, 0, 0, 0)"
            want[2] = want[3] = "%gpx" % (0.25 * ic_px(a["cs"][4]))
        elif rebg:
            want[1] = res[bg + "_bg"]
        got = a["cs"]
        ok = got[0] == want[0] and got[1] == want[1] and got[4] == want[4]
        ok = ok and abs(ic_px(got[2]) - ic_px(want[2])) <= 0.1 and abs(ic_px(got[3]) - ic_px(want[3])) <= 0.1
        if not ok:
            fails.append((key, f"want {want} got {got}"))
    for group in ("code", "ui"):
        for key, b in base[group].items():
            a = after[group].get(key)
            if a is not None and (a["cs"][:5] if ignore_font or group == "code" else a["cs"]) != (b["cs"][:5] if ignore_font or group == "code" else b["cs"]):
                fails.append((f"{group}:{key}", f"{b['cs']} -> {a['cs']}"))
    return fails


def ic_expected_css(settings, faces):
    import subprocess
    import tempfile
    node = ROOT / ".tools" / "node" / "node.exe"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"settings": settings, "faces": faces}, f)
    src = "const F=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));process.stdout.write(F.buildCss(d.settings,d.faces));"
    r = subprocess.run([str(node), "-e", src, str(ROOT / "test-artifacts" / "fonts-v070.js"), f.name], capture_output=True, text=True, encoding="utf-8", check=True)
    return r.stdout


def inline_code_pass(c, original, faces, out):
    """Inline-code oracle: baseline with the master switch off, then S0..S3 (+ dark) computed-style checks."""
    base_settings = json.loads(json.dumps(original)) if original else {"schemaVersion": 4, "enabled": True, "slots": {}}
    for slot in base_settings.get("slots", {}).values():
        if isinstance(slot, dict):
            slot["size"] = None
    base_settings["typography"] = {**base_settings.get("typography", {}), "inlineCodeMono": False}
    results = []

    def apply(extra):
        s = json.loads(json.dumps(base_settings))
        s.update(extra)
        s["enabled"] = extra.get("enabled", True)
        set_storage(c, s)
        sleep(0.6)
        return s

    apply({"enabled": False})
    base = ic_census(c)
    res = ic_resolved(c)
    plain = [b for b in base["inline"].values() if b["colorVar"] == "--c-redTexSec" and not b["hasFill"] and b["bgVar"] == "--ca-bacIntTra"]
    user_red = [b for b in base["inline"].values() if b["colorVar"] == "--c-redTexSec" and b["hasFill"]]
    probe_ok = bool(plain) and bool(user_red) and all(b["cs"][0] == res["red"] and b["cs"][1] == res["default_bg"] for b in plain)
    results.append({"scenario": "baseline", "fails": [] if probe_ok else [("probe", f"resolved vars {res} do not equal plain samples (plain={len(plain)}, user_red={len(user_red)})")],
                    "samples": len(base["inline"]), "info": res})
    for name, extra in IC_SCENARIOS.items():
        s = apply(extra)
        after = ic_census(c)
        fails = ic_check(s, base, after, res)
        if name == "S0_defaults":
            live = c.eval("(document.getElementById('notion-font-helper') || {}).textContent || ''")
            want = ic_expected_css(s, faces)
            if live != want:
                i = next((k for k in range(min(len(live), len(want))) if live[k] != want[k]), min(len(live), len(want)))
                fails.append(("css-vs-v0.7.0", f"first differing offset {i}, live {len(live)} chars, v0.7.0 {len(want)} chars"))
        results.append({"scenario": name, "fails": fails, "samples": len(after["inline"]), "details": {k: v["cs"] for k, v in after["inline"].items()}})
    if c.eval("!!document.querySelector('.notion-light-theme')"):
        c.eval("document.querySelectorAll('.notion-light-theme').forEach((h) => h.classList.replace('notion-light-theme', 'notion-dark-theme'))")
        sleep(0.8)
        try:
            dres = ic_resolved(c)
            apply({"enabled": False})
            dbase = ic_census(c)
            for name in ("S1_inherit_none", "S2_blue_gray"):
                s = apply(IC_SCENARIOS[name])
                after = ic_census(c)
                fails = ic_check(s, dbase, after, dres)
                if name == "S2_blue_gray" and dres["gray_bg"] != "rgba(255, 255, 235, 0.1)":
                    fails.append(("dark gray bg", dres["gray_bg"]))
                results.append({"scenario": "dark-" + name, "fails": fails, "samples": len(after["inline"]), "info": dres})
        finally:
            c.eval("document.querySelectorAll('.notion-dark-theme').forEach((h) => h.classList.replace('notion-dark-theme', 'notion-light-theme'))")
            sleep(0.5)
    else:
        results.append({"scenario": "dark", "fails": [], "samples": 0, "info": "skipped: no .notion-light-theme element to toggle"})
    (out / "inline-code.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return results


MONO_SAMPLE_JS = """(() => { const f = %s; return [...f.querySelectorAll('.notion-page-content span[style*="SFMono-Regular"][style*="border-radius"]')]; })()"""
CODE_BLOCK_JS = """(() => { const f = %s; const out = []; for (const b of f.querySelectorAll('.notion-code-block')) for (const e of b.querySelectorAll('*')) { if (/SFMono-Regular/.test(getComputedStyle(e).fontFamily) && [...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim())) out.push(e); } return out; })()"""
MONO_CANDIDATES = ["Consolas", "Courier New", "Lucida Console", "Cascadia Mono", "Cascadia Code"]


def platform_families(c, expr):
    """Platform font family names used for each element returned by expr (an array expression)."""
    c.call("DOM.enable")
    c.call("CSS.enable")
    c.call("DOM.getDocument", depth=0)
    arr = c.call("Runtime.evaluate", expression=expr, returnByValue=False)["result"]
    props = c.call("Runtime.getProperties", objectId=arr["objectId"], ownProperties=True)["result"]
    out = []
    for p in props:
        if not p["name"].isdigit():
            continue
        nid = c.call("DOM.requestNode", objectId=p["value"]["objectId"])["nodeId"]
        out.append({x["familyName"] for x in c.call("CSS.getPlatformFontsForNode", nodeId=nid)["fonts"]})
    return out


def inline_mono_pass(c, original, faces, out):
    """Inline-code-mono oracle: code slot font X, mono slot font Y, typography.inlineCodeMono on/off, checked with the platform fonts."""
    have = [f for f in MONO_CANDIDATES if f in faces]
    if len(have) < 2:
        return [{"scenario": "mono-fonts", "fails": [("fonts", f"need two installed fonts from {MONO_CANDIDATES}, have {have}")], "samples": 0}]
    X, Y = have[0], have[1]
    base_settings = json.loads(json.dumps(original)) if original else {"schemaVersion": 4, "enabled": True, "slots": {}}
    results = []

    def apply(mono_slot, toggle, enabled=True, inline=None):
        s = json.loads(json.dumps(base_settings))
        s["enabled"] = enabled
        s.setdefault("slots", {})
        for k in ("default", "serif", "mono", "code"):
            s["slots"][k] = {"latin": "", "cjk": "", "size": None}
        s["slots"]["code"] = {"latin": X, "cjk": "", "size": None}
        s["slots"]["mono"] = {"latin": mono_slot, "cjk": "", "size": None}
        s["typography"] = {**s.get("typography", {}), "inlineCodeMono": toggle}
        s["inlineCode"] = inline or {"color": "default", "background": "default"}
        set_storage(c, s)
        sleep(0.8)
        return s

    def sweep(fn):
        js = SCROLL_JS % VISIBLE_FRAME
        info = c.eval(js + "(0, null)")
        got = {}
        for y in range(0, max(int(info[1] - info[2]), 0) + 1, max(int(info[2] * 0.6), 100)):
            c.eval(js + f"(0, {y})")
            sleep(0.3)
            got.update(fn())
        c.eval(js + "(0, 0)")
        return got

    def fonts_now():
        keys = c.eval("[...%s.querySelectorAll('.notion-page-content span[style*=\"SFMono-Regular\"][style*=\"border-radius\"]')].map(e => e.closest('[data-block-id]').className.match(/notion-[a-z_0-9]+-block/)[0] + '|' + e.textContent.trim())" % VISIBLE_FRAME)
        fams = platform_families(c, MONO_SAMPLE_JS % VISIBLE_FRAME)
        inline = {k: f for k, f in zip(keys, fams)}
        ckeys = c.eval("[...%s.querySelectorAll('.notion-code-block *')].filter(e => /SFMono-Regular/.test(getComputedStyle(e).fontFamily) && [...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim())).map((e, i) => 'code' + i)" % VISIBLE_FRAME)
        cf = platform_families(c, CODE_BLOCK_JS % VISIBLE_FRAME)
        return {**{"i:" + k: v for k, v in inline.items()}, **{"c:" + k: v for k, v in zip(ckeys, cf)}}

    apply("", False, enabled=False)
    ui_base = ic_census(c)["ui"]
    mono_probe = c.eval("""(() => { const d = document.createElement('div'); d.textContent = 'inline_mono abc'; d.style.cssText = 'position:fixed;left:0;top:0;font-family:iawriter-mono, Nitti, Menlo, Courier, monospace'; document.body.appendChild(d); window.__nfhProbe = d; return true; })()""")
    notion_mono = platform_families(c, "[window.__nfhProbe]")[0]
    c.eval("window.__nfhProbe.remove()")

    def check(name, want_inline, want_code, settings_fn, ui=True):
        s = settings_fn()
        got = sweep(fonts_now)
        fails = []
        inl = {k: v for k, v in got.items() if k.startswith("i:")}
        cod = {k: v for k, v in got.items() if k.startswith("c:")}
        for k, v in inl.items():
            if not want_inline(v):
                fails.append((k, f"platform fonts {sorted(v)}"))
        for k, v in cod.items():
            if not want_code(v):
                fails.append((k, f"platform fonts {sorted(v)}"))
        if len(inl) < 17 or not cod:
            fails.append(("coverage", f"inline samples {len(inl)}, code-block elements {len(cod)}"))
        if ui:
            now = ic_census(c)["ui"]
            diff = [k for k, b in ui_base.items() if now.get(k) and now[k]["cs"] != b["cs"]]
            if diff:
                fails.append(("ui", f"{len(diff)} sidebar/topbar elements changed, e.g. {diff[:3]}"))
        results.append({"scenario": name, "fails": fails, "samples": len(inl), "info": {"code": X, "mono": Y, "notion_mono": sorted(notion_mono), "inline_fonts": sorted({f for v in inl.values() for f in v}), "code_fonts": sorted({f for v in cod.values() for f in v})}})
        return s

    check("M1 ON: inline=mono slot (%s), code block=code slot (%s)" % (Y, X), lambda v: Y in v and X not in v, lambda v: X in v and Y not in v, lambda: apply(Y, True))
    check("M2 OFF: inline=code slot (%s)" % X, lambda v: X in v and Y not in v, lambda v: X in v and Y not in v, lambda: apply(Y, False))
    check("M3 ON, mono empty: inline=Notion's mono stack %s" % sorted(notion_mono), lambda v: notion_mono <= v and X not in v, lambda v: X in v, lambda: apply("", True))
    css_on = c.eval("(document.getElementById('notion-font-helper') || {}).textContent || ''")
    if 'span[style*="SFMono-Regular"]:not(.notion-code-block *)' not in css_on:
        results.append({"scenario": "M3 css", "fails": [("css", "inline code font rule missing from the live style")], "samples": 0})
    base = None
    apply("", False, enabled=False)
    base = ic_census(c)
    res = ic_resolved(c)
    for name in ("S1_inherit_none", "S2_blue_gray"):
        s = apply(Y, True, inline=IC_SCENARIOS[name]["inlineCode"])
        after = ic_census(c)
        results.append({"scenario": f"M4 ON + {name}", "fails": ic_check({"enabled": True, **IC_SCENARIOS[name]}, base, after, res, ignore_font=True), "samples": len(after["inline"])})
    s = apply(Y, True, enabled=False)
    after = ic_census(c)
    results.append({"scenario": "M5 master OFF with toggle ON", "fails": ic_check({"enabled": False}, base, after, res), "samples": len(after["inline"])})
    (out / "inline-mono.json").write_text(json.dumps(results, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=cdp.PORT)
    p.add_argument("--page-title", default="Notion Font Helper 测试页")
    p.add_argument("--quick", action="store_true", help="page surface only: skip views, peek and menu states")
    p.add_argument("--inline-code", action="store_true", help="only run the inline-code color/background oracle (S0..S3 and dark) on the visible test page")
    p.add_argument("--inline-mono", action="store_true", help="only run the inline-code-mono platform-font oracle on the visible test page")
    p.add_argument("--probe", action="store_true", help="only run the typography font probe (CSS.getPlatformFontsForNode) with the user's current settings")
    a = p.parse_args()
    title = a.page_title

    out = ROOT / "test-artifacts" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    c, target = cdp.active_page(a.port)
    if not a.probe:
        require_test_page(c, title)
    original = c.eval_isolated("chrome.storage.local.get('settings').then(r => r.settings || null)")
    if a.probe:
        faces = c.eval_isolated("chrome.storage.local.get('fontCatalog').then(r => (r.fontCatalog && r.fontCatalog.faces) || {})")
        try:
            res = font_probe(c, original, faces)
        finally:
            set_storage(c, original)
        for r in res:
            print(("PASS " if r["ok"] else "FAIL ") + r["check"] + ("" if r["ok"] else f"  {r['detail']}"))
        (out / "probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("probe:", out)
        return 0 if res and all(r["ok"] for r in res) else 1
    if a.inline_mono:
        faces = c.eval_isolated("chrome.storage.local.get('fontCatalog').then(r => (r.fontCatalog && r.fontCatalog.faces) || {})")
        try:
            res = inline_mono_pass(c, original, faces, out)
        finally:
            set_storage(c, original)
        bad = 0
        for r in res:
            bad += bool(r["fails"])
            print(f"{'PASS' if not r['fails'] else 'FAIL'} inline-mono {r['scenario']}: samples={r['samples']} failures={len(r['fails'])}" + (f" fonts={r['info']}" if r.get("info") else ""))
            for k, d in r["fails"][:12]:
                print(f"    {k}: {d}")
        print("artifacts:", out)
        return 1 if bad else 0
    if a.inline_code:
        faces = c.eval_isolated("chrome.storage.local.get('fontCatalog').then(r => (r.fontCatalog && r.fontCatalog.faces) || {})")
        try:
            res = inline_code_pass(c, original, faces, out)
        finally:
            set_storage(c, original)
        bad = 0
        for r in res:
            bad += bool(r["fails"])
            print(f"{'PASS' if not r['fails'] else 'FAIL'} inline-code {r['scenario']}: samples={r['samples']} failures={len(r['fails'])}")
            for k, d in r["fails"][:12]:
                print(f"    {k}: {d}")
        print("artifacts:", out)
        return 1 if bad else 0
    start_style = page_style(c)
    ic_results = []
    results, size_results, lat, meta = [], [], None, {"target": target["url"], "start_style": start_style}

    def run_state(style, state, scenarios, only=None, surface_style=None):
        set_storage(c, None)
        base = census(c, only)
        ref = REF.get(state, base)
        if style == "serif":
            REF[state] = base
        for name in scenarios:
            set_storage(c, SCENARIOS[name])
            sleep(0.3)
            after = census(c, only)
            r = compare(surface_style or style, f"{state}:{name}", SCENARIOS[name], base, after, ref)
            results.append(r)

    REF = {}
    try:
        order = ["serif", "default", "mono"]
        for style in order:
            set_page_style(c, style, title=title)
            run_state(style, "page", list(SCENARIOS), only=list(PAGE_REGIONS) + ["sidebar", "topbar", "tabbar", "overlay", "other"])
            if not a.quick:
                for v in VIEWS[1:]:
                    switch_view(c, v)
                    run_state(style, f"view-{v}", ["a_all"])
                switch_view(c, "表格")
                open_actions_menu(c, "frame")
                run_state(style, "menu", ["a_all"])
                close_menus(c)
        if not a.quick:
            open_peek(c)
            for style in order:
                set_page_style(c, style, surface="peek")
                run_state(style, "peek", ["a_all"], only=["peek", "overlay"])
            close_peek(c)
        size_results = size_pass(c, order, title, out)
        lat = latency(c, title)
        ic_faces = c.eval_isolated("chrome.storage.local.get('fontCatalog').then(r => (r.fontCatalog && r.fontCatalog.faces) || {})")
        set_page_style(c, "default", title=title)
        ic_results = inline_code_pass(c, original, ic_faces, out) + inline_mono_pass(c, original, ic_faces, out)
    finally:
        try:
            close_menus(c)
            close_peek(c)
            set_storage(c, original)
            set_small_text(c, False, title)
            if start_style:
                set_page_style(c, start_style, title=title)
            switch_view(c, "表格")
        except Exception as e:  # noqa: BLE001
            print("restore warning:", e)
        if original is None:
            set_storage(c, None)

    meta["latency_ms"] = lat
    report = {**meta, "results": results, "size_results": size_results}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"target: {target['url']}", f"live-update latency (ms, 3 runs): {lat}"]
    bad = 0
    for r in results:
        bad += bool(r["failures"])
        lines.append(f"{'PASS' if not r['failures'] else 'FAIL'} [{r['style']}] {r['scenario']}: elements={r['elements']} "
                     f"changed={r['ok_changed']}/{r['expected_changed']} unchanged={r['ok_unchanged']} failures={len(r['failures'])}")
        for f in r["failures"][:12]:
            lines.append(f"    {f['kind']} {f['region']} {f['key'][:90]} {f['text']!r}\n      {f['before'][:50]} -> {f['after'][:50]}")
    for r in size_results:
        bad += bool(r["failures"])
        lines.append(f"{'PASS' if not r['failures'] else 'FAIL'} [{r['style']}] {r['scenario']}: elements={r['elements']} ok={r['ok']} "
                     f"ambiguous={len(r['ambiguous'])} failures={len(r['failures'])}")
        for f in r["failures"][:12]:
            lines.append(f"    {f['kind']} {f['class']} {f['region']} {f['key'][:90]} {f['text']!r}: {f['before']} -> {f['after']} (want {f['want']})")
        for f in r["ambiguous"][:5]:
            lines.append(f"    ambiguous {f['region']} {f['key'][:80]} {f['text']!r}: {f['before']} -> {f['after']}")
    for r in ic_results:
        bad += bool(r["fails"])
        lines.append(f"{'PASS' if not r['fails'] else 'FAIL'} [inline-code] {r['scenario']}: samples={r['samples']} failures={len(r['fails'])}")
        for k, d in r["fails"][:12]:
            lines.append(f"    {k}: {d}")
    ok = not bad and lat and all(x is not None and x < 1000 for x in lat)
    lines.append("RESULT: " + ("PASS" if ok else "FAIL"))
    (out / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print("artifacts:", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
