(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.NFH_I18N = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Both tables must have identical key sets (checked by tests). "GitHub", the poem line and the code
  // preview body are deliberately not localized.
  const STRINGS = {
    zh: {
      enable: '启用 Notion Font Helper',
      navLabel: '字体配置',
      refresh: '刷新字体列表',
      refreshBusy: '检测中…',
      about: '关于',
      'slot.default': '默认',
      'slot.default.desc': '页面样式为「默认」时的正文与标题',
      'slot.serif': '衬线',
      'slot.serif.desc': '页面样式为「衬线」时的正文与标题',
      'slot.mono': '等宽',
      'slot.mono.desc': '页面样式为「等宽」时的正文与标题',
      'slot.code': '代码',
      'slot.code.desc': '代码块与行内代码',
      'slot.typography': '设置',
      preview: '预览',
      previewCite: '韦庄 · 菩萨蛮',
      previewCodeComment: '// 韦庄《菩萨蛮》',
      latin: '西文字体',
      cjk: '中文字体',
      placeholder: 'Notion 默认',
      notInstalled: '未安装',
      notInstalledTip: '本机字体列表中没有找到该字体',
      clear: '清除',
      clearLatin: '清除西文字体',
      clearCjk: '清除中文字体',
      noMatch: '没有匹配的字体',
      size: '字号 ({unit})',
      sizeDec: '减小字号',
      sizeInc: '增大字号',
      sizeRange: '范围 {min}–{max}{unit}',
      reset: '重置此项',
      resetTip: '清除这一项的字体和字号',
      mixed: '混合排版',
      punct: '引号等标点显示为全角',
      punctTip: '“ ” ‘ ’ — … · 等中英文重合的字符显示为全角（同 Vim 的 ambiwidth=double）。',
      weight: '自动选择字重',
      weightTip: '为非英文字体设置最合适的字重，缺少字重时采用较细版本',
      saved: '已保存',
      found: '已检测到 {n} 个字体',
      foundOne: '已检测到 {n} 个字体',
      detectFailed: '字体检测失败',
      catalogTip: '本机字体 {n} 个 · 更新于 {time}',
      catalogTipOne: '本机字体 {n} 个 · 更新于 {time}',
      catalogError: '（{error}）',
      catalogHint: '在 Notion 页面中点击一下即可完成检测',
      close: '关闭',
      aboutDesc: '为 Notion 桌面版的页面样式与代码自定义字体',
      version: '版本',
    },
    en: {
      enable: 'Enable Notion Font Helper',
      navLabel: 'Font settings',
      refresh: 'Refresh font list',
      refreshBusy: 'Detecting…',
      about: 'About',
      'slot.default': 'Default',
      'slot.default.desc': 'Body text and headings when the page style is Default',
      'slot.serif': 'Serif',
      'slot.serif.desc': 'Body text and headings when the page style is Serif',
      'slot.mono': 'Mono',
      'slot.mono.desc': 'Body text and headings when the page style is Mono',
      'slot.code': 'Code',
      'slot.code.desc': 'Code blocks and inline code',
      'slot.typography': 'Settings',
      preview: 'Preview',
      previewCite: 'Wei Zhuang · Pusa Man',
      previewCodeComment: '// Wei Zhuang, "Pusa Man"',
      latin: 'Latin font',
      cjk: 'Chinese font',
      placeholder: 'Notion default',
      notInstalled: 'Not installed',
      notInstalledTip: 'This font is not in the list of installed fonts',
      clear: 'Clear',
      clearLatin: 'Clear Latin font',
      clearCjk: 'Clear Chinese font',
      noMatch: 'No matching fonts',
      size: 'Size ({unit})',
      sizeDec: 'Decrease size',
      sizeInc: 'Increase size',
      sizeRange: 'Range {min}–{max}{unit}',
      reset: 'Reset',
      resetTip: "Clear this item's fonts and size",
      mixed: 'Mixed typesetting',
      punct: 'Full-width punctuation',
      punctTip: "Shows “ ” ‘ ’ — … · and other characters shared by Chinese and English as full-width (same as Vim's ambiwidth=double).",
      weight: 'Automatic font weight',
      weightTip: 'Picks the best-fitting weight for non-English fonts, using the lighter one when a weight is missing.',
      saved: 'Saved',
      found: 'Found {n} fonts',
      foundOne: 'Found {n} font',
      detectFailed: 'Font detection failed',
      catalogTip: '{n} installed fonts · updated {time}',
      catalogTipOne: '{n} installed font · updated {time}',
      catalogError: ' ({error})',
      catalogHint: 'Click anywhere in a Notion page to detect fonts',
      close: 'Close',
      aboutDesc: "Custom fonts for Notion Desktop's page styles and code",
      version: 'Version',
    },
  };

  // Notion's own language decides; navigator.language is only the fallback when Notion's has not been detected yet.
  function uiLanguage(locale, navLang) {
    return String(locale || navLang || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
  }

  function translate(lang, key, vars) {
    const table = STRINGS[lang] || STRINGS.en;
    const text = key in table ? table[key] : key;
    return text.replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? String(vars[k]) : m));
  }

  let current = 'zh';
  const setLanguage = (lang) => { current = STRINGS[lang] ? lang : 'en'; };
  const t = (key, vars) => translate(current, key, vars);

  return { STRINGS, uiLanguage, translate, setLanguage, t };
});
