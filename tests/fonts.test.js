'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const F = require('../extension/shared/fonts.js');

const EXT = path.join(__dirname, '..', 'extension');
const slots = (o) => ({ enabled: true, slots: o });

test('buildStack: latin only / cjk only / both / none', () => {
  assert.equal(F.buildStack('serif', { latin: 'Inter', cjk: '' }), `"Inter", ${F.NOTION_STACKS.serif}`);
  assert.equal(F.buildStack('serif', { latin: '', cjk: '思源宋体' }), `"思源宋体", ${F.NOTION_STACKS.serif}`);
  assert.equal(F.buildStack('mono', { latin: 'A', cjk: 'B' }), `"A", "B", ${F.NOTION_STACKS.mono}`);
  assert.equal(F.buildStack('code', { latin: '', cjk: '' }), null);
  assert.equal(F.buildStack('code', { latin: '  ', cjk: '' }), null);
});

test('quoteFamily escapes dangerous input', () => {
  assert.equal(F.quoteFamily('a"b'), '"a\\"b"');
  assert.equal(F.quoteFamily('a\\b'), '"a\\\\b"');
  const nasty = F.quoteFamily('x}</style><script>;\nbody{display:none}');
  assert.ok(!/[}<>\n;]/.test(nasty.slice(1, -1).replace(/\\[0-9a-f]+ /g, '')));
  assert.ok(!nasty.includes('</style>'));
  assert.ok(nasty.startsWith('"') && nasty.endsWith('"'));
  assert.ok(!F.quoteFamily('a\nb').includes('\n'));
});

test('buildCss with hostile names stays inside one declaration', () => {
  const css = F.buildCss(slots({ serif: { latin: 'x"};</style>body{color:red}', cjk: '' } }));
  assert.ok(!css.includes('</style>'));
  assert.equal(css.split('{').length - 1, 1);
  assert.equal(css.split('}').length - 1, 1);
});

test('normalizeSettings tolerates garbage', () => {
  for (const g of [undefined, null, 5, 'x', [], { slots: 7 }, { slots: { serif: 'x', mono: [] } }]) {
    const n = F.normalizeSettings(g);
    assert.equal(n.schemaVersion, 2);
    assert.deepEqual(Object.keys(n.slots), F.SLOT_IDS);
    for (const id of F.SLOT_IDS) assert.deepEqual(n.slots[id], { latin: '', cjk: '', size: null });
  }
  const n = F.normalizeSettings({ enabled: false, extra: 1, slots: { serif: { latin: ' A\u0000\n B ', cjk: 5, x: 1 }, bogus: {} } });
  assert.equal(n.enabled, false);
  assert.equal(n.slots.serif.latin, 'A B');
  assert.equal(n.slots.serif.cjk, '');
  assert.ok(!('bogus' in n.slots) && !('extra' in n));
  assert.equal(F.normalizeSettings({ slots: { code: { latin: 'a'.repeat(500) } } }).slots.code.latin.length, 100);
  assert.equal(F.normalizeSettings({}).enabled, true);
  assert.deepEqual(F.normalizeSettings(F.DEFAULT_SETTINGS), F.DEFAULT_SETTINGS);
});

test('buildCss: disabled, empty, code-only', () => {
  assert.equal(F.buildCss(undefined), '');
  assert.equal(F.buildCss(F.DEFAULT_SETTINGS), '');
  assert.equal(F.buildCss({ enabled: false, slots: { serif: { latin: 'A' } } }), '');
  const css = F.buildCss(slots({ code: { latin: 'Fira Code', cjk: '' } }));
  assert.ok(css.includes('SFMono-Regular') && css.includes('"Fira Code"'));
  assert.ok(!css.includes('Lyon-Text') && !css.includes('iawriter-mono') && !css.includes('Segoe UI Variable'));
});

test('every declaration is !important and selectors use signatures', () => {
  const all = Object.fromEntries(F.SLOT_IDS.map((id) => [id, { latin: 'T' + id, cjk: '' }]));
  const css = F.buildCss(slots(all));
  const decls = css.match(/font-family:[^;]*;/g);
  assert.equal(decls.length, 4);
  for (const d of decls) assert.ok(d.endsWith(' !important;'), d);
  assert.ok(!/Segoe UI"/.test(css.replace(NOTION_STACK_STRIP(), '')));
  for (const [id, sig] of [['serif', 'Lyon-Text'], ['mono', 'iawriter-mono'], ['code', 'SFMono-Regular']]) {
    for (const s of F.SELECTORS[id]) assert.ok(s.includes(`*="${sig}"`), s);
  }
  assert.ok(F.SELECTORS.default.some((s) => s.includes('Segoe UI Variable')));
  for (const sels of Object.values(F.SELECTORS)) for (const s of sels) assert.ok(!/Segoe UI"/.test(s), s);
});

function NOTION_STACK_STRIP() {
  return new RegExp(Object.values(F.NOTION_STACKS).map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'g');
}

test('default slot excludes comic pages', () => {
  for (const s of F.SELECTORS.default) assert.ok(s.includes(':not([style*="Comic Sans MS"])'), s);
});

test('normalizeSize', () => {
  const n = F.normalizeSize;
  assert.equal(n('default', '18'), 18);
  assert.equal(n('default', 18.3), 18.5);
  assert.equal(n('default', 5), 10);
  assert.equal(n('default', 100), 40);
  for (const v of ['abc', null, undefined, '', '  ', NaN, Infinity, {}, []]) assert.equal(n('default', v), null, String(v));
  assert.equal(n('code', 84.6), null);
  assert.equal(n('code', 86.4), 86);
  assert.equal(n('code', 30), 50);
  assert.equal(n('code', 999), 150);
  assert.equal(n('default', 16), null);
  assert.equal(n('default', '16.2'), null);
  assert.equal(n('mono', 16), 16);
  assert.equal(n('code', 85), null);
});

test('v1 settings migrate to v2', () => {
  const v1 = { schemaVersion: 1, enabled: true, slots: { serif: { latin: 'A', cjk: '' } } };
  const n = F.normalizeSettings(v1);
  assert.equal(n.schemaVersion, 2);
  assert.deepEqual(n.slots.serif, { latin: 'A', cjk: '', size: null });
  assert.equal(n.slots.code.size, null);
  assert.equal(F.normalizeSettings({ slots: { mono: { size: '18' } } }).slots.mono.size, 18);
});

const sized = (o) => ({ enabled: true, slots: o });
test('size CSS: exact output for worked examples', () => {
  const d = F.SELECTORS.default[0];
  assert.equal(F.buildCss(sized({ default: { size: 18 } })),
    `${d}[style*="font-size: 16px"] {\n  font-size: 18px !important;\n}\n${d}[style*="font-size: 14px"] {\n  font-size: 15.75px !important;\n}\n${d} .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}`);
  assert.equal(F.buildCss(sized({ serif: { size: 20 } })),
    '.notion-page-content[style*="Lyon-Text"][style*="font-size: 17px"] {\n  font-size: 20px !important;\n}\n' +
    '.notion-page-content[style*="Lyon-Text"][style*="font-size: 15px"] {\n  font-size: 17.65px !important;\n}\n' +
    '.notion-page-content[style*="Lyon-Text"] .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}');
  assert.equal(F.buildCss(sized({ mono: { size: 18 } })),
    '.notion-page-content[style*="iawriter-mono"][style*="font-size: 15px"] {\n  font-size: 18px !important;\n}\n' +
    '.notion-page-content[style*="iawriter-mono"][style*="font-size: 14px"] {\n  font-size: 16.8px !important;\n}\n' +
    '.notion-page-content[style*="iawriter-mono"] .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}');
  assert.equal(F.buildCss(sized({ code: { size: 100 } })),
    '.notion-page-content [style*="SFMono-Regular"] {\n  font-size: 100% !important;\n}');
});

test('size rules: size-only slot has no font rules, notion value emits nothing, disabled is empty', () => {
  const css = F.buildCss(sized({ serif: { size: 20 } }));
  assert.ok(!css.includes('font-family'));
  assert.equal(F.buildCss(sized({ default: { size: 16 }, serif: { size: 17 }, mono: { size: 15 }, code: { size: 85 } })), '');
  assert.equal(F.buildCss({ enabled: false, slots: { default: { size: 20 } } }), '');
  const all = F.buildCss(sized({ default: { latin: 'X', size: 20 }, code: { size: 120 } }));
  assert.ok(all.includes('font-family') && all.includes('font-size'));
  assert.ok(!/Segoe UI"/.test(css));
  for (const r of css.match(/font-size:[^;]*;/g)) assert.ok(r.endsWith(' !important;'));
});

test('v0.1.0-style settings produce the same font rules', () => {
  const v1 = { schemaVersion: 1, enabled: true, slots: { serif: { latin: 'Inter', cjk: '' }, code: { latin: 'Fira', cjk: 'X' } } };
  const css = F.buildCss(v1);
  assert.equal(css,
    `${F.SELECTORS.serif.join(',\n')} {\n  font-family: "Inter", ${F.NOTION_STACKS.serif} !important;\n}\n` +
    `${F.SELECTORS.code.join(',\n')} {\n  font-family: "Fira", "X", ${F.NOTION_STACKS.code} !important;\n}`);
});

test('manifest is sane', () => {
  const m = JSON.parse(fs.readFileSync(path.join(EXT, 'manifest.json'), 'utf8'));
  assert.equal(m.manifest_version, 3);
  assert.equal(m.name, 'Notion Font Helper');
  assert.match(m.version, /^\d+\.\d+\.\d+$/);
  const files = [
    ...Object.values(m.icons), ...Object.values(m.action.default_icon), m.action.default_popup,
    ...m.content_scripts.flatMap((c) => c.js),
  ];
  for (const f of files) assert.ok(fs.existsSync(path.join(EXT, f)), `missing ${f}`);
  const html = fs.readFileSync(path.join(EXT, m.action.default_popup), 'utf8');
  assert.ok(!/<script(?![^>]*\bsrc=)[^>]*>/i.test(html), 'inline script');
  for (const src of html.matchAll(/<script[^>]*\bsrc="([^"]+)"/g)) {
    assert.ok(fs.existsSync(path.join(EXT, 'settings', src[1])), `missing ${src[1]}`);
    assert.ok(!/^https?:/.test(src[1]));
  }
  assert.ok(!/\son[a-z]+=/i.test(html));
});
