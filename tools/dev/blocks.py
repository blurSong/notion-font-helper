"""Helpers to build the test page via CDP (test page only)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

FRAME = "[...document.querySelectorAll('.notion-frame')].find(f => !f.closest('[aria-hidden=true]'))"


def focus_block_end(c, selector=".notion-text-block", index=0):
    """Put the caret at the end of an existing text block of the visible page."""
    c.eval("(() => { const e = %s.querySelectorAll(%r)[%d]; e.scrollIntoView({block: 'center'}); })()" % (FRAME, selector, index))
    time.sleep(0.3)
    c.click_selector(".notion-frame:not([aria-hidden=true] .notion-frame) %s .content-editable-leaf-rtl" % selector, index)
    time.sleep(0.2)
    c.key("End", "End", 35)


def slash(c, name, then=None):
    c.type_text("/" + name)
    time.sleep(0.6)
    c.key("Enter", "Enter", 13)
    time.sleep(1.5)
    if then:
        c.type_text(then)
        time.sleep(0.3)


def enter(c, n=1):
    for _ in range(n):
        c.key("Enter", "Enter", 13)
        time.sleep(0.4)


def blocks(c):
    return c.eval("(() => { const f = %s; return [...f.querySelectorAll('[data-block-id]')].map(e => [...e.classList].filter(x => /^notion-.*-block$/.test(x)).join(',') + ':' + e.textContent.slice(0, 14)); })()" % FRAME)


def frame_shot(c, path, scale=0.6, scroll=None):
    """Screenshot clipped to the visible page frame (never the sidebar)."""
    if scroll is not None:
        c.eval("(() => { const s = %s.querySelector('.notion-scroller'); if (s) s.scrollTop = %d; })()" % (FRAME, scroll))
        time.sleep(0.4)
    b = c.eval("(() => { const r = %s.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()" % FRAME)
    import base64
    r = c.call("Page.captureScreenshot", format="png", clip={"x": b[0], "y": b[1], "width": b[2], "height": b[3], "scale": scale})
    Path(path).write_bytes(base64.b64decode(r["data"]))


def caret_block(c):
    return c.eval("(() => { const s = getSelection(); const n = s.anchorNode; const e = n && (n.nodeType == 3 ? n.parentElement : n);"
                  " const b = e && e.closest('[data-block-id]'); if (!b) return null;"
                  " const prev = b.previousElementSibling || b.parentElement.previousElementSibling;"
                  " return [[...b.classList].filter(x => /^notion-.*-block$/.test(x)).join(','), b.textContent.slice(0, 12), prev && prev.textContent.slice(0, 12)]; })()")


def click_leaf(c, block_class, index=0):
    sel = ".notion-frame:not([aria-hidden=true] .notion-frame) .%s .content-editable-leaf-rtl" % block_class
    c.click_selector(sel, index)
    time.sleep(0.3)
    c.key("End", "End", 35)


def make(c, slash_name, block_class, text=None):
    """Caret is in an empty text block: run a slash command, then click into the new empty block and type."""
    c.type_text("/" + slash_name)
    time.sleep(0.9)
    c.key("Enter", "Enter", 13)
    time.sleep(1.5)
    if text is None:
        return
    n = c.eval("[...%s.querySelectorAll('.%s .content-editable-leaf-rtl')].filter(l => !l.textContent).length" % (FRAME, block_class))
    idx = c.eval("[...%s.querySelectorAll('.%s .content-editable-leaf-rtl')].findIndex(l => !l.textContent)" % (FRAME, block_class))
    if idx < 0:
        raise RuntimeError("no empty %s leaf (n=%s)" % (block_class, n))
    c.click_selector(".notion-frame:not([aria-hidden=true] .notion-frame) .%s .content-editable-leaf-rtl" % block_class, idx)
    time.sleep(0.3)
    c.type_text(text)
    time.sleep(0.4)


def click_text(c, text, scope="body", exact=True, wait=3.0):
    end = time.time() + wait
    while True:
        pt = _find_text(c, text, scope, exact)
        if pt or time.time() > end:
            break
        time.sleep(0.25)
    if not pt:
        raise RuntimeError("text not found: " + text)
    c.mouse(*pt)
    time.sleep(0.5)


def _find_text(c, text, scope, exact):
    return c.eval("""((t, scope, exact) => { const els = [...document.querySelectorAll(scope + ' [role=menuitem], ' + scope + ' [role=button], ' + scope + ' [role=option], ' + scope + ' div, ' + scope + ' span')]
      .filter(e => { const own = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.nodeValue.trim()).join(''); return exact ? own === t : own.includes(t); })
      .filter(e => e.getBoundingClientRect().width > 0 && !e.closest('[aria-hidden=true]'));
      if (!els.length) return null; const r = els[0].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })(%s, %s, %s)""" % (
        __import__("json").dumps(text), __import__("json").dumps(scope), "true" if exact else "false"))
