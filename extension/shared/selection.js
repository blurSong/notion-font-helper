(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.NFH_SEL = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Horizontal whitespace only (no line breaks, no zero-width chars used by Notion as inline anchors).
  const TRAILING_SPACE = /[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]/;
  const TEXT_INPUT_TYPES = new Set(['', 'text', 'search', 'url', 'tel', 'password']);
  const BLOCK_TAGS = new Set([
    'ADDRESS', 'ARTICLE', 'ASIDE', 'BLOCKQUOTE', 'DD', 'DETAILS', 'DIALOG',
    'DIV', 'DL', 'DT', 'FIELDSET', 'FIGCAPTION', 'FIGURE', 'FOOTER', 'FORM',
    'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'HEADER', 'HGROUP', 'LI', 'MAIN',
    'NAV', 'OL', 'P', 'PRE', 'SECTION', 'TABLE', 'TBODY', 'TD', 'TFOOT', 'TH',
    'THEAD', 'TR', 'UL',
  ]);
  const ATOMIC_TAGS = new Set([
    'AUDIO', 'BR', 'BUTTON', 'CANVAS', 'EMBED', 'HR', 'IFRAME', 'IMG', 'INPUT',
    'MATH', 'OBJECT', 'SELECT', 'SVG', 'TEXTAREA', 'VIDEO',
  ]);
  const BARRIER = {};
  const DRAG_THRESHOLD = 4;
  let wordSegmenter;

  function getWordSegmenter() {
    if (wordSegmenter === undefined) {
      wordSegmenter = typeof Intl !== 'undefined' && typeof Intl.Segmenter === 'function'
        ? new Intl.Segmenter(undefined, { granularity: 'word' })
        : null;
    }
    return wordSegmenter;
  }

  function wordBoundsInString(str, offset) {
    if (!str || str.length === 0) return { start: 0, end: 0, isSpace: false };
    const idx = Math.min(Math.max(0, offset), str.length - 1);
    if (TRAILING_SPACE.test(str[idx])) {
      let s = idx;
      let e = idx + 1;
      while (s > 0 && TRAILING_SPACE.test(str[s - 1])) s--;
      while (e < str.length && TRAILING_SPACE.test(str[e])) e++;
      return { start: s, end: e, isSpace: true };
    }
    const seg = getWordSegmenter();
    if (seg) {
      let winStart = 0;
      let winEnd = str.length;
      if (str.length > 4096) {
        winStart = Math.max(0, idx - 512);
        winEnd = Math.min(str.length, idx + 512);
        while (winStart > 0 && !/\s/.test(str[winStart - 1]) && idx - winStart < 1024) winStart--;
        while (winEnd < str.length && !/\s/.test(str[winEnd]) && winEnd - idx < 1024) winEnd++;
      }
      const slice = winStart === 0 && winEnd === str.length ? str : str.slice(winStart, winEnd);
      const rel = idx - winStart;
      for (const part of seg.segment(slice)) {
        const pEnd = part.index + part.segment.length;
        if (rel >= part.index && rel < pEnd) {
          return { start: winStart + part.index, end: winStart + pEnd, isSpace: false };
        }
      }
    }
    let s = idx;
    let e = idx + 1;
    while (s > 0 && !/\s/.test(str[s - 1])) s--;
    while (e < str.length && !/\s/.test(str[e])) e++;
    return { start: s, end: e, isSpace: false };
  }

  function countTrailingSpaces(str) {
    let n = 0;
    for (let i = str.length - 1; i >= 0 && TRAILING_SPACE.test(str[i]); i--) n++;
    return n;
  }

  function isTextInput(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.tagName === 'TEXTAREA') return true;
    return el.tagName === 'INPUT' && TEXT_INPUT_TYPES.has(String(el.type || '').toLowerCase());
  }

  function trimInputSelection(el) {
    if (!isTextInput(el)) return false;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    if (typeof start !== 'number' || typeof end !== 'number' || end <= start) return false;
    const trailing = countTrailingSpaces(el.value.slice(start, end));
    if (trailing === 0 || trailing >= end - start) return false;
    el.setSelectionRange(start, end - trailing, el.selectionDirection || 'none');
    return true;
  }

  function isBarrier(el) {
    if (!el || el.nodeType !== 1) return false;
    if (ATOMIC_TAGS.has(el.tagName)) return true;
    if (el.getAttribute && el.getAttribute('contenteditable') === 'false') return true;
    if (BLOCK_TAGS.has(el.tagName)) return !(el.style && el.style.display === 'inline');
    return false;
  }

  function leftmostText(node) {
    if (node.nodeType === 3) return node.data.length > 0 ? node : null;
    if (node.nodeType !== 1) return null;
    if (isBarrier(node)) return BARRIER;
    for (let child = node.firstChild; child; child = child.nextSibling) {
      const r = leftmostText(child);
      if (r) return r;
    }
    return null;
  }

  function rightmostText(node) {
    if (node.nodeType === 3) return node.data.length > 0 ? node : null;
    if (node.nodeType !== 1) return null;
    if (isBarrier(node)) return BARRIER;
    for (let child = node.lastChild; child; child = child.previousSibling) {
      const r = rightmostText(child);
      if (r) return r;
    }
    return null;
  }

  function prevTextInInline(node, boundary) {
    let cur = node;
    while (cur && cur !== boundary) {
      for (let sib = cur.previousSibling; sib; sib = sib.previousSibling) {
        const r = rightmostText(sib);
        if (r === BARRIER) return null;
        if (r) return r;
      }
      const parent = cur.parentNode;
      if (!parent || parent === boundary || isBarrier(parent)) return null;
      cur = parent;
    }
    return null;
  }

  function resolveEnd(container, offset, boundary) {
    if (container.nodeType === 3) return { node: container, offset };
    if (container.nodeType !== 1) return null;
    for (let i = offset - 1; i >= 0; i--) {
      const r = rightmostText(container.childNodes[i]);
      if (r === BARRIER) return null;
      if (r) return { node: r, offset: r.data.length };
    }
    const prev = prevTextInInline(container, boundary);
    return prev ? { node: prev, offset: prev.data.length } : null;
  }

  function trimRangeEnd(range, doc) {
    const orig = range.toString();
    const trailing = countTrailingSpaces(orig);
    if (trailing === 0 || trailing >= orig.length) return null;

    const boundary = range.commonAncestorContainer;
    const startRange = doc.createRange();
    startRange.setStart(range.startContainer, range.startOffset);
    startRange.collapse(true);
    const afterStart = (node, offset) => startRange.comparePoint(node, offset) > 0;

    const cur = resolveEnd(range.endContainer, range.endOffset, boundary);
    if (!cur) return null;

    let endNode = cur.node;
    let endOffset = cur.offset;
    let left = trailing;
    let trimmed = 0;

    while (left > 0) {
      while (left > 0 && endOffset > 0 && TRAILING_SPACE.test(endNode.data[endOffset - 1])) {
        if (!afterStart(endNode, endOffset - 1)) {
          left = 0;
          break;
        }
        endOffset--;
        left--;
        trimmed++;
      }
      if (endOffset > 0) break;
      const prev = prevTextInInline(endNode, boundary);
      if (!prev || !afterStart(prev, prev.data.length)) break;
      endNode = prev;
      endOffset = prev.data.length;
    }

    if (trimmed === 0 || !afterStart(endNode, endOffset)) return null;
    const check = doc.createRange();
    check.setStart(range.startContainer, range.startOffset);
    check.setEnd(endNode, endOffset);
    if (check.collapsed || check.toString().length === 0) return null;
    return { endNode, endOffset };
  }

  function isBackwards(sel, range) {
    if (!sel.anchorNode || !sel.focusNode) return false;
    if (sel.anchorNode === sel.focusNode) return sel.anchorOffset > sel.focusOffset;
    const r = range.cloneRange();
    r.setStart(sel.anchorNode, sel.anchorOffset);
    r.collapse(true);
    return r.comparePoint(sel.focusNode, sel.focusOffset) < 0;
  }

  function isTargetRelated(range, target) {
    if (!target || typeof target.nodeType !== 'number') return false;
    const common = range.commonAncestorContainer;
    if (common === target) return true;
    if (common.contains && common.contains(target)) return true;
    if (target.contains && target.contains(common)) return true;
    return typeof range.intersectsNode === 'function' && range.intersectsNode(target);
  }

  function trimDomSelection(win, doc, downTarget, upTarget) {
    const sel = win.getSelection && win.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) return false;
    const range = sel.getRangeAt(0);
    if ((downTarget || upTarget) && !isTargetRelated(range, downTarget) && !isTargetRelated(range, upTarget)) return false;
    const next = trimRangeEnd(range, doc);
    if (!next) return false;
    const backwards = isBackwards(sel, range);
    if (typeof sel.setBaseAndExtent === 'function') {
      if (backwards) sel.setBaseAndExtent(next.endNode, next.endOffset, range.startContainer, range.startOffset);
      else sel.setBaseAndExtent(range.startContainer, range.startOffset, next.endNode, next.endOffset);
    } else {
      const r = doc.createRange();
      r.setStart(range.startContainer, range.startOffset);
      r.setEnd(next.endNode, next.endOffset);
      sel.removeAllRanges();
      sel.addRange(r);
    }
    return true;
  }

  function getTargetInput(doc, downTarget, upTarget) {
    const active = doc.activeElement;
    const input = isTextInput(active) ? active : isTextInput(downTarget) ? downTarget : null;
    if (input && ((!downTarget && !upTarget) || downTarget === input || upTarget === input)) return input;
    return null;
  }

  function trimSelection(win, doc, downTarget, upTarget) {
    const input = getTargetInput(doc, downTarget, upTarget);
    if (input) return trimInputSelection(input);
    return trimDomSelection(win, doc, downTarget, upTarget);
  }

  function findDragScope(node) {
    let cur = node && node.nodeType === 1 ? node : node && node.parentNode;
    let editable = null;
    while (cur && cur.nodeType === 1) {
      if (cur.tagName === 'TD' || cur.tagName === 'TH') return cur;
      if (cur.classList && cur.classList.contains('notion-page-content')) return cur;
      if (!editable && cur.getAttribute && cur.getAttribute('contenteditable') === 'true') editable = cur;
      cur = cur.parentNode;
    }
    return editable;
  }

  function caretFromPoint(doc, x, y) {
    let node = null;
    let offset = 0;
    if (typeof doc.caretPositionFromPoint === 'function') {
      const pos = doc.caretPositionFromPoint(x, y);
      if (pos) {
        node = pos.offsetNode;
        offset = pos.offset;
      }
    } else if (typeof doc.caretRangeFromPoint === 'function') {
      const range = doc.caretRangeFromPoint(x, y);
      if (range) {
        node = range.startContainer;
        offset = range.startOffset;
      }
    }
    if (!node) return null;
    if (node.nodeType === 3) return node.data.length > 0 ? { node, offset } : null;
    if (node.nodeType === 1) {
      if (isTextInput(node)) return null;
      if (offset < node.childNodes.length) {
        const l = leftmostText(node.childNodes[offset]);
        if (l && l !== BARRIER) return { node: l, offset: 0 };
      }
      if (offset > 0 && offset - 1 < node.childNodes.length) {
        const r = rightmostText(node.childNodes[offset - 1]);
        if (r && r !== BARRIER) return { node: r, offset: r.data.length };
      }
    }
    return null;
  }

  function setSelectionBounds(sel, doc, anchorNode, anchorOffset, focusNode, focusOffset) {
    if (
      sel.anchorNode === anchorNode &&
      sel.anchorOffset === anchorOffset &&
      sel.focusNode === focusNode &&
      sel.focusOffset === focusOffset
    ) {
      return;
    }
    if (typeof sel.setBaseAndExtent === 'function') {
      sel.setBaseAndExtent(anchorNode, anchorOffset, focusNode, focusOffset);
      return;
    }
    const r = doc.createRange();
    r.setStart(anchorNode, anchorOffset);
    r.setEnd(focusNode, focusOffset);
    sel.removeAllRanges();
    sel.addRange(r);
  }

  function restoreDomAnchor(win, doc, anchor) {
    const sel = win.getSelection && win.getSelection();
    if (!sel || anchor.startNode.isConnected === false || anchor.endNode.isConnected === false) return false;
    setSelectionBounds(sel, doc, anchor.startNode, anchor.startOffset, anchor.endNode, anchor.endOffset);
    return true;
  }

  function restoreInputAnchor(anchor) {
    const el = anchor.el;
    if (!el || el.isConnected === false) return false;
    anchor.lastStart = anchor.start;
    anchor.lastEnd = anchor.end;
    if (el.selectionStart !== anchor.start || el.selectionEnd !== anchor.end || (el.selectionDirection || 'none') !== 'forward') {
      el.setSelectionRange(anchor.start, anchor.end, 'forward');
      return true;
    }
    return false;
  }

  function extendDomWordDrag(win, doc, anchor, x, y) {
    const sel = win.getSelection && win.getSelection();
    if (!sel || anchor.startNode.isConnected === false || anchor.endNode.isConnected === false) return false;
    const pt = caretFromPoint(doc, x, y);
    if (!pt || pt.node.isConnected === false) return false;
    if (anchor.scope && anchor.scope.contains && !anchor.scope.contains(pt.node)) return false;

    let cmp;
    const anchorRange = doc.createRange();
    try {
      anchorRange.setStart(anchor.startNode, anchor.startOffset);
      anchorRange.setEnd(anchor.endNode, anchor.endOffset);
      cmp = anchorRange.comparePoint(pt.node, pt.offset);
    } catch (_) {
      return false;
    }

    if (cmp === 0) {
      setSelectionBounds(sel, doc, anchor.startNode, anchor.startOffset, anchor.endNode, anchor.endOffset);
      return true;
    }
    const bounds = wordBoundsInString(pt.node.data, pt.offset);
    if (cmp > 0) {
      const rawEnd = bounds.isSpace ? bounds.start : bounds.end;
      const r = doc.createRange();
      r.setStart(anchor.startNode, anchor.startOffset);
      r.setEnd(pt.node, rawEnd);
      const trimmed = trimRangeEnd(r, doc);
      const endNode = trimmed ? trimmed.endNode : pt.node;
      const endOffset = trimmed ? trimmed.endOffset : rawEnd;
      if (anchorRange.comparePoint(endNode, endOffset) <= 0 || (!trimmed && r.toString() === anchor.text)) {
        setSelectionBounds(sel, doc, anchor.startNode, anchor.startOffset, anchor.endNode, anchor.endOffset);
      } else {
        setSelectionBounds(sel, doc, anchor.startNode, anchor.startOffset, endNode, endOffset);
      }
      return true;
    }
    setSelectionBounds(sel, doc, anchor.endNode, anchor.endOffset, pt.node, bounds.start);
    return true;
  }

  function syncInputWordDrag(anchor) {
    const el = anchor.el;
    if (!el || el.isConnected === false) return false;
    const s = el.selectionStart;
    const e = el.selectionEnd;
    if (typeof s !== 'number' || typeof e !== 'number') return false;
    if (s === anchor.lastStart && e === anchor.lastEnd) return false;

    let pos;
    if (s === e) pos = s;
    else if (s === anchor.lastStart && e !== anchor.lastEnd) pos = e;
    else if (e === anchor.lastEnd && s !== anchor.lastStart) pos = s;
    else pos = el.selectionDirection === 'backward' ? s : e;

    let ns;
    let ne;
    let dir;
    if (pos >= anchor.start && pos <= anchor.end) {
      ns = anchor.start;
      ne = anchor.end;
      dir = 'forward';
    } else if (pos > anchor.end) {
      const b = wordBoundsInString(el.value, pos);
      ne = b.isSpace ? b.start : b.end;
      while (ne > anchor.end && TRAILING_SPACE.test(el.value[ne - 1])) ne--;
      ns = anchor.start;
      ne = Math.max(ne, anchor.end);
      dir = 'forward';
    } else {
      const b = wordBoundsInString(el.value, pos);
      ns = b.start;
      ne = anchor.end;
      dir = 'backward';
    }

    anchor.lastStart = ns;
    anchor.lastEnd = ne;
    if (ns !== s || ne !== e || dir !== (el.selectionDirection || 'none')) {
      el.setSelectionRange(ns, ne, dir);
      return true;
    }
    return false;
  }

  function attachDoubleClickTrimmer(win, doc, isEnabled) {
    let armed = null;
    let lastDbl = null;
    let applying = false;

    const cancelFrame = (id) => {
      if (id && typeof win.cancelAnimationFrame === 'function') win.cancelAnimationFrame(id);
    };
    const cancelTimer = (id) => {
      if (id && typeof win.clearTimeout === 'function') win.clearTimeout(id);
    };
    const clearArmed = () => {
      if (!armed) return;
      cancelFrame(armed.rafId);
      cancelTimer(armed.timerId);
      cancelFrame(armed.dragRafId);
      armed = null;
    };

    const applyDrag = (state) => {
      if (applying || !isEnabled()) return;
      applying = true;
      try {
        if (state.domAnchor) {
          if (!state.dragging) restoreDomAnchor(win, doc, state.domAnchor);
          else extendDomWordDrag(win, doc, state.domAnchor, state.lastX, state.lastY);
        } else if (state.inputAnchor) {
          if (!state.dragging) restoreInputAnchor(state.inputAnchor);
          else syncInputWordDrag(state.inputAnchor);
        }
      } finally {
        applying = false;
      }
    };

    const flushInitialTrim = (state) => {
      if (armed !== state || state.rafDone) return;
      cancelFrame(state.rafId);
      cancelTimer(state.timerId);
      state.rafId = 0;
      state.timerId = 0;
      state.rafDone = true;
      if (!isEnabled()) return;
      const input = getTargetInput(doc, state.target, state.target);
      if (input) {
        if (trimInputSelection(input)) {
          state.inputAnchor = {
            el: input,
            start: input.selectionStart,
            end: input.selectionEnd,
            lastStart: input.selectionStart,
            lastEnd: input.selectionEnd,
          };
        }
        return;
      }
      if (trimDomSelection(win, doc, state.target, state.target)) {
        const sel = win.getSelection && win.getSelection();
        if (sel && !sel.isCollapsed && sel.rangeCount > 0) {
          const r = sel.getRangeAt(0);
          state.domAnchor = {
            startNode: r.startContainer,
            startOffset: r.startOffset,
            endNode: r.endContainer,
            endOffset: r.endOffset,
            text: r.toString(),
            scope: findDragScope(r.startContainer),
          };
        }
      }
    };

    const onMouseDownCapture = (e) => {
      clearArmed();
      lastDbl = null;
      if (isEnabled() && e.button === 0 && e.detail === 2 && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey) {
        const x = typeof e.clientX === 'number' ? e.clientX : 0;
        const y = typeof e.clientY === 'number' ? e.clientY : 0;
        const state = {
          target: e.target,
          downX: x,
          downY: y,
          lastX: x,
          lastY: y,
          rafId: 0,
          timerId: 0,
          dragRafId: 0,
          rafDone: false,
          moved: false,
          dragging: false,
          domAnchor: null,
          inputAnchor: null,
        };
        armed = state;
        if (typeof win.requestAnimationFrame === 'function') {
          state.rafId = win.requestAnimationFrame(() => flushInitialTrim(state));
        }
        if (typeof win.setTimeout === 'function') {
          state.timerId = win.setTimeout(() => flushInitialTrim(state), 0);
        }
      }
    };
    const onMouseDownBubble = (e) => {
      if (armed && e.defaultPrevented) clearArmed();
    };
    const onMouseMoveCapture = (e) => {
      if (!armed) return;
      if (typeof e.buttons === 'number' && (e.buttons & 1) === 0) {
        clearArmed();
        return;
      }
      if (!isEnabled()) return;
      const state = armed;
      if (!state.rafDone) flushInitialTrim(state);
      if (!state.domAnchor && !state.inputAnchor) return;
      state.moved = true;
      if (typeof e.clientX === 'number') state.lastX = e.clientX;
      if (typeof e.clientY === 'number') state.lastY = e.clientY;
      if (!state.dragging && Math.hypot(state.lastX - state.downX, state.lastY - state.downY) >= DRAG_THRESHOLD) {
        state.dragging = true;
      }
      if (!state.dragRafId && typeof win.requestAnimationFrame === 'function') {
        state.dragRafId = win.requestAnimationFrame(() => {
          if (armed !== state) return;
          state.dragRafId = 0;
          applyDrag(state);
        });
      }
    };
    const onSelectionChange = () => {
      if (!armed || applying) return;
      if (!armed.rafDone) {
        const input = getTargetInput(doc, armed.target, armed.target);
        if (input) {
          if (typeof input.selectionStart === 'number' && input.selectionEnd > input.selectionStart) {
            flushInitialTrim(armed);
          }
          return;
        }
        const sel = win.getSelection && win.getSelection();
        if (sel && !sel.isCollapsed) flushInitialTrim(armed);
        return;
      }
      if (armed.moved && (armed.domAnchor || armed.inputAnchor)) {
        applyDrag(armed);
      }
    };
    const onMouseUpCapture = (e) => {
      if (!armed) return;
      const origin = armed;
      clearArmed();
      if (!isEnabled() || e.button !== 0 || e.shiftKey) return;
      if (origin.moved && (origin.domAnchor || origin.inputAnchor)) applyDrag(origin);
      trimSelection(win, doc, origin.target, e.target);
      lastDbl = origin;
    };
    const onDblClickCapture = (e) => {
      const origin = lastDbl;
      lastDbl = null;
      if (!origin || !isEnabled() || e.defaultPrevented || e.button !== 0 || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return;
      trimSelection(win, doc, origin.target, e.target);
    };
    const onReset = () => {
      clearArmed();
      lastDbl = null;
    };

    doc.addEventListener('mousedown', onMouseDownCapture, true);
    doc.addEventListener('mousedown', onMouseDownBubble, false);
    doc.addEventListener('mousemove', onMouseMoveCapture, true);
    doc.addEventListener('selectionchange', onSelectionChange, true);
    doc.addEventListener('mouseup', onMouseUpCapture, true);
    doc.addEventListener('dblclick', onDblClickCapture, true);
    win.addEventListener('blur', onReset);

    return function detach() {
      clearArmed();
      doc.removeEventListener('mousedown', onMouseDownCapture, true);
      doc.removeEventListener('mousedown', onMouseDownBubble, false);
      doc.removeEventListener('mousemove', onMouseMoveCapture, true);
      doc.removeEventListener('selectionchange', onSelectionChange, true);
      doc.removeEventListener('mouseup', onMouseUpCapture, true);
      doc.removeEventListener('dblclick', onDblClickCapture, true);
      win.removeEventListener('blur', onReset);
    };
  }

  return {
    TRAILING_SPACE,
    wordBoundsInString,
    countTrailingSpaces,
    isTextInput,
    trimInputSelection,
    trimRangeEnd,
    trimDomSelection,
    trimSelection,
    extendDomWordDrag,
    syncInputWordDrag,
    attachDoubleClickTrimmer,
  };
});
