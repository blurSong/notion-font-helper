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
    assert.equal(n.schemaVersion, 5);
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

test('v1 settings migrate to the current schema', () => {
  const v1 = { schemaVersion: 1, enabled: true, slots: { serif: { latin: 'A', cjk: '' } } };
  const n = F.normalizeSettings(v1);
  assert.equal(n.schemaVersion, 5);
  assert.deepEqual(n.slots.serif, { latin: 'A', cjk: '', size: null });
  assert.equal(n.slots.code.size, null);
  assert.equal(F.normalizeSettings({ slots: { mono: { size: '18' } } }).slots.mono.size, 18);
});

const sized = (o) => ({ enabled: true, slots: o });
test('size CSS: exact output for worked examples', () => {
  const d = F.SELECTORS.default[0];
  assert.equal(F.buildCss(sized({ default: { size: 18 } })),
    `${d}[style*="font-size: 16px"] {\n  font-size: 18px !important;\n}\n${d}[style*="font-size: 14px"] {\n  font-size: 16px !important;\n}\n${d} .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}`);
  assert.equal(F.buildCss(sized({ serif: { size: 20 } })),
    '.notion-page-content[style*="Lyon-Text"][style*="font-size: 17px"] {\n  font-size: 20px !important;\n}\n' +
    '.notion-page-content[style*="Lyon-Text"][style*="font-size: 15px"] {\n  font-size: 18px !important;\n}\n' +
    '.notion-page-content[style*="Lyon-Text"] .notion-table-cell-text {\n  font-size: calc(1em - 2px) !important;\n}');
  assert.equal(F.buildCss(sized({ mono: { size: 18 } })),
    '.notion-page-content[style*="iawriter-mono"][style*="font-size: 15px"] {\n  font-size: 18px !important;\n}\n' +
    '.notion-page-content[style*="iawriter-mono"][style*="font-size: 14px"] {\n  font-size: 16px !important;\n}\n' +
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

const fam = (weights) => weights.map((w) => [`F ${w}`, `F-${w}`, { 100: 'Thin', 200: 'ExtraLight', 300: 'Light', 400: 'Regular', 500: 'Medium', 600: 'SemiBold', 700: 'Bold', 800: 'ExtraBold', 900: 'Black' }[w]]);
const ranges = (ws) => F.weightRanges(ws, true).map((r) => r.join('-'));

test('parseStyle', () => {
  const p = F.parseStyle;
  assert.deepEqual(p('Regular'), { weight: 400, italic: false, normalWidth: true });
  assert.equal(p('').weight, 400);
  assert.equal(p('Hairline').weight, 100);
  assert.equal(p('Extra Light').weight, 200);
  assert.equal(p('UltraLight').weight, 200);
  assert.equal(p('Light').weight, 300);
  assert.equal(p('Book').weight, 400);
  assert.equal(p('MEDIUM').weight, 500);
  assert.equal(p('Semi-Bold').weight, 600);
  assert.equal(p('DemiBold').weight, 600);
  assert.equal(p('Bold').weight, 700);
  assert.equal(p('ExtraBold').weight, 800);
  assert.equal(p('Heavy').weight, 900);
  assert.equal(p('Black Italic').weight, 900);
  assert.equal(p('Mystery').weight, 400);
  assert.equal(p('Bold Italic').italic, true);
  assert.equal(p('Light Oblique').italic, true);
  for (const w of ['Condensed', 'SemiCondensed Bold', 'Narrow', 'Compressed', 'Expanded', 'Extended', 'Wide']) assert.equal(p(w).normalWidth, false, w);
});

test('weight range tables', () => {
  assert.deepEqual(ranges([100, 300, 400, 500, 700, 900]), ['1-299', '300-399', '400-499', '500-699', '700-899', '900-1000']);
  assert.deepEqual(ranges([300, 400, 700]), ['1-399', '400-599', '700-1000']);
  assert.deepEqual(ranges([400]), ['1-599']);
  assert.deepEqual(ranges([200, 300, 400, 500, 600, 700, 900]), ['1-299', '300-399', '400-499', '500-599', '600-699', '700-899', '900-1000']);
  assert.deepEqual(ranges([300, 400, 500]), ['1-399', '400-499', '500-1000']);
  assert.deepEqual(F.weightRanges([300, 400, 700], false), [[300, 300], [400, 400], [700, 700]]);
});

const cfg = (slot, typography) => ({ enabled: true, slots: { default: slot }, typography });
const T = (a, b) => ({ cjkPunctuation: a, cjkLighterWeights: b });

test('exact @font-face output for a small fixture', () => {
  const faces = { Han: [['Han Light', 'Han-Light', 'Light'], ['Han Regular', 'Han-Regular', 'Regular'], ['Han Bold', 'Han-Bold', 'Bold'], ['Han Bold Italic', 'Han-BoldItalic', 'Bold Italic'], ['Han Condensed', 'Han-Cond', 'Condensed']] };
  const out = F.buildStacks(cfg({ latin: 'Lat', cjk: 'Han' }, T(true, true)), faces);
  const rule = (name, fw, st, src, range) => `@font-face {\n  font-family: "${name}";\n  src: ${src};\n  font-weight: ${fw};\n  font-style: ${st};${range ? `\n  unicode-range: ${range};` : ''}\n}`;
  const R = 'U+B7, U+2014, U+2018-2019, U+201C-201D, U+2026';
  const faceList = [['1 399', 'normal', 'local("Han Light"), local("Han-Light")'], ['400 599', 'normal', 'local("Han Regular"), local("Han-Regular")'],
    ['700 1000', 'normal', 'local("Han Bold"), local("Han-Bold")'], ['1 1000', 'italic', 'local("Han Bold Italic"), local("Han-BoldItalic")']];
  const expected = [
    ...faceList.map(([fw, st, src]) => rule('NFH Punct default', fw, st, src, R)),
    ...faceList.map(([fw, st, src]) => rule('NFH CJK default', fw, st, src, '')),
  ].join('\n');
  assert.equal(out.fontFaceCss, expected);
  assert.equal(F.PUNCT_RANGE, R);
});

test('stack order and which synthetic families exist', () => {
  const faces = { Han: fam([400, 700]) };
  const stack = (settings) => F.buildStacks(settings, faces).stacks.default;
  const base = F.NOTION_STACKS.default;
  assert.equal(stack(cfg({ latin: 'Lat', cjk: 'Han' }, T(true, true))), `"NFH Punct default", "Lat", "NFH CJK default", "Han", ${base}`);
  assert.equal(stack(cfg({ latin: 'Lat', cjk: 'Han' }, T(false, true))), `"Lat", "NFH CJK default", "Han", ${base}`);
  assert.equal(stack(cfg({ latin: 'Lat', cjk: 'Han' }, T(true, false))), `"NFH Punct default", "Lat", "Han", ${base}`);
  assert.equal(stack(cfg({ latin: 'Lat', cjk: 'Han' }, T(false, false))), `"Lat", "Han", ${base}`);
  assert.equal(stack(cfg({ latin: '', cjk: 'Han' }, T(true, true))), `"NFH CJK default", "Han", ${base}`);
  assert.equal(stack(cfg({ latin: 'Lat', cjk: '' }, T(true, true))), `"Lat", ${base}`);
  assert.equal(stack(cfg({ latin: '', cjk: '' }, T(true, true))), null);
  const off = F.buildStacks(cfg({ latin: 'Lat', cjk: 'Han' }, T(true, false)), faces).fontFaceCss;
  assert.ok(off.includes('font-weight: 400;') && off.includes('font-weight: 700;') && !off.includes('NFH CJK'));
  assert.ok(F.buildStacks(cfg({ latin: 'Lat', cjk: 'han' }, T(true, true)), faces).fontFaceCss.includes('NFH Punct default'));
  assert.ok(!F.buildStacks(cfg({ latin: 'Lat', cjk: 'Han' }, T(false, true)), faces).fontFaceCss.includes('unicode-range'));
});

test('width variants skipped, duplicates deduped, italic grouped', () => {
  const faces = { Han: [['A', 'a', 'Regular'], ['A2', 'a2', 'Regular'], ['C', 'c', 'Condensed Bold'], ['I', 'i', 'Italic']] };
  const css = F.buildStacks(cfg({ latin: 'L', cjk: 'Han' }, T(false, true)), faces).fontFaceCss;
  assert.equal(css.match(/@font-face/g).length, 2);
  assert.ok(css.includes('local("A")') && !css.includes('A2') && !css.includes('"C"'));
  assert.ok(css.includes('font-weight: 1 599;\n  font-style: normal') && css.includes('font-weight: 1 599;\n  font-style: italic'));
});

test('hostile face names stay inside local()', () => {
  const faces = { Han: [['x"); } body{color:red} /*</style>', 'ps}{', 'Regular']] };
  const css = F.buildStacks(cfg({ latin: 'L', cjk: 'Han' }, T(false, true)), faces).fontFaceCss;
  assert.ok(!css.includes('</style>'));
  assert.equal(css.split('{').length - 1, 1);
  assert.equal(css.split('}').length - 1, 1);
});

test('no faces -> identical to the v0.3.2 output', () => {
  const s = { enabled: true, slots: { default: { latin: 'Lat', cjk: 'Han', size: 18 }, code: { latin: 'Mono', cjk: '', size: 100 } } };
  const old = F.buildCss(s);
  assert.equal(F.buildCss(s, undefined), old);
  assert.equal(F.buildCss(s, {}), old);
  assert.equal(F.buildCss(s, { Other: fam([400]) }), old);
  assert.ok(old.includes(`"Lat", "Han", ${F.NOTION_STACKS.default} !important`) && !old.includes('@font-face'));
  assert.equal(F.buildCss({ ...s, enabled: false }, { Han: fam([400]) }), '');
  assert.ok(F.buildCss(s, { Han: fam([400]) }).startsWith('@font-face'));
});

test('typography normalization (v1/v2/v3)', () => {
  const n = F.normalizeSettings;
  assert.deepEqual(n({ schemaVersion: 2, slots: {} }).typography, { cjkPunctuation: false, cjkLighterWeights: true, inlineCodeMono: false });
  assert.deepEqual(n({ typography: { cjkPunctuation: false } }).typography, { cjkPunctuation: false, cjkLighterWeights: true, inlineCodeMono: false });
  assert.deepEqual(n({ typography: { cjkPunctuation: 'no', cjkLighterWeights: 0 } }).typography, { cjkPunctuation: false, cjkLighterWeights: true, inlineCodeMono: false });
  assert.deepEqual(n({ typography: 5 }).typography, { cjkPunctuation: false, cjkLighterWeights: true, inlineCodeMono: false });
  assert.deepEqual(n({ typography: { cjkLighterWeights: false, extra: 1 } }).typography, { cjkPunctuation: false, cjkLighterWeights: false, inlineCodeMono: false });
  assert.equal(n({ schemaVersion: 3 }).schemaVersion, 5);
});


test('small-text size is round(size * 0.875), an integer', () => {
  assert.equal(F.SMALL_RATIO, 0.875);
  const small = (slot, size, notionSmall) => {
    const css = F.buildCss(sized({ [slot]: { size } }));
    const rule = css.split('}').find((r) => r.includes(`[style*="font-size: ${notionSmall}px"] {`));
    const m = rule && rule.match(/font-size: ([\d.]+)px !important/);
    return m && Number(m[1]);
  };
  assert.equal(small('serif', 16, 15), 14);
  assert.equal(small('mono', 16, 14), 14);
  assert.equal(small('default', 17, 14), 15);
  assert.equal(small('default', 18.5, 14), 16);
  assert.equal(small('default', 18, 14), 16);
  for (const sz of [10, 12.5, 17, 18.5, 23, 40]) assert.ok(Number.isInteger(small('default', sz, 14)), String(sz));
  assert.ok(!F.buildCss(sized({ default: { size: null } })).includes('font-size'));
});

const I18N = require('../extension/settings/i18n.js');

const NOTION_BUNDLE = path.join(__dirname, '..', 'research', 'web', 'chunks', '99676-72ff9b265712ce42.js');

test('notionStacks per locale', () => {
  const base = { sans: F.notionStacks('en').default, serif: F.notionStacks('en').serif };
  assert.equal(base.sans, 'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI Variable Display", "Segoe UI", Helvetica, "Apple Color Emoji", "Noto Sans Arabic", "Noto Sans Hebrew", Arial, sans-serif, "Segoe UI Emoji", "Segoe UI Symbol"');
  assert.equal(base.serif, 'Lyon-Text, Georgia, ui-serif, serif');
  for (const loc of ['en', 'fr', 'zh-CN', 'zh-TW', 'ja-JP', 'ko-KR']) {
    const s = F.notionStacks(loc);
    assert.equal(s.mono, 'iawriter-mono, Nitti, Menlo, Courier, monospace', loc);
    assert.equal(s.code, '"SFMono-Regular", Menlo, Consolas, "PT Mono", "Liberation Mono", Courier, monospace', loc);
  }
  assert.ok(F.notionStacks('zh-CN').default.includes('"PingFang SC", "Microsoft YaHei", Helvetica,'));
  assert.equal(F.notionStacks('zh-CN').serif, 'Lyon-Text, Georgia, "Songti SC", "SimSun", "Noto Serif SC", serif');
  assert.ok(F.notionStacks('zh-TW').default.includes('"PingFang TC", "Microsoft Jhenghei", Helvetica,'));
  assert.equal(F.notionStacks('zh-TW').serif, 'Lyon-Text, Georgia, "Songti TC", PMingLiU, "Noto Serif TC", serif');
  assert.ok(F.notionStacks('ja-JP').default.includes('"Hiragino Sans", "Hiragino Kaku Gothic ProN", "Hiragino Sans GB", "\u30e1\u30a4\u30ea\u30aa", Meiryo'));
  assert.equal(F.notionStacks('ja-JP').serif, 'Lyon-Text, Georgia, YuMincho, "Yu Mincho", "Hiragino Mincho ProN", "Hiragino Mincho Pro", serif');
  assert.equal(F.notionStacks('ko-KR').serif, 'Lyon-Text, Georgia,"Nanum Myeongjo", NanumMyeongjo, Batang, "Hiragino Mincho ProN", "Hiragino Mincho Pro", serif');
  assert.equal(F.notionStacks('ko-KR').default, base.sans);
  assert.deepEqual(F.notionStacks(undefined), F.notionStacks('zh-CN'));
  assert.deepEqual(F.NOTION_STACKS, F.notionStacks('zh-CN'));
  assert.equal(F.DEFAULT_LOCALE, 'zh-CN');
});

test('notionStacks match Notion\'s bundle verbatim (when the research copy is present)', (t) => {
  if (!fs.existsSync(NOTION_BUNDLE)) return t.skip('research/ not available');
  const src = fs.readFileSync(NOTION_BUNDLE, 'utf8');
  for (const loc of ['zh-CN', 'zh-TW', 'ja-JP', 'ko-KR']) {
    const s = F.notionStacks(loc);
    const strings = [s.default, s.serif].filter((x) => x !== F.notionStacks('en').default && x !== F.notionStacks('en').serif);
    for (const str of strings) assert.ok(src.includes(str.replace(/"/g, '"')), `${loc}: ${str.slice(0, 40)}`);
  }
});

test('buildCss: locale parameter', () => {
  const s = { enabled: true, slots: { default: { latin: 'Lat', cjk: '' }, serif: { latin: 'Ser', cjk: '' } } };
  assert.equal(F.buildCss(s), F.buildCss(s, undefined, 'zh-CN'));
  assert.equal(F.buildCss(s), F.buildCss(s, undefined, undefined));
  const tw = F.buildCss(s, undefined, 'zh-TW');
  assert.ok(tw.includes('"PingFang TC"') && tw.includes('"Songti TC"') && !tw.includes('PingFang SC'));
  const en = F.buildCss(s, undefined, 'en');
  assert.ok(en.includes('"Noto Sans Arabic"') && en.includes('ui-serif') && !en.includes('PingFang'));
  assert.equal(F.buildStack('serif', { latin: 'X', cjk: '' }, 'ja-JP'), `"X", ${F.notionStacks('ja-JP').serif}`);
  assert.ok(F.buildStacks(s, undefined, 'ko-KR').stacks.serif.includes('Nanum Myeongjo'));
});

test('resolveLocale', () => {
  const r = F.resolveLocale;
  assert.equal(r('zh', 'TC', null), 'zh-TW');
  assert.equal(r('zh', 'SC', 'zh-TW'), 'zh-CN');
  assert.equal(r('zh', null, null), 'zh-CN');
  assert.equal(r('zh', null, 'zh-TW'), 'zh-TW');
  assert.equal(r('zh', null, 'en'), 'zh-CN');
  assert.equal(r('ja', null, null), 'ja-JP');
  assert.equal(r('ko', 'SC', null), 'ko-KR');
  assert.equal(r('en', null, 'zh-CN'), 'en');
  assert.equal(r('fr', null, null), 'fr');
  assert.equal(r('', null, null), null);
  assert.equal(r(undefined, null, 'ja-JP'), 'ja-JP');
  assert.equal(r('ZH', 'TC', null), 'zh-TW');
  assert.equal(r('EN-us', null, null), 'en');
});

test('i18n: key parity, no Han in English, uiLanguage', () => {
  const zh = Object.keys(I18N.STRINGS.zh).sort();
  const en = Object.keys(I18N.STRINGS.en).sort();
  assert.deepEqual(en, zh);
  const han = /[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]/;
  for (const [k, v] of Object.entries(I18N.STRINGS.en)) assert.ok(!han.test(v), k);
  for (const k of zh) {
    const vars = (x) => (x.match(/\{\w+\}/g) || []).sort().join();
    assert.equal(vars(I18N.STRINGS.en[k]), vars(I18N.STRINGS.zh[k]), k);
  }
  const u = I18N.uiLanguage;
  assert.equal(u('zh-CN', 'en-US'), 'zh');
  assert.equal(u('zh-TW', 'en-US'), 'zh');
  assert.equal(u('en', 'zh-CN'), 'en');
  assert.equal(u('ja-JP', 'zh-CN'), 'en');
  assert.equal(u(null, 'zh-CN'), 'zh');
  assert.equal(u(null, 'en-US'), 'en');
  assert.equal(u(null, null), 'en');
  assert.equal(u('ZH-cn', null), 'zh');
  assert.equal(I18N.translate('en', 'sizeRange', { min: 10, max: 40, unit: 'px' }), 'Range 10–40px');
  assert.equal(I18N.translate('en', 'foundOne', { n: 1 }), 'Found 1 font');
  assert.equal(I18N.translate('zh', 'size', { unit: '%' }), '字号 (%)');
});

const ICSEL_COLOR = '.notion-page-content span[style*="SFMono-Regular"][style*="--c-redTexSec"]:not([style*="fill:"])';
const ICSEL_BG = '.notion-page-content span[style*="SFMono-Regular"][style*="--ca-bacIntTra"]';
const withIC = (ic, extra = {}) => ({ enabled: true, slots: { default: { latin: 'Lat', cjk: 'Han', size: 18 }, code: { latin: 'Mono', cjk: '', size: 100 } }, inlineCode: ic, ...extra });

test('inline code: default output is byte-identical to the output without the setting', () => {
  const faces = { Han: fam([300, 400, 700]) };
  for (const base of [
    { enabled: true, slots: {} },
    { enabled: true, slots: { default: { latin: 'Lat', cjk: 'Han', size: 18 }, serif: { size: 20 }, code: { latin: 'Mono', size: 100 } } },
    { enabled: true, slots: { mono: { latin: 'M', cjk: 'Han' } }, typography: { cjkPunctuation: true, cjkLighterWeights: true } },
  ]) {
    for (const ic of [undefined, {}, { color: 'default', background: 'default' }, { color: 'bogus', background: 'red!' }]) {
      for (const f of [undefined, faces]) assert.equal(F.buildCss({ ...base, inlineCode: ic }, f), F.buildCss(base, f));
    }
  }
  assert.equal(F.buildCss({ enabled: true, slots: {} }), '');
});

test('inline code: rule shapes', () => {
  assert.equal(F.buildCss(withIC({ color: 'inherit' })).split('\n').slice(-3).join('\n'), `${ICSEL_COLOR} {\n  color: inherit !important;\n}`);
  const blue = F.buildCss({ enabled: true, slots: {}, inlineCode: { color: 'blue' } });
  assert.equal(blue, `${ICSEL_COLOR} {\n  color: var(--c-bluTexSec, #387dc9) !important;\n}`);
  const none = F.buildCss({ enabled: true, slots: {}, inlineCode: { background: 'none' } });
  assert.equal(none, `${ICSEL_BG} {\n  background: none !important;\n  padding-left: 0.25em !important;\n  padding-right: 0.25em !important;\n}`);
  const red = F.buildCss({ enabled: true, slots: {}, inlineCode: { color: 'red' } });
  assert.equal(red, `${ICSEL_COLOR} {
  color: var(--c-redTexSec, #cf5148) !important;
}`);
  const gray = F.buildCss({ enabled: true, slots: {}, inlineCode: { background: 'gray' } });
  assert.equal(gray, `${ICSEL_BG} {\n  background: var(--ca-graBacSecTra, #2a1c0012) !important;\n}`);
  const both = F.buildCss({ enabled: true, slots: {}, inlineCode: { color: 'inherit', background: 'none' } });
  assert.ok(both.includes(ICSEL_COLOR) && both.includes(ICSEL_BG) && both.split('}').length === 3);
  for (const p of F.PALETTE) {
    assert.ok(F.buildCss({ enabled: true, slots: {}, inlineCode: { background: p.id } }).includes(`var(--ca-${p.abbr}BacSecTra, ${p.bgLight})`));
  }
  assert.deepEqual(F.SELECTORS.inlineCodeColor, [ICSEL_COLOR]);
  assert.deepEqual(F.SELECTORS.inlineCodeBackground, [ICSEL_BG]);
});

test('inline code: color selector excludes explicitly red-colored spans (with fill:)', () => {
  const sel = F.SELECTORS.inlineCodeColor[0];
  const matches = (style) => {
    const hasMono = style.includes('SFMono-Regular');
    const hasRed = style.includes('--c-redTexSec');
    const hasFill = style.includes('fill:');
    assert.ok(sel.includes('[style*="SFMono-Regular"]') && sel.includes('[style*="--c-redTexSec"]') && sel.includes(':not([style*="fill:"])'));
    return hasMono && hasRed && !hasFill;
  };
  assert.equal(matches('font-family:"SFMono-Regular";background:var(--ca-bacIntTra);color:var(--c-redTexSec)'), true);
  assert.equal(matches('font-family: SFMono-Regular; background: var(--ca-bacIntTra); color: var(--c-redTexSec);'), true);
  assert.equal(matches('font-family:"SFMono-Regular";background:var(--ca-yelBacSecTra);color:var(--c-redTexSec);isolation:auto'), true);
  assert.equal(matches('font-family:"SFMono-Regular";background:var(--ca-bacIntTra);color:var(--c-redTexSec);fill:var(--c-redTexSec);isolation:auto'), false);
  assert.equal(matches('font-family: SFMono-Regular; background: var(--ca-bacIntTra); color: var(--c-redTexSec); fill: var(--c-redTexSec); isolation: auto;'), false);
});

test('inline code: disabled emits nothing', () => {
  assert.equal(F.buildCss({ enabled: false, slots: {}, inlineCode: { color: 'blue', background: 'gray' } }), '');
});

test('inline code: normalization and migration', () => {
  const n = F.normalizeSettings;
  assert.deepEqual(n({}).inlineCode, { color: 'default', background: 'default' });
  assert.deepEqual(n({ schemaVersion: 3, slots: {}, typography: {} }).inlineCode, { color: 'default', background: 'default' });
  assert.equal(n({ schemaVersion: 3 }).schemaVersion, 5);
  assert.deepEqual(n({ inlineCode: { color: 'nope', background: 5 } }).inlineCode, { color: 'default', background: 'default' });
  assert.equal(n({ inlineCode: { color: 'red' } }).inlineCode.color, 'red');
  assert.equal(n({ inlineCode: { color: 'pinkish' } }).inlineCode.color, 'default');
  assert.equal(n({ inlineCode: { background: 'red' } }).inlineCode.background, 'red');
  assert.deepEqual(n({ inlineCode: { color: 'inherit', background: 'none' } }).inlineCode, { color: 'inherit', background: 'none' });
  assert.deepEqual(n({ inlineCode: 'x' }).inlineCode, { color: 'default', background: 'default' });
  assert.ok(F.INLINE_COLOR_IDS.length === 11 && F.INLINE_COLOR_IDS.includes('red') && F.INLINE_BG_IDS.length === 11);
  assert.deepEqual(n(n({ inlineCode: { color: 'blue', background: 'pink' } })), n({ inlineCode: { color: 'blue', background: 'pink' } }));
});


const INLINE_FONT_SEL = '.notion-page-content span[style*="SFMono-Regular"]:not(.notion-code-block *)';
const inlineFontRule = (stack) => `${INLINE_FONT_SEL} {\n  font-family: ${stack} !important;\n}`;
const monoOn = (slotsObj, typography = {}) => ({ enabled: true, slots: slotsObj, typography: { inlineCodeMono: true, ...typography } });

test('inline code mono: off is byte-identical to the output without the setting', () => {
  const faces = { Han: fam([300, 400, 700]) };
  for (const base of [
    { enabled: true, slots: {} },
    { enabled: true, slots: { code: { latin: 'CodeF', cjk: '', size: 100 }, mono: { latin: 'MonoF', cjk: 'Han' } } },
    { enabled: true, slots: { default: { latin: 'L', cjk: 'Han', size: 18 } }, typography: { cjkPunctuation: true } },
  ]) {
    for (const t of [undefined, { inlineCodeMono: false }]) {
      for (const f of [undefined, faces]) assert.equal(F.buildCss({ ...base, typography: { ...base.typography, ...t } }, f), F.buildCss(base, f));
    }
  }
  assert.ok(!F.buildCss({ enabled: true, slots: {} }).includes(INLINE_FONT_SEL));
});

test('inline code mono: on uses the mono slot stack, after the code rule', () => {
  const css = F.buildCss(monoOn({ mono: { latin: 'MonoF', cjk: '' }, code: { latin: 'CodeF', cjk: '' } }));
  const monoStack = `"MonoF", ${F.notionStacks('zh-CN').mono}`;
  assert.ok(css.includes(inlineFontRule(monoStack)));
  assert.ok(css.indexOf(INLINE_FONT_SEL) > css.indexOf('"CodeF"'));
  assert.deepEqual(F.SELECTORS.inlineCodeFont, [INLINE_FONT_SEL]);
});

test('inline code mono: empty mono slot falls back to Notion\'s mono stack per locale', () => {
  for (const loc of [undefined, 'zh-CN', 'en']) {
    const css = F.buildCss(monoOn({ code: { latin: 'CodeF', cjk: '' } }), undefined, loc);
    assert.ok(css.includes(inlineFontRule(F.notionStacks(loc).mono)), String(loc));
  }
  assert.ok(F.notionStacks('en').mono.startsWith('iawriter-mono'));
});

test('inline code mono: reuses the mono slot synthetic families', () => {
  const faces = { Han: fam([300, 400, 700]) };
  const css = F.buildCss(monoOn({ mono: { latin: 'MonoF', cjk: 'Han' } }, { cjkPunctuation: true, cjkLighterWeights: true }), faces);
  const m = css.match(/font-family: ([^;]*) !important;\n\}/g);
  assert.ok(css.includes('@font-face'));
  assert.ok(css.includes('"NFH Punct mono"') && css.includes('"NFH CJK mono"'));
  const rule = css.slice(css.indexOf(INLINE_FONT_SEL));
  assert.ok(rule.includes('"NFH Punct mono", "MonoF", "NFH CJK mono", "Han"'), rule);
  assert.ok(m.length >= 2);
});

test('inline code mono: nothing when the master switch is off; default false', () => {
  assert.equal(F.buildCss({ enabled: false, slots: { mono: { latin: 'MonoF' } }, typography: { inlineCodeMono: true } }), '');
  assert.equal(F.normalizeSettings({}).typography.inlineCodeMono, false);
  assert.equal(F.normalizeSettings({ typography: { inlineCodeMono: 'yes' } }).typography.inlineCodeMono, false);
  assert.equal(F.normalizeSettings({ typography: { inlineCodeMono: true } }).typography.inlineCodeMono, true);
  assert.equal(F.DEFAULT_TYPOGRAPHY.inlineCodeMono, false);
});


test('editing: normalization, migration, and zero CSS impact', () => {
  const n = F.normalizeSettings;
  assert.deepEqual(F.DEFAULT_EDITING, { trimDoubleClickSpace: false });
  assert.deepEqual(n({}).editing, { trimDoubleClickSpace: false });
  assert.deepEqual(n({ schemaVersion: 4, slots: {} }).editing, { trimDoubleClickSpace: false });
  assert.equal(n({ schemaVersion: 4 }).schemaVersion, 5);
  assert.deepEqual(n({ editing: { trimDoubleClickSpace: 'yes', extra: 1 } }).editing, { trimDoubleClickSpace: false });
  assert.deepEqual(n({ editing: 5 }).editing, { trimDoubleClickSpace: false });
  assert.deepEqual(n({ editing: { trimDoubleClickSpace: true } }).editing, { trimDoubleClickSpace: true });
  const base = { enabled: true, slots: { default: { latin: 'Lat', cjk: '', size: 18 } } };
  assert.equal(F.buildCss({ ...base, editing: { trimDoubleClickSpace: true } }), F.buildCss(base));
  assert.equal(F.buildCss({ enabled: true, slots: {}, editing: { trimDoubleClickSpace: true } }), '');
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
