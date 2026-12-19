r"""Live Notion verification for the double-click trailing-space trimmer.

  .venv\Scripts\python.exe tools\dev\verify_selection.py [--port 9333]

Runs real CDP mouse gestures (double-click, double-click-drag forward & backward,
single-click-drag, triple-click, Shift+double-click, Ctrl+B bold + Ctrl+E inline code +
Ctrl+Z undo, Quick Find <input>) on the test page "Notion Font Helper 测试页",
comparing trimDoubleClickSpace OFF vs ON vs master switch OFF. Restores settings.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


def set_settings(c, st):
    c.eval_isolated(f"chrome.storage.local.set({{settings: {json.dumps(st)}}})")
    time.sleep(0.4)


def get_settings(c):
    return c.eval_isolated("chrome.storage.local.get('settings').then(r => r.settings)")


def clear_sel(c):
    c.eval("document.activeElement && document.activeElement.blur(); window.getSelection().removeAllRanges()")


def get_sel(c):
    return c.eval("""(() => {
      const s = window.getSelection();
      if (!s || s.rangeCount === 0) return {text: '', collapsed: true};
      const r = s.getRangeAt(0);
      const inCodeSpan = (n) => {
        const el = n && (n.nodeType === 1 ? n : n.parentElement);
        return !!(el && el.closest && el.closest('span[style*="SFMono-Regular"]'));
      };
      return {
        text: s.toString(),
        rangeText: r.toString(),
        collapsed: s.isCollapsed,
        anchorOff: s.anchorOffset,
        focusOff: s.focusOffset,
        endInIC: inCodeSpan(r.endContainer),
        startInIC: inCodeSpan(r.startContainer),
        endData: r.endContainer.nodeType === 3 ? r.endContainer.data : null,
      };
    })()""")


def scroll_to_find(c, js_finder):
    for y in (0, 600, 1200, 1800, 2400, 3000):
        c.eval(f"""(() => {{
          const frame = [...document.querySelectorAll('.notion-frame')].find(f => !f.closest('[aria-hidden="true"]')) || document;
          const sc = frame.querySelector('.notion-scroller');
          if (sc) sc.scrollTop = {y};
        }})()""")
        time.sleep(0.35)
        hit = c.eval(js_finder)
        if hit:
            time.sleep(0.25)
            return c.eval(js_finder)
    return None


def word_rect(c, block_needle, word, selector=".notion-page-content [contenteditable='true']"):
    js = """(([needle, word, sel]) => {
      const frame = [...document.querySelectorAll('.notion-frame')].find(f => !f.closest('[aria-hidden="true"]')) || document;
      const el = [...frame.querySelectorAll(sel)].find(e => e.textContent && e.textContent.includes(needle));
      if (!el) return null;
      el.scrollIntoView({block: 'center'});
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let node;
      while ((node = walker.nextNode())) {
        const idx = node.data.indexOf(word);
        if (idx >= 0) {
          const r = document.createRange();
          r.setStart(node, idx);
          r.setEnd(node, idx + word.length);
          const b = r.getBoundingClientRect();
          const rAfter = document.createRange();
          rAfter.setStart(node, idx);
          rAfter.setEnd(node, Math.min(node.data.length, idx + word.length + 1));
          const bAfter = rAfter.getBoundingClientRect();
          return {
            x: b.left + b.width / 2,
            y: b.top + b.height / 2,
            left: b.left,
            right: b.right,
            rightPlusSpace: bAfter.right,
          };
        }
      }
      return null;
    })(%s)""" % json.dumps([block_needle, word, selector])
    hit = c.eval(js)
    if hit:
        time.sleep(0.2)
        return c.eval(js)
    return scroll_to_find(c, js)


def dblclick(c, x, y, modifiers=0, hold=0.0):
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, modifiers=modifiers)
    time.sleep(0.03)
    c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=1, modifiers=modifiers)
    c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=1, modifiers=modifiers)
    time.sleep(0.05)
    c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=2, modifiers=modifiers)
    if hold > 0:
        time.sleep(hold)
    c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=2, modifiers=modifiers)
    time.sleep(0.25)


def hold_dblclick(c, x, y, hold=0.10, jitter=(0, 0)):
    """Simulate a real human double-click holding the 2nd click down, returning (mid_sel, final_sel)."""
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    time.sleep(0.03)
    c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=1)
    c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=1)
    time.sleep(0.05)
    c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=2)
    time.sleep(hold / 2)
    if jitter != (0, 0):
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x + jitter[0], y=y + jitter[1], button="left", buttons=1)
    time.sleep(hold / 2)
    mid = get_sel(c)
    c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x + jitter[0], y=y + jitter[1], button="left", buttons=0, clickCount=2)
    time.sleep(0.2)
    return mid, get_sel(c)


def tripleclick(c, x, y, hold=0.04):
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
    for cnt in (1, 2, 3):
        c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=cnt)
        if hold > 0:
            time.sleep(hold)
        c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=cnt)
        time.sleep(0.05)
    time.sleep(0.25)


def drag(c, x1, y1, x2, y2, click_count=1, hold=0.0, x3=None, y3=None):
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x1, y=y1)
    time.sleep(0.03)
    if click_count == 2:
        c.call("Input.dispatchMouseEvent", type="mousePressed", x=x1, y=y1, button="left", buttons=1, clickCount=1)
        c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x1, y=y1, button="left", buttons=0, clickCount=1)
        time.sleep(0.05)
    c.call("Input.dispatchMouseEvent", type="mousePressed", x=x1, y=y1, button="left", buttons=1, clickCount=click_count)
    if hold > 0:
        time.sleep(hold)
    steps = 8
    for i in range(1, steps + 1):
        nx = x1 + (x2 - x1) * i / steps
        ny = y1 + (y2 - y1) * i / steps
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=nx, y=ny, button="left", buttons=1)
        time.sleep(0.02)
    mid = get_sel(c)["text"]
    fx, fy = x2, y2
    if x3 is not None:
        ty = y3 if y3 is not None else y2
        for i in range(1, steps + 1):
            nx = x2 + (x3 - x2) * i / steps
            ny = y2 + (ty - y2) * i / steps
            c.call("Input.dispatchMouseEvent", type="mouseMoved", x=nx, y=ny, button="left", buttons=1)
            time.sleep(0.02)
        fx, fy = x3, ty
    c.call("Input.dispatchMouseEvent", type="mouseReleased", x=fx, y=fy, button="left", buttons=0, clickCount=click_count)
    time.sleep(0.25)
    return mid


def run(port):
    c, _ = cdp.active_page(port)
    orig = get_settings(c)
    try:
        base_off = {**orig, "enabled": True, "editing": {"trimDoubleClickSpace": False}}
        base_on = {**orig, "enabled": True, "editing": {"trimDoubleClickSpace": True}}
        master_off = {**orig, "enabled": False, "editing": {"trimDoubleClickSpace": True}}

        # 1. Baseline: feature OFF -> Windows Chromium selects trailing space
        set_settings(c, base_off)
        r_quick = word_rect(c, "The quick brown fox", "quick")
        assert r_quick, "could not find 'quick' on test page"
        dblclick(c, r_quick["x"], r_quick["y"])
        s_off = get_sel(c)
        check("baseline (OFF): double-click 'quick' includes trailing space", s_off["text"] == "quick ", s_off)

        # 2. Feature ON: body English word — zero-flicker mid-hold + selectionchange + micro-jitter
        set_settings(c, base_on)
        clear_sel(c)
        r_quick = word_rect(c, "The quick brown fox", "quick")
        c.eval("window.__nfhSc = []; window.__nfhScFn = () => window.__nfhSc.push(window.getSelection().toString()); document.addEventListener('selectionchange', window.__nfhScFn, false);")
        s_mid, s_on = hold_dblclick(c, r_quick["x"], r_quick["y"], hold=0.10)
        sc_seen = c.eval("document.removeEventListener('selectionchange', window.__nfhScFn, false); window.__nfhSc")
        check("ON body (English): mid-hold BEFORE mouseup already excludes trailing space (zero-flicker)", s_mid["text"] == "quick", s_mid)
        check("ON body (English): double-click 'quick' excludes trailing space", s_on["text"] == "quick", s_on)
        check("ON body (English): selectionchange never emits 'quick '", "quick " not in sc_seen, sc_seen)

        clear_sel(c)
        s_jmid, s_jfin = hold_dblclick(c, r_quick["x"], r_quick["y"], hold=0.10, jitter=(-2, 1))
        check("ON body: 2px micro-jitter while holding button keeps 'quick' intact", s_jmid["text"] == "quick" and s_jfin["text"] == "quick", [s_jmid["text"], s_jfin["text"]])

        # 3. Body CJK word followed by space
        r_zh = word_rect(c, "混排段落：中文 English", "中文")
        dblclick(c, r_zh["x"], r_zh["y"])
        s_zh = get_sel(c)
        check("ON body (CJK): double-click '中文' excludes trailing space", s_zh["text"] == "中文", s_zh)

        # 4. Heading word
        r_h1 = word_rect(c, "标题一 Heading 1 测试", "Heading")
        dblclick(c, r_h1["x"], r_h1["y"])
        s_h1 = get_sel(c)
        check("ON heading (H2): double-click 'Heading' excludes trailing space", s_h1["text"] == "Heading", s_h1)

        # 5. Page title H1
        r_title = word_rect(c, "Notion Font Helper 测试页", "Font", selector=".notion-page-block h1")
        if r_title:
            dblclick(c, r_title["x"], r_title["y"])
            s_t = get_sel(c)
            check("ON page title (H1): double-click 'Font' excludes trailing space", s_t["text"] == "Font", s_t)

        # 6. Inline code span boundary ("IC para p1 end" -> double-click "p1")
        r_ic = word_rect(c, "IC para p1 end", "p1")
        assert r_ic, "could not find inline code 'p1'"
        set_settings(c, base_off)
        dblclick(c, r_ic["x"], r_ic["y"])
        s_ic_off = get_sel(c)
        check("baseline (OFF) inline code: double-click 'p1' swallows trailing space outside span", s_ic_off["text"] == "p1 " and not s_ic_off["endInIC"], s_ic_off)
        set_settings(c, base_on)
        clear_sel(c)
        r_ic = word_rect(c, "IC para p1 end", "p1")
        s_ic_mid, s_ic_on = hold_dblclick(c, r_ic["x"], r_ic["y"], hold=0.10)
        check("ON inline code: mid-hold BEFORE mouseup already lands inside inline-code span", s_ic_mid["text"] == "p1" and s_ic_mid["endInIC"], s_ic_mid)
        check("ON inline code: double-click 'p1' trims space and lands inside inline-code span", s_ic_on["text"] == "p1" and s_ic_on["endInIC"], s_ic_on)

        # 7. Double-click + drag forward (hold 60ms so rAF trims first! mid-word target tests word granularity)
        clear_sel(c)
        r_quick = word_rect(c, "The quick brown fox", "quick")
        r_brown = word_rect(c, "The quick brown fox", "brown")
        r_fox = word_rect(c, "The quick brown fox", "fox")
        r_the = word_rect(c, "The quick brown fox", "The")
        drag(c, r_quick["x"], r_quick["y"], r_brown["left"] + 5, r_brown["y"], click_count=2, hold=0.06)
        s_df = get_sel(c)
        check("ON double-click-drag forward (hold 60ms -> mid-brown): snaps word-by-word to 'quick brown'", s_df["text"] == "quick brown", s_df)

        # 8. Double-click + drag backward (hold 60ms -> mid-quick) & reverse mid-drag (brown -> fox -> The)
        clear_sel(c)
        drag(c, r_fox["x"], r_fox["y"], r_quick["left"] + 5, r_quick["y"], click_count=2, hold=0.06)
        s_db = get_sel(c)
        check("ON double-click-drag backward (hold 60ms -> mid-quick): snaps to 'quick brown fox'", s_db["text"] == "quick brown fox", s_db)

        clear_sel(c)
        mid_rev = drag(c, r_brown["x"], r_brown["y"], r_fox["x"], r_fox["y"], click_count=2, hold=0.06, x3=r_the["x"], y3=r_the["y"])
        s_rev = get_sel(c)
        check("ON double-click-drag reverse (brown -> fox -> The): word-by-word both ways", mid_rev == "brown fox" and s_rev["text"] == "The quick brown", [mid_rev, s_rev["text"]])

        # 9. Single-click manual drag intentionally selecting trailing space -> untouched!
        clear_sel(c)
        r_quick = word_rect(c, "The quick brown fox", "quick")
        drag(c, r_quick["left"] + 1, r_quick["y"], r_quick["rightPlusSpace"] - 0.5, r_quick["y"], click_count=1)
        s_man = get_sel(c)
        check("ON single-click manual drag: keeps intentionally selected trailing space", s_man["text"] == "quick ", s_man)

        # 10. Triple-click selects whole block untouched
        clear_sel(c)
        r_b = word_rect(c, "无序列表一 Bullet one", "Bullet")
        tripleclick(c, r_b["x"], r_b["y"])
        s_tri = get_sel(c)
        check("ON triple-click: selects full block text", s_tri["text"] == "无序列表一 Bullet one", s_tri)

        # 10b. Shift+double-click while ON -> modifier respected, extends selection without trimming
        clear_sel(c)
        r_the = word_rect(c, "The quick brown fox", "The")
        r_quick = word_rect(c, "The quick brown fox", "quick")
        c.mouse(r_the["left"] + 1, r_the["y"])
        time.sleep(0.35)
        dblclick(c, r_quick["rightPlusSpace"] - 0.5, r_quick["y"], modifiers=8)  # Shift
        s_shift = get_sel(c)
        check("ON Shift+double-click: leaves extended trailing space untouched", s_shift["text"] == "The quick ", s_shift)

        # 11. Formatting: Ctrl+B (Bold) & Ctrl+E (Inline Code) affect ONLY the word, NOT trailing space!
        clear_sel(c)
        span_texts = lambda css: c.eval(f"""(() => {{
          const frame = [...document.querySelectorAll('.notion-frame')].find(f => !f.closest('[aria-hidden="true"]')) || document;
          const el = [...frame.querySelectorAll('.notion-page-content [contenteditable="true"]')].find(e => e.textContent.includes('The quick brown fox'));
          return el ? [...el.querySelectorAll({json.dumps(css)})].map(s => s.textContent) : null;
        }})()""")
        bold_before = span_texts('span[style*="font-weight:600"], span[style*="font-weight: 600"]')
        ic_before = span_texts('span[style*="SFMono-Regular"]')

        r_brown = word_rect(c, "The quick brown fox", "brown")
        dblclick(c, r_brown["x"], r_brown["y"])
        time.sleep(0.35)
        has_toolbar = c.eval("!!document.querySelector('.notion-overlay-container [aria-label*=\"粗体\"], .notion-overlay-container [aria-label*=\"Bold\"], .notion-text-action-menu')")
        check("ON floating toolbar appears after double-click", has_toolbar)
        c.key("b", "KeyB", 66, modifiers=2)  # Ctrl+B
        time.sleep(0.5)
        bold_after = span_texts('span[style*="font-weight:600"], span[style*="font-weight: 600"]')
        check("ON Ctrl+B bolds ONLY 'brown' (not 'brown ')", bold_after == ["brown"] + bold_before, [bold_before, bold_after])
        c.key("z", "KeyZ", 90, modifiers=2)
        time.sleep(0.5)
        check("Ctrl+Z restored bold cleanly", span_texts('span[style*="font-weight:600"], span[style*="font-weight: 600"]') == bold_before)

        r_quick = word_rect(c, "The quick brown fox", "quick")
        dblclick(c, r_quick["x"], r_quick["y"])
        time.sleep(0.3)
        c.key("e", "KeyE", 69, modifiers=2)  # Ctrl+E -> inline code
        time.sleep(0.5)
        ic_after = span_texts('span[style*="SFMono-Regular"]')
        check("ON Ctrl+E turns ONLY 'quick' into inline code (not 'quick ')", ic_after == ["quick"] + ic_before, [ic_before, ic_after])
        c.key("z", "KeyZ", 90, modifiers=2)
        time.sleep(0.5)
        check("Ctrl+Z restored inline code cleanly", span_texts('span[style*="SFMono-Regular"]') == ic_before)

        # 12. Simple table cell & code block
        clear_sel(c)
        r_tbl = word_rect(c, "说明 IC tcell end", "tcell", selector=".notion-table-block [contenteditable='true']")
        assert r_tbl, "could not find simple table cell"
        dblclick(c, r_tbl["x"], r_tbl["y"])
        s_tbl = get_sel(c)
        check("ON simple table cell: double-click 'tcell' excludes trailing space and stays in span", s_tbl["text"] == "tcell" and s_tbl["endInIC"], s_tbl)

        r_tbl2 = word_rect(c, "Cell 中文", "Cell", selector=".notion-table-block [contenteditable='true']")
        assert r_tbl2, "could not find plain table cell"
        dblclick(c, r_tbl2["x"], r_tbl2["y"])
        s_tbl2 = get_sel(c)
        check("ON plain simple table cell: double-click 'Cell' excludes trailing space", s_tbl2["text"] == "Cell", s_tbl2)

        r_code = word_rect(c, "function greet", "function", selector=".notion-code-block [contenteditable='true']")
        assert r_code, "could not find code block"
        dblclick(c, r_code["x"], r_code["y"])
        s_code = get_sel(c)
        check("ON code block: double-click 'function' excludes trailing space", s_code["text"] == "function", s_code)

        # 13. Quick Find <input> (ON mid-hold + drag, whitespace-only untouched, OFF)
        c.key("k", "KeyK", 75, modifiers=2)
        time.sleep(0.7)
        c.type_text("alpha   beta   gamma")
        time.sleep(0.3)
        inp_info = c.eval("""(() => {
          const el = document.activeElement;
          if (!el || el.tagName !== 'INPUT') return null;
          const r = el.getBoundingClientRect();
          const st = getComputedStyle(el);
          const pad = parseFloat(st.paddingLeft) || 0;
          const canvas = document.createElement('canvas');
          const ctx = canvas.getContext('2d');
          ctx.font = `${st.fontWeight} ${st.fontSize} ${st.fontFamily}`;
          const wAlpha = ctx.measureText('alpha').width;
          const wSpaces = ctx.measureText('   ').width;
          return {
            xWord: r.left + pad + wAlpha / 2,
            xSpace: r.left + pad + wAlpha + wSpaces / 2,
            xBeta: r.left + pad + ctx.measureText('alpha   be').width,
            xGamma: r.left + pad + ctx.measureText('alpha   beta   ga').width,
            y: r.top + r.height / 2,
            val: el.value,
          };
        })()""")
        assert inp_info, "Quick Find input not active"
        # Mid-hold check (before mouseup!) + 2px micro-jitter
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=inp_info["xWord"], y=inp_info["y"])
        c.call("Input.dispatchMouseEvent", type="mousePressed", x=inp_info["xWord"], y=inp_info["y"], button="left", buttons=1, clickCount=1)
        c.call("Input.dispatchMouseEvent", type="mouseReleased", x=inp_info["xWord"], y=inp_info["y"], button="left", buttons=0, clickCount=1)
        time.sleep(0.05)
        c.call("Input.dispatchMouseEvent", type="mousePressed", x=inp_info["xWord"], y=inp_info["y"], button="left", buttons=1, clickCount=2)
        time.sleep(0.05)
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=inp_info["xWord"] - 2, y=inp_info["y"], button="left", buttons=1)
        time.sleep(0.05)
        inp_mid = c.eval("(() => { const e = document.activeElement; return e.value.slice(e.selectionStart, e.selectionEnd); })()")
        c.call("Input.dispatchMouseEvent", type="mouseReleased", x=inp_info["xWord"] - 2, y=inp_info["y"], button="left", buttons=0, clickCount=2)
        time.sleep(0.15)
        inp_on = c.eval("(() => { const e = document.activeElement; return [e.value.slice(e.selectionStart, e.selectionEnd), e.selectionStart, e.selectionEnd]; })()")
        check("ON Quick Find <input>: mid-hold BEFORE mouseup already trims all 3 trailing spaces", inp_mid == "alpha", inp_mid)
        check("ON Quick Find <input>: double-click 'alpha' trims all 3 trailing spaces", inp_on[0] == "alpha", inp_on)

        # Hold-60ms drag forward (alpha -> beta) and reverse (beta -> gamma -> alpha) in <input>
        drag(c, inp_info["xWord"], inp_info["y"], inp_info["xBeta"], inp_info["y"], click_count=2, hold=0.06)
        inp_fwd = c.eval("(() => { const e = document.activeElement; return [e.value.slice(e.selectionStart, e.selectionEnd), e.selectionDirection]; })()")
        check("ON Quick Find <input>: hold-60ms forward drag alpha->beta snaps word-by-word", inp_fwd == ["alpha   beta", "forward"], inp_fwd)
        drag(c, inp_info["xBeta"], inp_info["y"], inp_info["xGamma"], inp_info["y"], click_count=2, hold=0.06, x3=inp_info["xWord"], y3=inp_info["y"])
        inp_rev = c.eval("(() => { const e = document.activeElement; return [e.value.slice(e.selectionStart, e.selectionEnd), e.selectionDirection]; })()")
        check("ON Quick Find <input>: hold-60ms reverse drag beta->gamma->alpha snaps word-by-word", inp_rev == ["alpha   beta", "backward"], inp_rev)

        dblclick(c, inp_info["xSpace"], inp_info["y"])
        inp_sp = c.eval("(() => { const e = document.activeElement; return [e.value.slice(e.selectionStart, e.selectionEnd), e.selectionStart, e.selectionEnd]; })()")
        check("ON Quick Find <input>: double-click pure spaces keeps '   ' selected", inp_sp[0] == "   ", inp_sp)
        set_settings(c, base_off)
        dblclick(c, inp_info["xWord"], inp_info["y"])
        inp_off = c.eval("(() => { const e = document.activeElement; return [e.value.slice(e.selectionStart, e.selectionEnd), e.selectionStart, e.selectionEnd]; })()")
        check("OFF Quick Find <input>: double-click 'alpha' includes all 3 trailing spaces again", inp_off[0] == "alpha   ", inp_off)
        for _ in range(4):
            if not c.eval("!!document.querySelector('[role=\"dialog\"]')"):
                break
            c.key("Escape", "Escape", 27)
            time.sleep(0.35)

        # 14. Master switch OFF while trimDoubleClickSpace is ON -> disabled immediately
        set_settings(c, master_off)
        time.sleep(0.6)  # let fonts revert and layout settle
        clear_sel(c)
        r_quick = word_rect(c, "The quick brown fox", "quick")
        dblclick(c, r_quick["x"], r_quick["y"])
        s_moff = get_sel(c)
        at_pt = c.eval(f"document.elementFromPoint({r_quick['x']}, {r_quick['y']})?.outerHTML?.slice(0, 120)")
        check("master switch OFF: restores default trailing-space selection immediately", s_moff["text"] == "quick ", [s_moff, r_quick, at_pt])

    finally:
        set_settings(c, orig)
        c.close()

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=cdp.PORT)
    sys.exit(run(ap.parse_args().port))
