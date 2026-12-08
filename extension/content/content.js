(function () {
  'use strict';
  const { buildCss } = NFH;
  const STYLE_ID = 'notion-font-helper';
  const CATALOG_MAX_AGE = 60 * 60 * 1000;
  const CATALOG_VERSION = 2;
  const root = document.documentElement;
  root.dataset.notionFontHelper = chrome.runtime.getManifest().version;

  let css = '';
  let styleEl = null;
  let rawSettings;
  let faces;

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
    css = buildCss(rawSettings, faces);
    render();
  }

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
      if (typeof window.queryLocalFonts !== 'function') return await fail('queryLocalFonts 不可用');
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

  chrome.storage.local.get(['settings', 'fontCatalog']).then((r) => {
    rawSettings = r.settings;
    faces = r.fontCatalog && r.fontCatalog.faces;
    applyAll();
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== 'local') return;
    if (changes.settings) rawSettings = changes.settings.newValue;
    if (changes.fontCatalog) faces = changes.fontCatalog.newValue && changes.fontCatalog.newValue.faces;
    if (changes.settings || changes.fontCatalog) applyAll();
    if (changes.catalogRequestAt) refreshCatalog();
  });

  const start = () => maybeRefreshCatalog();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
