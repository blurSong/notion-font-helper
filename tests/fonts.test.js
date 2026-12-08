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
    assert.equal(n.schemaVersion, 1);
    assert.deepEqual(Object.keys(n.slots), F.SLOT_IDS);
    for (const id of F.SLOT_IDS) assert.deepEqual(n.slots[id], { latin: '', cjk: '' });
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
