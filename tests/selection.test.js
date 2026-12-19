'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const S = require('../extension/shared/selection.js');

// Minimal DOM + Range + Selection + EventTarget harness for testing selection.js in pure Node.
class MockNode {
  constructor(nodeType) {
    this.nodeType = nodeType;
    this.parentNode = null;
    this.childNodes = [];
  }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get previousSibling() {
    if (!this.parentNode) return null;
    const i = this.parentNode.childNodes.indexOf(this);
    return i > 0 ? this.parentNode.childNodes[i - 1] : null;
  }
  get nextSibling() {
    if (!this.parentNode) return null;
    const i = this.parentNode.childNodes.indexOf(this);
    return i >= 0 && i + 1 < this.parentNode.childNodes.length ? this.parentNode.childNodes[i + 1] : null;
  }
  appendChild(child) {
    child.parentNode = this;
    this.childNodes.push(child);
    return child;
  }
  contains(other) {
    let cur = other;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentNode;
    }
    return false;
  }
}

class MockText extends MockNode {
  constructor(data) {
    super(3);
    this.data = data;
  }
}

class MockElement extends MockNode {
  constructor(tagName, attrs = {}, children = []) {
    super(1);
    this.tagName = tagName.toUpperCase();
    this.attrs = {};
    for (const [k, v] of Object.entries(attrs)) this.attrs[k.toLowerCase()] = String(v);
    const cls = (this.attrs.class || '').split(/\s+/).filter(Boolean);
    this.classList = { contains: (c) => cls.includes(c) };
    for (const ch of children) this.appendChild(typeof ch === 'string' ? new MockText(ch) : ch);
  }
  getAttribute(name) {
    const k = name.toLowerCase();
    return k in this.attrs ? this.attrs[k] : null;
  }
}

function pathOf(node) {
  const path = [];
  let cur = node;
  while (cur.parentNode) {
    path.push(cur.parentNode.childNodes.indexOf(cur));
    cur = cur.parentNode;
  }
  return path.reverse();
}

function comparePoints(nA, oA, nB, oB) {
  if (nA === nB) return oA < oB ? -1 : oA > oB ? 1 : 0;
  const pA = pathOf(nA);
  const pB = pathOf(nB);
  const len = Math.min(pA.length, pB.length);
  for (let i = 0; i < len; i++) {
    if (pA[i] !== pB[i]) return pA[i] < pB[i] ? -1 : 1;
  }
  // One node is an ancestor of the other.
  if (pA.length < pB.length) {
    // nA is ancestor of nB; nB lies inside child index pB[pA.length]
    return oA <= pB[pA.length] ? -1 : 1;
  }
  return pA[pB.length] < oB ? -1 : 1;
}

function commonAncestor(a, b) {
  const seen = new Set();
  for (let cur = a; cur; cur = cur.parentNode) seen.add(cur);
  for (let cur = b; cur; cur = cur.parentNode) if (seen.has(cur)) return cur;
  return null;
}

function walkText(root, out = []) {
  if (root.nodeType === 3) out.push(root);
  else for (const ch of root.childNodes) walkText(ch, out);
  return out;
}

class MockRange {
  constructor() {
    this.startContainer = null;
    this.startOffset = 0;
    this.endContainer = null;
    this.endOffset = 0;
  }
  setStart(node, offset) { this.startContainer = node; this.startOffset = offset; }
  setEnd(node, offset) { this.endContainer = node; this.endOffset = offset; }
  collapse(toStart) {
    if (toStart) { this.endContainer = this.startContainer; this.endOffset = this.startOffset; }
    else { this.startContainer = this.endContainer; this.startOffset = this.endOffset; }
  }
  get collapsed() {
    return this.startContainer === this.endContainer && this.startOffset === this.endOffset;
  }
  get commonAncestorContainer() { return commonAncestor(this.startContainer, this.endContainer); }
  cloneRange() {
    const r = new MockRange();
    r.setStart(this.startContainer, this.startOffset);
    r.setEnd(this.endContainer, this.endOffset);
    return r;
  }
  comparePoint(node, offset) {
    if (comparePoints(node, offset, this.startContainer, this.startOffset) < 0) return -1;
    if (comparePoints(node, offset, this.endContainer, this.endOffset) > 0) return 1;
    return 0;
  }
  intersectsNode(node) {
    if (!node.parentNode) return false;
    const idx = node.parentNode.childNodes.indexOf(node);
    const beforeEnd = comparePoints(node.parentNode, idx, this.endContainer, this.endOffset) < 0;
    const afterStart = comparePoints(node.parentNode, idx + 1, this.startContainer, this.startOffset) > 0;
    return beforeEnd && afterStart;
  }
  toString() {
    if (this.collapsed) return '';
    let root = this.commonAncestorContainer;
    while (root.parentNode) root = root.parentNode;
    let out = '';
    for (const t of walkText(root)) {
      const s = comparePoints(t, t.data.length, this.startContainer, this.startOffset);
      const e = comparePoints(t, 0, this.endContainer, this.endOffset);
      if (s <= 0 || e >= 0) continue;
      const from = t === this.startContainer ? this.startOffset : 0;
      const to = t === this.endContainer ? this.endOffset : t.data.length;
      out += t.data.slice(from, to);
    }
    return out;
  }
}

class MockSelection {
  constructor() {
    this.anchorNode = null;
    this.anchorOffset = 0;
    this.focusNode = null;
    this.focusOffset = 0;
    this._range = null;
  }
  get rangeCount() { return this._range ? 1 : 0; }
  get isCollapsed() { return !this._range || this._range.collapsed; }
  getRangeAt(i) {
    if (i !== 0 || !this._range) throw new RangeError();
    return this._range;
  }
  setBaseAndExtent(aNode, aOff, fNode, fOff) {
    this.anchorNode = aNode;
    this.anchorOffset = aOff;
    this.focusNode = fNode;
    this.focusOffset = fOff;
    const r = new MockRange();
    if (comparePoints(aNode, aOff, fNode, fOff) <= 0) {
      r.setStart(aNode, aOff);
      r.setEnd(fNode, fOff);
    } else {
      r.setStart(fNode, fOff);
      r.setEnd(aNode, aOff);
    }
    this._range = r;
  }
  removeAllRanges() { this._range = null; this.anchorNode = this.focusNode = null; }
  addRange(r) { this.setBaseAndExtent(r.startContainer, r.startOffset, r.endContainer, r.endOffset); }
  toString() { return this._range ? this._range.toString() : ''; }
}

class MockInput extends MockElement {
  constructor(tag, value, type = 'text') {
    super(tag);
    this.value = value;
    this.type = type;
    this.selectionStart = 0;
    this.selectionEnd = 0;
    this.selectionDirection = 'none';
  }
  setSelectionRange(start, end, dir = 'none') {
    this.selectionStart = start;
    this.selectionEnd = end;
    this.selectionDirection = dir;
  }
}

function makeEnv() {
  const listeners = { doc: [], win: [] };
  const sel = new MockSelection();
  let nextRafId = 1;
  let nextTimerId = 1;
  const rafQueue = new Map();
  const timerQueue = new Map();
  let caretMap = () => null;
  const doc = {
    activeElement: null,
    createRange: () => new MockRange(),
    caretPositionFromPoint: (x, y) => caretMap(x, y),
    addEventListener: (type, fn, capture = false) => listeners.doc.push({ type, fn, capture: !!capture }),
    removeEventListener: (type, fn, capture = false) => {
      listeners.doc = listeners.doc.filter((l) => !(l.type === type && l.fn === fn && l.capture === !!capture));
    },
    dispatch(type, event = {}) {
      const e = {
        button: 0,
        buttons: 1,
        detail: 1,
        clientX: 0,
        clientY: 0,
        shiftKey: false,
        ctrlKey: false,
        altKey: false,
        metaKey: false,
        defaultPrevented: false,
        preventDefault() { this.defaultPrevented = true; },
        ...event,
      };
      for (const l of [...listeners.doc]) if (l.type === type && l.capture) l.fn(e);
      for (const l of [...listeners.doc]) if (l.type === type && !l.capture) l.fn(e);
      return e;
    },
  };
  const win = {
    getSelection: () => sel,
    requestAnimationFrame: (cb) => {
      const id = nextRafId++;
      rafQueue.set(id, cb);
      return id;
    },
    cancelAnimationFrame: (id) => { rafQueue.delete(id); },
    setTimeout: (cb) => {
      const id = nextTimerId++;
      timerQueue.set(id, cb);
      return id;
    },
    clearTimeout: (id) => { timerQueue.delete(id); },
    addEventListener: (type, fn) => listeners.win.push({ type, fn }),
    removeEventListener: (type, fn) => { listeners.win = listeners.win.filter((l) => !(l.type === type && l.fn === fn)); },
    dispatch(type, event = {}) { for (const l of [...listeners.win]) if (l.type === type) l.fn(event); },
  };
  const flushFrames = () => {
    const entries = [...rafQueue.entries()];
    rafQueue.clear();
    for (const [, cb] of entries) cb();
  };
  const flushTimers = () => {
    const entries = [...timerQueue.entries()];
    timerQueue.clear();
    for (const [, cb] of entries) cb();
  };
  const setCaretMapper = (fn) => { caretMap = fn; };
  return { win, doc, sel, listeners, rafQueue, timerQueue, flushFrames, flushTimers, setCaretMapper };
}

const el = (tag, attrs, children) => new MockElement(tag, attrs, children);
const txt = (s) => new MockText(s);

test('countTrailingSpaces matches horizontal whitespace only', () => {
  assert.equal(S.countTrailingSpaces(''), 0);
  assert.equal(S.countTrailingSpaces('hello'), 0);
  assert.equal(S.countTrailingSpaces('hello '), 1);
  assert.equal(S.countTrailingSpaces('hello   '), 3);
  assert.equal(S.countTrailingSpaces('hello\u00a0\t\u3000'), 3);
  assert.equal(S.countTrailingSpaces('hello\n'), 0);
  assert.equal(S.countTrailingSpaces('hello\r\n'), 0);
  assert.equal(S.countTrailingSpaces('hello\u200b'), 0);
  assert.equal(S.countTrailingSpaces('hello\ufeff'), 0);
  assert.equal(S.countTrailingSpaces('   '), 3);
});

test('trimInputSelection handles text inputs, textareas, directions, and edge cases', () => {
  const inp = new MockInput('input', 'hello world  ', 'text');
  inp.setSelectionRange(0, 6, 'forward');
  assert.equal(S.trimInputSelection(inp), true);
  assert.equal(inp.selectionStart, 0);
  assert.equal(inp.selectionEnd, 5);
  assert.equal(inp.selectionDirection, 'forward');

  // Backward selection direction preserved.
  inp.setSelectionRange(0, 13, 'backward');
  assert.equal(S.trimInputSelection(inp), true);
  assert.equal(inp.selectionStart, 0);
  assert.equal(inp.selectionEnd, 11);
  assert.equal(inp.selectionDirection, 'backward');

  // All-space selection untouched.
  const sp = new MockInput('input', 'a   b', 'search');
  sp.setSelectionRange(1, 4, 'forward');
  assert.equal(S.trimInputSelection(sp), false);
  assert.equal(sp.selectionEnd, 4);

  // Textarea with tabs and NBSP.
  const ta = new MockInput('textarea', 'foo\t\u00a0bar\n  ', '');
  ta.setSelectionRange(0, 5, 'none');
  assert.equal(S.trimInputSelection(ta), true);
  assert.equal(ta.selectionEnd, 3);

  // Newline is not trimmed.
  ta.setSelectionRange(5, 9, 'none'); // "bar\n"
  assert.equal(S.trimInputSelection(ta), false);
  assert.equal(ta.selectionEnd, 9);

  // Non-text inputs skipped safely.
  for (const type of ['email', 'number', 'checkbox', 'date', 'range', 'button']) {
    const other = new MockInput('input', 'foo ', type);
    Object.defineProperty(other, 'selectionStart', { get() { throw new Error('InvalidStateError'); } });
    assert.equal(S.isTextInput(other), false, type);
    assert.equal(S.trimInputSelection(other), false, type);
  }
});

test('trimDomSelection: single text node, multiple spaces, NBSP, CJK, whitespace-only, newline', () => {
  const { win, doc, sel } = makeEnv();
  const t = txt('hello   \u00a0world 使用 Geist 字体\n');
  const p = el('div', {}, [t]);

  // "hello   \u00a0" -> "hello"
  sel.setBaseAndExtent(t, 0, t, 9);
  assert.equal(S.trimDomSelection(win, doc, p, p), true);
  assert.equal(sel.toString(), 'hello');
  assert.equal(sel.anchorOffset, 0);
  assert.equal(sel.focusOffset, 5);

  // All spaces "   \u00a0" -> untouched.
  sel.setBaseAndExtent(t, 5, t, 9);
  assert.equal(S.trimDomSelection(win, doc, p, p), false);
  assert.equal(sel.toString(), '   \u00a0');

  // CJK word + space "使用 " -> "使用".
  const idx = t.data.indexOf('使用 ');
  sel.setBaseAndExtent(t, idx, t, idx + 3);
  assert.equal(S.trimDomSelection(win, doc, p, p), true);
  assert.equal(sel.toString(), '使用');

  // No trailing space -> untouched.
  sel.setBaseAndExtent(t, idx, t, idx + 2);
  assert.equal(S.trimDomSelection(win, doc, p, p), false);

  // Trailing newline -> untouched.
  sel.setBaseAndExtent(t, t.data.indexOf('字体'), t, t.data.length);
  assert.equal(S.trimDomSelection(win, doc, p, p), false);
  assert.equal(sel.toString(), '字体\n');
});

test('trimDomSelection: inline code / bold span boundary lands cleanly inside span', () => {
  const { win, doc, sel } = makeEnv();
  const before = txt('使用 ');
  const codeText = txt('Geist');
  const codeSpan = el('span', {}, [codeText]);
  const after = txt(' 字体');
  const leaf = el('div', {}, [before, codeSpan, after]);

  // Blink double-clicking "Geist" selects from (codeText, 0) to (after, 1) -> "Geist ".
  sel.setBaseAndExtent(codeText, 0, after, 1);
  assert.equal(sel.toString(), 'Geist ');
  assert.equal(S.trimDomSelection(win, doc, codeSpan, codeSpan), true);
  assert.equal(sel.toString(), 'Geist');
  assert.equal(sel.anchorNode, codeText);
  assert.equal(sel.anchorOffset, 0);
  assert.equal(sel.focusNode, codeText);
  assert.equal(sel.focusOffset, 5);

  // Notion wraps inline code in <div class="notion-inline-code-container" style="display:inline"><span>p1</span></div>.
  const icText = txt('p1');
  const icSpan = el('span', {}, [icText]);
  const icDiv = el('div', { class: 'notion-inline-code-container' }, [icSpan]);
  icDiv.style = { display: 'inline' };
  const icTail = txt(' end');
  const icLeaf = el('div', {}, [txt('IC para '), icDiv, icTail]);
  sel.setBaseAndExtent(icText, 0, icTail, 1);
  assert.equal(S.trimDomSelection(win, doc, icSpan, icSpan), true);
  assert.equal(sel.toString(), 'p1');
  assert.equal(sel.focusNode, icText);
  assert.equal(sel.focusOffset, 2);
});

test('trimDomSelection: spaces split across nested spans and empty inline spans', () => {
  const { win, doc, sel } = makeEnv();
  const inner = txt('foo ');
  const emptySpan = el('span', {}, []);
  const tail = txt(' bar');
  const leaf = el('div', {}, [el('b', {}, [el('span', {}, [inner])]), emptySpan, tail]);

  sel.setBaseAndExtent(inner, 0, tail, 1);
  assert.equal(sel.toString(), 'foo  ');
  assert.equal(S.trimDomSelection(win, doc, leaf, leaf), true);
  assert.equal(sel.toString(), 'foo');
  assert.equal(sel.focusNode, inner);
  assert.equal(sel.focusOffset, 3);
});

test('trimDomSelection: stops at atomic elements (img, wrapped img, contenteditable=false mention)', () => {
  const { win, doc, sel } = makeEnv();
  const w = txt('foo');
  const img = el('img', { alt: 'x' });
  const afterImg = txt(' bar');
  const leaf1 = el('div', {}, [el('b', {}, [w]), img, afterImg]);

  sel.setBaseAndExtent(w, 0, afterImg, 1);
  assert.equal(S.trimDomSelection(win, doc, leaf1, leaf1), true);
  assert.equal(sel.focusNode, afterImg);
  assert.equal(sel.focusOffset, 0); // stays right after <img>, does not unselect <img>

  const w2 = txt('hi ');
  const wrappedImg = el('span', {}, [el('img')]);
  const afterWrapped = txt(' next');
  const leaf2 = el('div', {}, [w2, wrappedImg, afterWrapped]);
  sel.setBaseAndExtent(w2, 0, afterWrapped, 1);
  assert.equal(S.trimDomSelection(win, doc, leaf2, leaf2), true);
  assert.equal(sel.focusNode, afterWrapped);
  assert.equal(sel.focusOffset, 0); // does not jump past wrapped <img> to trim space before it

  const mentionText = txt('Page');
  const mention = el('span', { contenteditable: 'false' }, [mentionText]);
  const afterMention = txt(' text');
  const leaf3 = el('div', {}, [mention, afterMention]);
  sel.setBaseAndExtent(leaf3, 0, afterMention, 1);
  assert.equal(sel.toString(), 'Page ');
  assert.equal(S.trimDomSelection(win, doc, leaf3, leaf3), true);
  assert.equal(sel.toString(), 'Page');
  assert.equal(sel.focusNode, afterMention);
  assert.equal(sel.focusOffset, 0); // does not step inside contenteditable="false"
});

test('trimDomSelection: multi-block selection and block barrier', () => {
  const { win, doc, sel } = makeEnv();
  const t1 = txt('hello ');
  const t2 = txt('world ');
  const p1 = el('p', {}, [t1]);
  const p2 = el('p', {}, [t2]);
  const root = el('div', {}, [p1, p2]);

  // Double-click-drag from p1 to p2 trims trailing space in p2 only.
  sel.setBaseAndExtent(t1, 0, t2, 6);
  assert.equal(S.trimDomSelection(win, doc, p1, p2), true);
  assert.equal(sel.toString(), 'hello world');
  assert.equal(sel.focusNode, t2);
  assert.equal(sel.focusOffset, 5);

  // Leading spaces in p2 do not cross back into p1.
  const t3 = txt('   bar');
  const p3 = el('p', {}, [t3]);
  const root2 = el('div', {}, [p1, p3]);
  sel.setBaseAndExtent(t1, 0, t3, 3);
  assert.equal(S.trimDomSelection(win, doc, p1, p3), true);
  assert.equal(sel.focusNode, t3);
  assert.equal(sel.focusOffset, 0);
});

test('trimDomSelection: element-node boundaries, zero-offset end, and backwards selection', () => {
  const { win, doc, sel } = makeEnv();
  const t1 = txt('word ');
  const t2 = txt('next');
  const s1 = el('span', {}, [t1]);
  const s2 = el('span', {}, [t2]);
  const box = el('div', {}, [s1, s2]);

  // Element endContainer: (box, 1) right after <span>word </span>.
  sel.setBaseAndExtent(t1, 0, box, 1);
  assert.equal(S.trimDomSelection(win, doc, box, box), true);
  assert.equal(sel.toString(), 'word');
  assert.equal(sel.focusNode, t1);
  assert.equal(sel.focusOffset, 4);

  // Zero-offset end in next text node: (t2, 0).
  sel.setBaseAndExtent(t1, 0, t2, 0);
  assert.equal(S.trimDomSelection(win, doc, box, box), true);
  assert.equal(sel.toString(), 'word');
  assert.equal(sel.focusNode, t1);
  assert.equal(sel.focusOffset, 4);

  // All-space selection with element startContainer stays untouched.
  const sp = txt('   ');
  const spBox = el('div', {}, [el('span', {}, [sp])]);
  sel.setBaseAndExtent(spBox, 0, sp, 3);
  assert.equal(S.trimDomSelection(win, doc, spBox, spBox), false);
  assert.equal(sel.toString(), '   ');

  // Backwards selection preserves anchor-at-end / focus-at-start.
  const multi = txt('alpha beta gamma');
  const para = el('div', {}, [multi]);
  sel.setBaseAndExtent(multi, 11, multi, 0); // anchor=11 ("alpha beta "), focus=0
  assert.equal(S.trimDomSelection(win, doc, para, para), true);
  assert.equal(sel.toString(), 'alpha beta');
  assert.equal(sel.anchorNode, multi);
  assert.equal(sel.anchorOffset, 10);
  assert.equal(sel.focusNode, multi);
  assert.equal(sel.focusOffset, 0);
});

test('trimDomSelection: ignores clicks on unrelated UI elements (e.g. toolbar buttons)', () => {
  const { win, doc, sel } = makeEnv();
  const pageText = txt('hello world');
  const page = el('div', {}, [pageText]);
  const toolbarBtn = el('button', {}, [txt('Bold')]);
  el('div', {}, [page, toolbarBtn]);

  sel.setBaseAndExtent(pageText, 0, pageText, 6); // manually selected "hello "
  assert.equal(S.trimDomSelection(win, doc, toolbarBtn, toolbarBtn), false);
  assert.equal(sel.toString(), 'hello ');
});

test('attachDoubleClickTrimmer: full mouse/dblclick/drag/modifier/toggle lifecycle', () => {
  const { win, doc, sel, listeners } = makeEnv();
  const t = txt('alpha beta gamma ');
  const para = el('div', {}, [t]);
  const inp = new MockInput('input', 'one two ', 'text');
  el('div', {}, [para, inp]);

  let enabled = false;
  const detach = S.attachDoubleClickTrimmer(win, doc, () => enabled);

  // Disabled: double-click does nothing.
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 2, target: para });
  doc.dispatch('mouseup', { detail: 2, target: para });
  doc.dispatch('dblclick', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha ');

  // Enable dynamically: normal double-click trims on mouseup.
  enabled = true;
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 2, target: para });
  doc.dispatch('mouseup', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha');
  doc.dispatch('dblclick', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha');

  // Double-click + drag (no dblclick event): trims on mouseup.
  sel.setBaseAndExtent(t, 0, t, 11); // "alpha beta "
  doc.dispatch('mousedown', { detail: 2, target: para });
  doc.dispatch('mouseup', { detail: 0, target: para });
  assert.equal(sel.toString(), 'alpha beta');

  // Single-click + drag (detail === 1): untouched.
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 1, target: para });
  doc.dispatch('mouseup', { detail: 1, target: para });
  assert.equal(sel.toString(), 'alpha ');

  // Triple-click (detail === 3): untouched even if paragraph ends with space.
  sel.setBaseAndExtent(t, 0, t, t.data.length);
  doc.dispatch('mousedown', { detail: 3, target: para });
  doc.dispatch('mouseup', { detail: 3, target: para });
  assert.equal(sel.toString(), 'alpha beta gamma ');

  // Modifiers and right-click: untouched.
  for (const ev of [{ shiftKey: true }, { ctrlKey: true }, { altKey: true }, { metaKey: true }, { button: 2 }]) {
    sel.setBaseAndExtent(t, 0, t, 6);
    doc.dispatch('mousedown', { detail: 2, target: para, ...ev });
    doc.dispatch('mouseup', { detail: 2, target: para, ...ev });
    assert.equal(sel.toString(), 'alpha ', JSON.stringify(ev));
  }

  // Prevented mousedown: untouched.
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 2, target: para, defaultPrevented: true });
  doc.dispatch('mouseup', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha ');

  // Window blur between mousedown and mouseup disarms.
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 2, target: para });
  win.dispatch('blur');
  doc.dispatch('mouseup', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha ');

  // Late selection set between mouseup and dblclick: trimmed on dblclick.
  sel.removeAllRanges();
  doc.dispatch('mousedown', { detail: 2, target: para });
  doc.dispatch('mouseup', { detail: 2, target: para });
  sel.setBaseAndExtent(t, 6, t, 11); // "beta "
  doc.dispatch('dblclick', { detail: 2, target: para });
  assert.equal(sel.toString(), 'beta');

  // Input double-click + drag ending outside input still trims the input.
  doc.activeElement = inp;
  inp.setSelectionRange(0, 4, 'forward'); // "one "
  doc.dispatch('mousedown', { detail: 2, target: inp });
  doc.dispatch('mouseup', { detail: 0, target: para });
  assert.equal(inp.selectionEnd, 3);

  // Input still activeElement, but user double-clicks a paragraph: trims paragraph, not input.
  inp.setSelectionRange(0, 4, 'forward');
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 2, target: para });
  doc.dispatch('mouseup', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha');
  assert.equal(inp.selectionEnd, 4);

  // Toggle OFF again: stops trimming.
  enabled = false;
  sel.setBaseAndExtent(t, 0, t, 6);
  doc.dispatch('mousedown', { detail: 2, target: para });
  doc.dispatch('mouseup', { detail: 2, target: para });
  assert.equal(sel.toString(), 'alpha ');

  detach();
  assert.equal(listeners.doc.length, 0);
  assert.equal(listeners.win.length, 0);
});

test('wordBoundsInString handles English, CJK, underscores, and space runs', () => {
  assert.deepEqual(S.wordBoundsInString('The quick brown fox', 6), { start: 4, end: 9, isSpace: false });
  assert.deepEqual(S.wordBoundsInString('alpha   beta', 6), { start: 5, end: 8, isSpace: true });
  assert.deepEqual(S.wordBoundsInString('foo_bar baz', 3), { start: 0, end: 7, isSpace: false });
  assert.deepEqual(S.wordBoundsInString('中文 English', 1), { start: 0, end: 2, isSpace: false });
  assert.deepEqual(S.wordBoundsInString('fox', 3), { start: 0, end: 3, isSpace: false });
});

test('pre-paint rAF trims BEFORE mouseup, protects micro-jitter, and supports DOM word-drag', () => {
  const { win, doc, sel, rafQueue, flushFrames, setCaretMapper } = makeEnv();
  const t = txt('The quick brown fox jumps');
  const page = el('div', { class: 'notion-page-content' }, [el('div', { contenteditable: 'true' }, [t])]);
  const sidebar = el('div', {}, [txt('Sidebar')]);
  el('div', {}, [page, sidebar]);
  const para = page.firstChild;

  const detach = S.attachDoubleClickTrimmer(win, doc, () => true);

  // 1. Plain double-click: Blink sets "quick " right after mousedown; rAF trims BEFORE mouseup!
  doc.dispatch('mousedown', { detail: 2, target: para, clientX: 50, clientY: 10 });
  sel.setBaseAndExtent(t, 4, t, 10); // Blink default action selects "quick "
  assert.equal(rafQueue.size, 1);
  flushFrames(); // Before first paint (mouse button STILL down!)
  assert.equal(sel.toString(), 'quick');

  // Micro-jitter (< 4px) while button is held: even if Blink shrinks selection after mousemove,
  // pre-paint rAF restores "quick" before paint!
  doc.dispatch('mousemove', { buttons: 1, clientX: 52, clientY: 11 });
  sel.setBaseAndExtent(t, 4, t, 6); // simulate Blink's post-trim kCharacter drag shrinking to "qu"
  flushFrames();
  assert.equal(sel.toString(), 'quick');

  // 2. Forward drag onto mid-"brown" (offset 12) -> pre-paint rAF snaps to full word "quick brown".
  setCaretMapper((x) => {
    if (x === 100) return { offsetNode: t, offset: 12 }; // mid "brown"
    if (x === 120) return { offsetNode: t, offset: 15 }; // space after "brown"
    if (x === 140) return { offsetNode: t, offset: 17 }; // mid "fox"
    if (x === 20) return { offsetNode: t, offset: 1 };   // mid "The"
    if (x === 50) return { offsetNode: t, offset: 6 };   // back inside "quick"
    if (x === 999) return { offsetNode: sidebar.firstChild, offset: 2 }; // outside scope
    return null;
  });
  doc.dispatch('mousemove', { buttons: 1, clientX: 100, clientY: 10 });
  sel.setBaseAndExtent(t, 4, t, 11); // simulate Blink overwriting with "quick b"
  flushFrames();
  assert.equal(sel.toString(), 'quick brown');

  // Hovering the space after "brown" does NOT include trailing space.
  doc.dispatch('mousemove', { buttons: 1, clientX: 120, clientY: 10 });
  flushFrames();
  assert.equal(sel.toString(), 'quick brown');

  // Continuing forward to "fox".
  doc.dispatch('mousemove', { buttons: 1, clientX: 140, clientY: 10 });
  flushFrames();
  assert.equal(sel.toString(), 'quick brown fox');

  // Reversing mid-drag back into anchor word "quick".
  doc.dispatch('mousemove', { buttons: 1, clientX: 50, clientY: 10 });
  flushFrames();
  assert.equal(sel.toString(), 'quick');

  // Reversing all the way backward onto "The" -> backward selection "The quick" (no trailing space!).
  doc.dispatch('mousemove', { buttons: 1, clientX: 20, clientY: 10 });
  sel.setBaseAndExtent(t, 1, t, 1); // simulate Blink collapsing backward drag
  flushFrames();
  assert.equal(sel.toString(), 'The quick');
  assert.equal(sel.anchorOffset, 9);
  assert.equal(sel.focusOffset, 0);

  // Dragging outside .notion-page-content (into sidebar) keeps current selection safely.
  doc.dispatch('mousemove', { buttons: 1, clientX: 999, clientY: 10 });
  flushFrames();
  assert.equal(sel.toString(), 'The quick');

  doc.dispatch('mouseup', { detail: 2, target: para });
  assert.equal(sel.toString(), 'The quick');

  // 3. Inline code boundary: hovering space right after span stays inside span.
  const icText = txt('p1');
  const icSpan = el('span', {}, [icText]);
  const icTail = txt(' end');
  const icPara = el('div', { contenteditable: 'true' }, [txt('IC para '), icSpan, icTail]);
  page.appendChild(icPara);
  doc.dispatch('mousedown', { detail: 2, target: icSpan, clientX: 60, clientY: 30 });
  sel.setBaseAndExtent(icText, 0, icTail, 1); // "p1 "
  flushFrames();
  assert.equal(sel.toString(), 'p1');
  assert.equal(sel.focusNode, icText);
  setCaretMapper((x) => (x === 70 ? { offsetNode: icTail, offset: 0 } : { offsetNode: icTail, offset: 2 }));
  doc.dispatch('mousemove', { buttons: 1, clientX: 70, clientY: 30 }); // space right after p1
  flushFrames();
  assert.equal(sel.toString(), 'p1');
  assert.equal(sel.focusNode, icText);
  doc.dispatch('mousemove', { buttons: 1, clientX: 85, clientY: 30 }); // onto "end"
  flushFrames();
  assert.equal(sel.toString(), 'p1 end');
  doc.dispatch('mouseup', { detail: 2, target: icPara });
  assert.equal(sel.toString(), 'p1 end');

  // 4. Prevented mousedown or blur cancels pending rAF.
  doc.dispatch('mousedown', { detail: 2, target: para, defaultPrevented: true });
  assert.equal(rafQueue.size, 0);
  doc.dispatch('mousedown', { detail: 2, target: para });
  assert.equal(rafQueue.size, 1);
  win.dispatch('blur');
  assert.equal(rafQueue.size, 0);

  detach();
});

test('pre-paint rAF + word-drag works for <input> forward, backward, and reversed', () => {
  const { win, doc, flushFrames } = makeEnv();
  const inp = new MockInput('input', 'alpha beta gamma ', 'text');
  doc.activeElement = inp;

  const detach = S.attachDoubleClickTrimmer(win, doc, () => true);

  // Double-click "beta" -> Blink selects "beta " [6, 11]; rAF trims to [6, 10] BEFORE mouseup.
  doc.dispatch('mousedown', { detail: 2, target: inp, clientX: 60, clientY: 10 });
  inp.setSelectionRange(6, 11, 'forward');
  flushFrames();
  assert.equal(inp.selectionStart, 6);
  assert.equal(inp.selectionEnd, 10);

  // Micro-jitter (< 4px): even if Blink shrinks selection to "be", pre-paint rAF restores "beta".
  doc.dispatch('mousemove', { buttons: 1, clientX: 61, clientY: 10 });
  inp.setSelectionRange(6, 8, 'forward');
  flushFrames();
  assert.equal(inp.value.slice(inp.selectionStart, inp.selectionEnd), 'beta');

  // Drag forward into "gamma" (Blink sets [6, 13]) -> snaps to [6, 16] ("beta gamma", no trailing space).
  doc.dispatch('mousemove', { buttons: 1, clientX: 100, clientY: 10 });
  inp.setSelectionRange(6, 13, 'forward');
  flushFrames();
  assert.equal(inp.value.slice(inp.selectionStart, inp.selectionEnd), 'beta gamma');
  assert.equal(inp.selectionDirection, 'forward');

  // Drag past trailing space at end (Blink sets [6, 17]) -> still "beta gamma" (no trailing space).
  doc.dispatch('mousemove', { buttons: 1, clientX: 130, clientY: 10 });
  inp.setSelectionRange(6, 17, 'forward');
  flushFrames();
  assert.equal(inp.value.slice(inp.selectionStart, inp.selectionEnd), 'beta gamma');

  // Reverse and drag backward into "alpha" (Blink collapses to [2, 2]) -> snaps to [0, 10] backward ("alpha beta").
  doc.dispatch('mousemove', { buttons: 1, clientX: 15, clientY: 10 });
  inp.setSelectionRange(2, 2, 'none');
  doc.dispatch('selectionchange');
  assert.equal(inp.value.slice(inp.selectionStart, inp.selectionEnd), 'alpha beta');
  assert.equal(inp.selectionDirection, 'backward');

  doc.dispatch('mouseup', { detail: 2, target: inp });
  assert.equal(inp.value.slice(inp.selectionStart, inp.selectionEnd), 'alpha beta');

  detach();
});

test('selectionchange and timer fallback trim early while ignoring stale collapsed selectionchange', () => {
  const { win, doc, sel, rafQueue, timerQueue, flushTimers } = makeEnv();
  const t = txt('hello world ');
  const para = el('div', {}, [t]);
  const detach = S.attachDoubleClickTrimmer(win, doc, () => true);

  // Stale collapsed selectionchange right after mousedown does NOT disarm or consume the trim.
  doc.dispatch('mousedown', { detail: 2, target: para });
  sel.setBaseAndExtent(t, 2, t, 2); // collapsed caret
  doc.dispatch('selectionchange');
  assert.equal(rafQueue.size, 1);
  assert.equal(timerQueue.size, 1);

  // Non-collapsed selectionchange trims immediately and cancels both pending rAF and timer.
  sel.setBaseAndExtent(t, 0, t, 6); // "hello "
  doc.dispatch('selectionchange');
  assert.equal(sel.toString(), 'hello');
  assert.equal(rafQueue.size, 0);
  assert.equal(timerQueue.size, 0);
  doc.dispatch('mouseup', { detail: 2, target: para });

  // Timer fallback trims even when rAF is throttled/hidden.
  doc.dispatch('mousedown', { detail: 2, target: para });
  sel.setBaseAndExtent(t, 6, t, 12); // "world "
  flushTimers();
  assert.equal(sel.toString(), 'world');
  assert.equal(rafQueue.size, 0);
  doc.dispatch('mouseup', { detail: 2, target: para });

  detach();
});
