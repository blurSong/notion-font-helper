(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.NFH = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Notion's page-font stacks (module 699422 of Notion web 23.13): a base table for every locale plus
  // per-locale overrides for ja-JP, ko-KR, zh-CN and zh-TW. Copied verbatim, quirks included.
  const BASE_SANS = 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI Variable Display", "Segoe UI", Helvetica, "Apple Color Emoji", "Noto Sans Arabic", "Noto Sans Hebrew", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol"';
  const BASE_STACKS = {
    sans: BASE_SANS,
    serif: 'Lyon-Text, Georgia, ui-serif, serif',
    mono: 'iawriter-mono, Nitti, Menlo, Courier, monospace',
    githubMono: '"SFMono-Regular", Menlo, Consolas, "PT Mono", "Liberation Mono", Courier, monospace',
  };
  const LOCALE_STACKS = {
    'ja-JP': {
      sans: 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI Variable Display", "Segoe UI", Helvetica, "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Hiragino Sans GB", "\u30e1\u30a4\u30ea\u30aa", Meiryo, "Apple Color Emoji", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol"',
      serif: 'Lyon-Text, Georgia, YuMincho, "Yu Mincho", "Hiragino Mincho ProN", "Hiragino Mincho Pro", serif',
    },
    'ko-KR': {
      serif: 'Lyon-Text, Georgia,"Nanum Myeongjo", NanumMyeongjo, Batang, "Hiragino Mincho ProN", "Hiragino Mincho Pro", serif',
    },
    'zh-CN': {
      sans: 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI Variable Display", "Segoe UI", Helvetica, "PingFang SC", "Microsoft YaHei", Helvetica, "Apple Color Emoji", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol"',
      serif: 'Lyon-Text, Georgia, "Songti SC", "SimSun", "Noto Serif SC", serif',
    },
    'zh-TW': {
      sans: 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI Variable Display", "Segoe UI", Helvetica, "PingFang TC", "Microsoft Jhenghei", Helvetica, "Apple Color Emoji", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol"',
      serif: 'Lyon-Text, Georgia, "Songti TC", PMingLiU, "Noto Serif TC", serif',
    },
  };
  // Used when the locale is unknown (not yet detected), so behaviour matches the zh-CN-only releases.
  const DEFAULT_LOCALE = 'zh-CN';

  // Our slots -> Notion's font roles: default=sans, serif, mono, code=githubMono.
  function notionStacks(locale) {
    const m = { ...BASE_STACKS, ...LOCALE_STACKS[locale == null ? DEFAULT_LOCALE : locale] };
    return { default: m.sans, serif: m.serif, mono: m.mono, code: m.githubMono };
  }
  const NOTION_STACKS = notionStacks(DEFAULT_LOCALE);

  // Notion writes the first two letters of its locale to <html lang>; zh-CN and zh-TW both give "zh",
  // so the variant comes from Notion's own inline font stacks on the page ('TC' / 'SC' / null).
  function resolveLocale(lang, variant, previous) {
    const l = String(lang || '').toLowerCase().slice(0, 2);
    if (!l) return previous || null;
    if (l === 'zh') {
      if (variant === 'TC') return 'zh-TW';
      if (variant === 'SC') return 'zh-CN';
      return previous === 'zh-TW' || previous === 'zh-CN' ? previous : 'zh-CN';
    }
    return { ja: 'ja-JP', ko: 'ko-KR' }[l] || l;
  }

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
    inlineCodeFont: [`${PAGE} span[style*="SFMono-Regular"]:not(.notion-code-block *)`],
    inlineCodeColor: [`${PAGE} span[style*="SFMono-Regular"][style*="--c-redTexSec"]:not([style*="fill:"])`],
    inlineCodeBackground: [`${PAGE} span[style*="SFMono-Regular"][style*="--ca-bacIntTra"]`],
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
  // Small-text pages use a fixed ratio of the chosen size (integer px), not Notion's per-style ratios.
  const SMALL_RATIO = 0.875;
  const SIZE_CONTAINERS = {
    default: DEFAULT_PAGE,
    serif: `${PAGE}[style*="Lyon-Text"]`,
    mono: `${PAGE}[style*="iawriter-mono"]`,
  };

  const emptySlot = () => ({ latin: '', cjk: '', size: null });
  const DEFAULT_TYPOGRAPHY = { cjkPunctuation: false, cjkLighterWeights: true, inlineCodeMono: false };

  // Notion's own palette (research/web/77281-f6c7fffcc9c9d5a0.css): text colors are theme-independent, backgrounds differ.
  const PALETTE = [
    { id: 'gray', abbr: 'gra', text: '#7d7a75', bgLight: '#2a1c0012', bgDark: '#ffffeb1a' },
    { id: 'brown', abbr: 'bro', text: '#9f765a', bgLight: '#8b2e0016', bgDark: '#ffb18131' },
    { id: 'orange', abbr: 'ora', text: '#d27b2d', bgLight: '#e0650121', bgDark: '#ff934b47' },
    { id: 'yellow', abbr: 'yel', text: '#cb9434', bgLight: '#d3a80023', bgDark: '#ffcd4b3d' },
    { id: 'green', abbr: 'gre', text: '#50946e', bgLight: '#00642d17', bgDark: '#6cffac28' },
    { id: 'blue', abbr: 'blu', text: '#387dc9', bgLight: '#007cd718', bgDark: '#439bff3d' },
    { id: 'purple', abbr: 'pur', text: '#9a6bb4', bgLight: '#6600b214', bgDark: '#c87dff33' },
    { id: 'pink', abbr: 'pin', text: '#c14c8a', bgLight: '#c5005d16', bgDark: '#ff67b13b' },
    { id: 'red', abbr: 'red', text: '#cf5148', bgLight: '#df160018', bgDark: '#ff685c3d' },
  ];
  // Notion's inline-code defaults: red text on a light-gray chip. Red text is Notion's default look, offered so it can be restored explicitly.
  const INLINE_CODE_DEFAULTS = { text: '#cf5148', bgLight: '#211b170d', bgDark: '#ffffff0e' };
  const INLINE_COLOR_IDS = ['default', 'inherit', ...PALETTE.map((c) => c.id)];
  const INLINE_BG_IDS = ['default', 'none', ...PALETTE.map((c) => c.id)];
  const DEFAULT_INLINE_CODE = { color: 'default', background: 'default' };
  const DEFAULT_EDITING = { trimDoubleClickSpace: false };
  const DEFAULT_SETTINGS = {
    schemaVersion: 5,
    enabled: true,
    slots: { default: emptySlot(), serif: emptySlot(), mono: emptySlot(), code: emptySlot() },
    typography: { ...DEFAULT_TYPOGRAPHY },
    inlineCode: { ...DEFAULT_INLINE_CODE },
    editing: { ...DEFAULT_EDITING },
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
    const out = { schemaVersion: 5, enabled: src.enabled !== false, slots: {}, typography: {}, inlineCode: {}, editing: {} };
    for (const id of SLOT_IDS) {
      const s = slots[id] && typeof slots[id] === 'object' ? slots[id] : {};
      out.slots[id] = { latin: cleanName(s.latin), cjk: cleanName(s.cjk), size: normalizeSize(id, s.size) };
    }
    const t = src.typography && typeof src.typography === 'object' ? src.typography : {};
    for (const k of Object.keys(DEFAULT_TYPOGRAPHY)) out.typography[k] = typeof t[k] === 'boolean' ? t[k] : DEFAULT_TYPOGRAPHY[k];
    const ic = src.inlineCode && typeof src.inlineCode === 'object' ? src.inlineCode : {};
    out.inlineCode.color = INLINE_COLOR_IDS.includes(ic.color) ? ic.color : 'default';
    out.inlineCode.background = INLINE_BG_IDS.includes(ic.background) ? ic.background : 'default';
    const ed = src.editing && typeof src.editing === 'object' ? src.editing : {};
    for (const k of Object.keys(DEFAULT_EDITING)) out.editing[k] = typeof ed[k] === 'boolean' ? ed[k] : DEFAULT_EDITING[k];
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

  function buildStack(slotId, slot, locale) {
    const parts = [];
    for (const k of ['latin', 'cjk']) {
      const n = slot && cleanName(slot[k]);
      if (n) parts.push(quoteFamily(n));
    }
    if (!parts.length) return null;
    parts.push(notionStacks(locale)[slotId]);
    return parts.join(', ');
  }


  // Typography rules. Both are built from standard @font-face + local() over the faces queryLocalFonts() reports,
  // so no DOM changes are needed.
  //  - Ambiguous-width punctuation (East Asian Width "A": " " ' ' - ... middle dot) is drawn by the CJK font
  //    through a unicode-range-limited synthetic family placed before the latin font (like Vim's ambiwidth=double).
  //  - When the CJK font lacks a requested weight, the next lighter face is used, except that bold requests (>= 600)
  //    never map below 500: the face weight range is capped at 599 there and the browser falls back to heavier/synthetic bold.
  const PUNCT_RANGE = 'U+B7, U+2014, U+2018-2019, U+201C-201D, U+2026';
  const WEIGHT_WORDS = [
    ['extralight', 200], ['ultralight', 200], ['extrabold', 800], ['ultrabold', 800], ['semibold', 600], ['demibold', 600],
    ['thin', 100], ['hairline', 100], ['light', 300], ['medium', 500], ['bold', 700], ['black', 900], ['heavy', 900],
  ];
  const ABNORMAL_WIDTH = /condensed|narrow|compressed|expanded|extended|wide/;

  function parseStyle(style) {
    const t = String(style || '').toLowerCase().replace(/[\s_-]+/g, '');
    const hit = WEIGHT_WORDS.find(([w]) => t.includes(w));
    return { weight: hit ? hit[1] : 400, italic: /italic|oblique/.test(t), normalWidth: !ABNORMAL_WIDTH.test(t) };
  }

  function weightRanges(weights, lighter) {
    return weights.map((w, i) => {
      if (!lighter) return [w, w];
      const lo = i === 0 ? 1 : w;
      let hi = i === weights.length - 1 ? 1000 : weights[i + 1] - 1;
      if (w < 500 && hi >= 600) hi = 599;
      return [lo, hi];
    });
  }

  function findFaces(faces, family) {
    if (!faces || typeof faces !== 'object' || !family) return null;
    const key = Object.keys(faces).find((k) => k.toLowerCase() === family.toLowerCase());
    return key && Array.isArray(faces[key]) ? faces[key] : null;
  }

  // @font-face rules for one synthetic family built from the family's faces (normal width only).
  function faceRules(synthName, rows, lighter, range) {
    const groups = { false: new Map(), true: new Map() };
    for (const row of rows) {
      if (!Array.isArray(row)) continue;
      const [full, ps, style] = row;
      const p = parseStyle(style);
      if (!p.normalWidth || !(full || ps) || groups[p.italic].has(p.weight)) continue;
      groups[p.italic].set(p.weight, [full, ps]);
    }
    const rules = [];
    for (const italic of [false, true]) {
      const weights = [...groups[italic].keys()].sort((a, b) => a - b);
      const ranges = weightRanges(weights, lighter);
      weights.forEach((w, i) => {
        const src = groups[italic].get(w).filter(Boolean).map((n) => `local(${quoteFamily(n)})`).join(', ');
        const [lo, hi] = ranges[i];
        rules.push(`@font-face {\n  font-family: ${quoteFamily(synthName)};\n  src: ${src};\n  font-weight: ${lo === hi ? lo : `${lo} ${hi}`};\n  font-style: ${italic ? 'italic' : 'normal'};${range ? `\n  unicode-range: ${range};` : ''}\n}`);
      });
    }
    return rules;
  }

  function buildStacks(settings, faces, locale) {
    const s = normalizeSettings(settings);
    const fallback = notionStacks(locale);
    const t = s.typography;
    const face = [];
    const stacks = {};
    for (const id of SLOT_IDS) {
      const slot = s.slots[id];
      const parts = [];
      if (!slot.latin && !slot.cjk) {
        stacks[id] = null;
        continue;
      }
      const rows = slot.cjk ? findFaces(faces, slot.cjk) : null;
      const punct = !!(rows && t.cjkPunctuation && slot.latin);
      const lighter = !!(rows && t.cjkLighterWeights);
      const punctRules = punct ? faceRules(`NFH Punct ${id}`, rows, t.cjkLighterWeights, PUNCT_RANGE) : [];
      const cjkRules = lighter ? faceRules(`NFH CJK ${id}`, rows, true, '') : [];
      if (punctRules.length) {
        face.push(...punctRules);
        parts.push(quoteFamily(`NFH Punct ${id}`));
      }
      if (slot.latin) parts.push(quoteFamily(slot.latin));
      if (cjkRules.length) {
        face.push(...cjkRules);
        parts.push(quoteFamily(`NFH CJK ${id}`));
      }
      if (slot.cjk) parts.push(quoteFamily(slot.cjk));
      parts.push(fallback[id]);
      stacks[id] = parts.join(', ');
    }
    return { fontFaceCss: face.join('\n'), stacks };
  }

  const fmt = (n) => String(Math.round(n * 100) / 100);

  function buildSizeRules(slotId, size) {
    const spec = SIZE_SPEC[slotId];
    if (size === null || size === spec.notion) return [];
    if (slotId === 'code') return [`${SELECTORS.code.join(',\n')} {\n  font-size: ${fmt(size)}% !important;\n}`];
    const c = SIZE_CONTAINERS[slotId];
    const small = Math.round(size * SMALL_RATIO);
    return [
      `${c}[style*="font-size: ${spec.notion}px"] {\n  font-size: ${fmt(size)}px !important;\n}`,
      `${c}[style*="font-size: ${spec.notionSmall}px"] {\n  font-size: ${fmt(small)}px !important;\n}`,
      `${c} .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}`,
    ];
  }

  function buildInlineCodeRules(ic) {
    const rules = [];
    const rule = (key, body) => rules.push(`${SELECTORS[key].join(',\n')} {\n${body.map((d) => `  ${d} !important;`).join('\n')}\n}`);
    if (ic.color === 'inherit') rule('inlineCodeColor', ['color: inherit']);
    else if (ic.color !== 'default') {
      const c = PALETTE.find((x) => x.id === ic.color);
      rule('inlineCodeColor', [`color: var(--c-${c.abbr}TexSec, ${c.text})`]);
    }
    if (ic.background === 'none') rule('inlineCodeBackground', ['background: none', 'padding-left: 0.25em', 'padding-right: 0.25em']);
    else if (ic.background !== 'default') {
      const c = PALETTE.find((x) => x.id === ic.background);
      rule('inlineCodeBackground', [`background: var(--ca-${c.abbr}BacSecTra, ${c.bgLight})`]);
    }
    return rules;
  }

  function buildCss(settings, faces, locale) {
    const s = normalizeSettings(settings);
    if (!s.enabled) return '';
    const built = buildStacks(s, faces, locale);
    const rules = built.fontFaceCss ? [built.fontFaceCss] : [];
    for (const id of SLOT_IDS) {
      const stack = built.stacks[id];
      if (stack) rules.push(`${SELECTORS[id].join(',\n')} {\n  font-family: ${stack} !important;\n}`);
    }
    if (s.typography.inlineCodeMono) {
      const monoStack = built.stacks.mono || notionStacks(locale).mono;
      rules.push(`${SELECTORS.inlineCodeFont.join(',\n')} {\n  font-family: ${monoStack} !important;\n}`);
    }
    for (const id of SLOT_IDS) rules.push(...buildSizeRules(id, s.slots[id].size));
    rules.push(...buildInlineCodeRules(s.inlineCode));
    return rules.join('\n');
  }

  return { NOTION_STACKS, DEFAULT_LOCALE, notionStacks, resolveLocale, SLOT_IDS, SELECTORS, SIZE_SPEC, SMALL_RATIO, SIZE_CONTAINERS, DEFAULT_SETTINGS, DEFAULT_TYPOGRAPHY, DEFAULT_INLINE_CODE, DEFAULT_EDITING, PALETTE, INLINE_CODE_DEFAULTS, INLINE_COLOR_IDS, INLINE_BG_IDS, PUNCT_RANGE, normalizeSize, normalizeSettings, quoteFamily, buildStack, buildStacks, parseStyle, weightRanges, buildCss };
});
