(function () {
  'use strict';
  const { buildCss, resolveLocale, normalizeSettings } = NFH;
  const { attachDoubleClickTrimmer } = NFH_SEL;
  const STYLE_ID = 'notion-font-helper';
  const CATALOG_MAX_AGE = 60 * 60 * 1000;
  const CATALOG_VERSION = 2;
  const root = document.documentElement;
  root.dataset.notionFontHelper = chrome.runtime.getManifest().version;

  let css = '';
  let styleEl = null;
  let rawSettings;
  let faces;
  let locale = null;
  let loaded = false; // the stored notionLocale has been read; detection must not run (and overwrite it) before that
  let trimDoubleClickSpace = false;

  attachDoubleClickTrimmer(window, document, () => trimDoubleClickSpace);

  function render() {
    if (!css) {
      if (styleEl) styleEl.remove();
      styleEl = null;
      return;
    }
    if (!styleEl) {
      styleEl = document.createElement('style');
      styleEl.id = STYLE_ID;
    }
    if (styleEl.textContent !== css) styleEl.textContent = css;
    if (styleEl.parentNode !== root) root.appendChild(styleEl);
  }

  new MutationObserver(() => {
    if (css && styleEl && styleEl.parentNode !== root) root.appendChild(styleEl);
  }).observe(root, { childList: true });

  function applyAll() {
    const s = normalizeSettings(rawSettings);
    trimDoubleClickSpace = s.enabled && s.editing.trimDoubleClickSpace;
    css = buildCss(s, faces, locale);
    render();
  }

  // Notion's language: <html lang> gives the first two letters; zh needs Notion's own inline font stacks to tell SC from TC.
  const RECHECK_MS = [1000, 3000, 10000, 30000];
  let recheckTimers = [];

  function detectVariant() {
    if (document.querySelector('[style*="PingFang TC"], [style*="Songti TC"]')) return 'TC';
    if (document.querySelector('[style*="PingFang SC"], [style*="Songti SC"]')) return 'SC';
    return null;
  }

  function detectLocale() {
    if (!loaded) return;
    const lang = root.getAttribute('lang');
    const variant = detectVariant();
    const next = resolveLocale(lang, variant, locale);
    if (next && next !== locale) {
      locale = next;
      chrome.storage.local.set({ notionLocale: next });
      applyAll();
    }
    const unresolvedZh = String(lang || '').toLowerCase().startsWith('zh') && !variant;
    if (!unresolvedZh) {
      recheckTimers.forEach(clearTimeout);
      recheckTimers = [];
    } else if (!recheckTimers.length) {
      recheckTimers = RECHECK_MS.map((ms) => setTimeout(detectLocale, ms));
    }
  }

  new MutationObserver(detectLocale).observe(root, { attributes: true, attributeFilter: ['lang'] });

  let refreshing = false;
  let retryArmed = false;

  async function refreshCatalog() {
    if (refreshing) return;
    refreshing = true;
    const fail = async (error) => {
      const { fontCatalog } = await chrome.storage.local.get('fontCatalog');
      await chrome.storage.local.set({
        fontCatalog: { updatedAt: 0, families: [], ...fontCatalog, error, errorAt: Date.now() },
      });
    };
    try {
      if (typeof window.queryLocalFonts !== 'function') return await fail('queryLocalFonts unavailable');
      const fonts = await window.queryLocalFonts();
      const families = [...new Set(fonts.map((f) => f.family))].sort((a, b) => a.localeCompare(b));
      const catalogFaces = {};
      for (const f of fonts) (catalogFaces[f.family] = catalogFaces[f.family] || []).push([f.fullName, f.postscriptName, f.style]);
      await chrome.storage.local.set({ fontCatalog: { version: CATALOG_VERSION, updatedAt: Date.now(), families, faces: catalogFaces } });
    } catch (e) {
      await fail(String((e && e.message) || e));
      if (!retryArmed) {
        retryArmed = true;
        const retry = () => {
          removeEventListener('pointerdown', retry, true);
          removeEventListener('keydown', retry, true);
          retryArmed = false;
          refreshCatalog();
        };
        addEventListener('pointerdown', retry, true);
        addEventListener('keydown', retry, true);
      }
    } finally {
      refreshing = false;
    }
  }

  async function maybeRefreshCatalog() {
    const { fontCatalog, catalogRequestAt } = await chrome.storage.local.get(['fontCatalog', 'catalogRequestAt']);
    const at = (fontCatalog && fontCatalog.updatedAt) || 0;
    const stale = !fontCatalog || fontCatalog.version !== CATALOG_VERSION || !at || Date.now() - at > CATALOG_MAX_AGE || at < (catalogRequestAt || 0);
    if (stale) refreshCatalog();
  }

  chrome.storage.local.get(['settings', 'fontCatalog', 'notionLocale']).then((r) => {
    rawSettings = r.settings;
    faces = r.fontCatalog && r.fontCatalog.faces;
    locale = r.notionLocale || null;
    loaded = true;
    applyAll();
    detectLocale();
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== 'local') return;
    if (changes.settings) rawSettings = changes.settings.newValue;
    if (changes.fontCatalog) faces = changes.fontCatalog.newValue && changes.fontCatalog.newValue.faces;
    if (changes.notionLocale) locale = changes.notionLocale.newValue || null;
    if (changes.settings || changes.fontCatalog || changes.notionLocale) applyAll();
    if (changes.catalogRequestAt) refreshCatalog();
  });

  const start = () => {
    detectLocale();
    maybeRefreshCatalog();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
