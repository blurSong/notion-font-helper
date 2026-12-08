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

  const DEFAULT_SETTINGS = {
    schemaVersion: 1,
    enabled: true,
    slots: {
      default: { latin: '', cjk: '' },
      serif: { latin: '', cjk: '' },
      mono: { latin: '', cjk: '' },
      code: { latin: '', cjk: '' },
    },
  };

  const CONTROL_CHARS = /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g;

  function cleanName(v) {
    if (typeof v !== 'string') return '';
    return v.replace(CONTROL_CHARS, '').trim().slice(0, MAX_LEN).trim();
  }

  function normalizeSettings(raw) {
    const src = raw && typeof raw === 'object' ? raw : {};
    const slots = src.slots && typeof src.slots === 'object' ? src.slots : {};
    const out = { schemaVersion: 1, enabled: src.enabled !== false, slots: {} };
    for (const id of SLOT_IDS) {
      const s = slots[id] && typeof slots[id] === 'object' ? slots[id] : {};
      out.slots[id] = { latin: cleanName(s.latin), cjk: cleanName(s.cjk) };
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

  function buildCss(settings) {
    const s = normalizeSettings(settings);
    if (!s.enabled) return '';
    const rules = [];
    for (const id of SLOT_IDS) {
      const stack = buildStack(id, s.slots[id]);
      if (stack) rules.push(`${SELECTORS[id].join(',\n')} {\n  font-family: ${stack} !important;\n}`);
    }
    return rules.join('\n');
  }

  return { NOTION_STACKS, SLOT_IDS, SELECTORS, DEFAULT_SETTINGS, normalizeSettings, quoteFamily, buildStack, buildCss };
});
