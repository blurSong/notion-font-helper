(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.NFH = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Fallback stacks Notion uses for zh-CN.
  const NOTION_STACKS = {
    default: 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI Variable Display", "Segoe UI", Helvetica, "PingFang SC", "Microsoft YaHei", Helvetica, "Apple Color Emoji", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol"',
    serif: 'Lyon-Text, Georgia, "Songti SC", "SimSun", "Noto Serif SC", serif',
    mono: 'iawriter-mono, Nitti, Menlo, Courier, monospace',
    code: '"SFMono-Regular", Menlo, Consolas, "PT Mono", "Liberation Mono", Courier, monospace',
  };

  const SLOT_IDS = ['default', 'serif', 'mono', 'code'];
  const MAX_LEN = 100;

  // Selectors per slot. They rely on Notion's React inline styles, which carry the
  // page-font stack (never a bare "Segoe UI": the emoji stack contains "Segoe UI Emoji"):
  //  - .notion-page-content has an inline font-family only for serif/mono pages;
  //  - page title (.notion-page-block parent of h1) and headings carry the page-font stack in every style;
  //  - code elements carry the githubMono stack ("SFMono-Regular").
  const PAGE = '.notion-page-content';
  const bySignature = (sig) => [
    `${PAGE}[style*="${sig}"]`,
    `${PAGE} [style*="${sig}"]`,
    `.notion-page-block[style*="${sig}"]`,
  ];
  // The comic stack also contains "Segoe UI Variable", so comic pages are excluded explicitly.
  const DEFAULT_PAGE = `${PAGE}:not([style*="Lyon-Text"]):not([style*="iawriter-mono"]):not([style*="Comic Sans MS"])`;
  const SELECTORS = {
    default: [
      DEFAULT_PAGE,
      `${DEFAULT_PAGE} :is(h1,h2,h3,h4,h5,h6)[style*="Segoe UI Variable"]`,
      '.notion-page-block[style*="Segoe UI Variable"]:not([style*="Comic Sans MS"]):has(> h1)',
    ],
    serif: bySignature('Lyon-Text'),
    mono: bySignature('iawriter-mono'),
    code: [`${PAGE} [style*="SFMono-Regular"]`],
  };

  // Notion sets font-size inline in px on .notion-page-content (16/14 default, 17/15 serif, 15/14 mono;
  // second value = "small text"). Headings, inline code and code blocks are em/% relative to it, so
  // overriding the container scales them like Notion's own style switch. The page title is fixed-size.
  // Simple-table cell text has its own inline px size that is always container - 2px.
  const SIZE_SPEC = {
    default: { unit: 'px', notion: 16, notionSmall: 14, min: 10, max: 40, step: 0.5 },
    serif: { unit: 'px', notion: 17, notionSmall: 15, min: 10, max: 40, step: 0.5 },
    mono: { unit: 'px', notion: 15, notionSmall: 14, min: 10, max: 40, step: 0.5 },
    code: { unit: '%', notion: 85, min: 50, max: 150, step: 1 },
  };
  const SIZE_CONTAINERS = {
    default: DEFAULT_PAGE,
    serif: `${PAGE}[style*="Lyon-Text"]`,
    mono: `${PAGE}[style*="iawriter-mono"]`,
  };

  const emptySlot = () => ({ latin: '', cjk: '', size: null });
  const DEFAULT_SETTINGS = {
    schemaVersion: 2,
    enabled: true,
    slots: { default: emptySlot(), serif: emptySlot(), mono: emptySlot(), code: emptySlot() },
  };

  const CONTROL_CHARS = /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g;

  function cleanName(v) {
    if (typeof v !== 'string') return '';
    return v.replace(CONTROL_CHARS, '').trim().slice(0, MAX_LEN).trim();
  }

  function normalizeSize(slotId, v) {
    const spec = SIZE_SPEC[slotId];
    if (!spec || v === null || v === undefined || (typeof v === 'string' && !v.trim())) return null;
    if (typeof v !== 'number' && typeof v !== 'string') return null;
    const n = Number(v);
    if (!Number.isFinite(n)) return null;
    const clamped = Math.min(spec.max, Math.max(spec.min, n));
    const v2 = Math.round(clamped / spec.step) * spec.step;
    return v2 === spec.notion ? null : v2;
  }

  function normalizeSettings(raw) {
    const src = raw && typeof raw === 'object' ? raw : {};
    const slots = src.slots && typeof src.slots === 'object' ? src.slots : {};
    const out = { schemaVersion: 2, enabled: src.enabled !== false, slots: {} };
    for (const id of SLOT_IDS) {
      const s = slots[id] && typeof slots[id] === 'object' ? slots[id] : {};
      out.slots[id] = { latin: cleanName(s.latin), cjk: cleanName(s.cjk), size: normalizeSize(id, s.size) };
    }
    return out;
  }

  // Escapes for a CSS string token; `<` and `>` are hex-escaped so the result can never close a <style>.
  function quoteFamily(name) {
    const s = String(name).replace(CONTROL_CHARS, ' ');
    let out = '';
    for (const ch of s) {
      if (ch === '\\' || ch === '"') out += '\\' + ch;
      else if (ch === '<' || ch === '>' || ch === '{' || ch === '}' || ch === ';') out += '\\' + ch.codePointAt(0).toString(16) + ' ';
      else out += ch;
    }
    return `"${out}"`;
  }

  function buildStack(slotId, slot) {
    const parts = [];
    for (const k of ['latin', 'cjk']) {
      const n = slot && cleanName(slot[k]);
      if (n) parts.push(quoteFamily(n));
    }
    if (!parts.length) return null;
    parts.push(NOTION_STACKS[slotId]);
    return parts.join(', ');
  }

  const fmt = (n) => String(Math.round(n * 100) / 100);

  function buildSizeRules(slotId, size) {
    const spec = SIZE_SPEC[slotId];
    if (size === null || size === spec.notion) return [];
    if (slotId === 'code') return [`${SELECTORS.code.join(',\n')} {\n  font-size: ${fmt(size)}% !important;\n}`];
    const c = SIZE_CONTAINERS[slotId];
    const small = (size * spec.notionSmall) / spec.notion;
    return [
      `${c}[style*="font-size: ${spec.notion}px"] {\n  font-size: ${fmt(size)}px !important;\n}`,
      `${c}[style*="font-size: ${spec.notionSmall}px"] {\n  font-size: ${fmt(small)}px !important;\n}`,
      `${c} .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}`,
    ];
  }

  function buildCss(settings) {
    const s = normalizeSettings(settings);
    if (!s.enabled) return '';
    const rules = [];
    for (const id of SLOT_IDS) {
      const stack = buildStack(id, s.slots[id]);
      if (stack) rules.push(`${SELECTORS[id].join(',\n')} {\n  font-family: ${stack} !important;\n}`);
    }
    for (const id of SLOT_IDS) rules.push(...buildSizeRules(id, s.slots[id].size));
    return rules.join('\n');
  }

  return { NOTION_STACKS, SLOT_IDS, SELECTORS, SIZE_SPEC, SIZE_CONTAINERS, DEFAULT_SETTINGS, normalizeSize, normalizeSettings, quoteFamily, buildStack, buildCss };
});
