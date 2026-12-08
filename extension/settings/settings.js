(function () {
  'use strict';
  const GITHUB_URL = 'https://github.com/blurSong/notion-font-helper';
  const { SLOT_IDS, notionStacks, SIZE_SPEC, DEFAULT_SETTINGS, normalizeSettings, normalizeSize, buildStacks } = NFH;
  const { t, setLanguage, uiLanguage } = NFH_I18N;

  const ICONS = {
    refresh: '<path d="M13 8a5 5 0 1 1-1.6-3.7"/><path d="M13 2.5v3h-3"/>',
    swap: '<path d="M5 13V3M2.5 5.5L5 3l2.5 2.5M11 3v10M8.5 10.5L11 13l2.5-2.5"/>',
    x: '<path d="M4 4l8 8M12 4l-8 8"/>',
    minus: '<path d="M3.5 8h9"/>',
    plus: '<path d="M8 3.5v9M3.5 8h9"/>',
    reset: '<path d="M3 8a5 5 0 1 0 1.6-3.7"/><path d="M3 2.5v3h3"/>',
    check: '<path d="M3.5 8.5l3 3 6-7"/>',
    info: '<circle cx="8" cy="8" r="6"/><path d="M8 7.3v3.4M8 5.1v.2"/>',
    tune: '<path d="M2.5 4.5h6M12 4.5h1.5M2.5 11.5h1.5M7.5 11.5h6"/><circle cx="10.2" cy="4.5" r="1.7"/><circle cx="5.8" cy="11.5" r="1.7"/>',
  };
  const NAV_IDS = [...SLOT_IDS, 'typography'];
  const KEYS = ['latin', 'cjk'];
  const MAX_SUGGESTIONS = 60;
  const SAVE_DELAY = 300;
  const REFRESH_TIMEOUT = 8000;
  const LINE_HEIGHT = { default: 1.5, serif: 1.6, mono: 1.6 };

  const $ = (id) => document.getElementById(id);
  const round2 = (n) => Math.round(n * 100) / 100;
  const icon = (name) => `<svg viewBox="0 0 16 16" aria-hidden="true">${ICONS[name]}</svg>`;

  let settings = normalizeSettings(DEFAULT_SETTINGS);
  let current = 'default';
  let families = [];
  let familySet = new Set();
  let faces = null;
  let locale = null; // Notion's locale (storage key notionLocale), null until detected
  let built = { fontFaceCss: '', stacks: {} };
  let catalog = null;
  let saveTimer = 0;
  let toastTimer = 0;
  let refresh = null;

  try {
    const last = localStorage.getItem('nfh.lastSlot');
    if (NAV_IDS.includes(last)) current = last;
  } catch (e) { /* storage unavailable */ }

  const slotData = (id = current) => settings.slots[id];
  const effectiveSize = (id = current) => slotData(id).size ?? SIZE_SPEC[id].notion;

  function toast(text, isError) {
    const t = $('toast');
    $('toast-text').textContent = text;
    t.classList.toggle('error', !!isError);
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 1200);
  }

  function persist() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      settings = normalizeSettings(settings);
      await chrome.storage.local.set({ settings });
      toast(t('saved'));
    }, SAVE_DELAY);
  }

  function rebuild() {
    built = buildStacks(settings, faces, locale);
    const el = $('nfh-face');
    if (el.textContent !== built.fontFaceCss) el.textContent = built.fontFaceCss;
  }

  const stackFor = (id) => built.stacks[id] || notionStacks(locale)[id];

  /* sidebar */
  function buildNav() {
    const nav = $('nav');
    for (const id of NAV_IDS) {
      if (id === 'typography') nav.append(Object.assign(document.createElement('div'), { className: 'nav-sep', role: 'separator' }));
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'nav-item';
      b.dataset.slot = id;
      b.setAttribute('role', 'tab');
      b.innerHTML = '<span class="tile"></span><span class="nav-label"></span>';
      b.addEventListener('click', () => { if (settings.enabled) select(id); });
      b.addEventListener('keydown', (e) => {
        if (!settings.enabled) { e.preventDefault(); return; }
        if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
        e.preventDefault();
        const d = e.key === 'ArrowDown' ? 1 : -1;
        const next = NAV_IDS[(NAV_IDS.indexOf(id) + d + NAV_IDS.length) % NAV_IDS.length];
        select(next);
        nav.querySelector(`[data-slot="${next}"]`).focus();
      });
      nav.append(b);
    }
  }

  function renderNav() {
    rebuild();
    for (const b of $('nav').querySelectorAll('.nav-item')) {
      const id = b.dataset.slot;
      const tile = b.querySelector('.tile');
      b.querySelector('.nav-label').textContent = t(`slot.${id}`);
      if (id === 'typography') {
        if (!tile.firstChild) tile.innerHTML = icon('tune');
      } else {
        tile.textContent = id === 'code' ? '{ }' : 'Ag';
        tile.style.fontFamily = stackFor(id);
      }
      b.setAttribute('aria-selected', String(id === current));
      b.setAttribute('aria-disabled', String(!settings.enabled));
      b.tabIndex = id === current ? 0 : -1;
    }
    $('enabled').setAttribute('aria-checked', String(settings.enabled));
    document.querySelector('.sidebar').classList.toggle('off', !settings.enabled);
    $('pane').classList.toggle('off', !settings.enabled);
  }

  // Everything below the master row is read-only while the switch is off.
  function applyEnabled() {
    const on = settings.enabled;
    for (const el of $('pane').querySelectorAll('input, button')) {
      if (on) el.disabled = el.id === 'reset' && isSlotDefault();
      else el.disabled = true;
    }
  }

  function isSlotDefault() {
    const s = settings.slots[current];
    return !s || (!s.latin && !s.cjk && s.size === null);
  }

  function select(id) {
    current = id;
    try { localStorage.setItem('nfh.lastSlot', id); } catch (e) { /* ignore */ }
    renderNav();
    renderPane();
  }

  /* pane */
  function renderPreview() {
    const id = current;
    const card = $('preview');
    const isCode = id === 'code';
    card.classList.toggle('is-code', isCode);
    $('preview-page').hidden = isCode;
    $('preview-code').hidden = !isCode;
    const stack = stackFor(id);
    if (isCode) {
      const pre = $('preview-code');
      pre.style.fontFamily = stack;
      pre.style.fontSize = `${round2((16 * effectiveSize(id)) / 100)}px`;
      return;
    }
    const body = effectiveSize(id);
    card.style.fontFamily = stack;
    card.style.fontSize = `${body}px`;
    card.style.lineHeight = String(LINE_HEIGHT[id]);
    card.style.letterSpacing = id === 'mono' ? '0.055em' : '';
    card.querySelector('.pv-title').style.fontSize = `${round2(body * 1.5)}px`;
  }

  function isMissing(value) {
    return !!value && familySet.size > 0 && !familySet.has(value.toLowerCase());
  }

  function renderCombo(key) {
    const wrap = document.querySelector(`.combo[data-key="${key}"]`);
    const input = wrap.querySelector('input');
    const value = slotData()[key];
    if (document.activeElement !== input) input.value = value;
    wrap.querySelector('.clear').hidden = !input.value;
    wrap.querySelector('.badge').hidden = document.activeElement === input || !(input.value && isMissing(input.value.trim()));
  }

  function renderSize() {
    const spec = SIZE_SPEC[current];
    const input = $('size');
    const stepper = $('stepper');
    const isDefault = slotData().size === null;
    input.classList.toggle('is-default', isDefault);
    if (document.activeElement !== input) {
      input.value = String(effectiveSize());
      stepper.classList.remove('invalid');
      stepper.removeAttribute('title');
    }
    $('size-label').textContent = t('size', { unit: spec.unit });
  }

  function renderTypo() {
    const t = settings.typography;
    for (const [id, key] of [['typo-punct', 'cjkPunctuation'], ['typo-light', 'cjkLighterWeights']]) $(id).setAttribute('aria-checked', String(t[key]));
  }

  function renderPane() {
    const desc = current === 'typography' ? '' : t(`slot.${current}.desc`);
    $('slot-title').textContent = t(`slot.${current}`);
    $('slot-desc').textContent = desc;
    const typo = current === 'typography';
    $('slot-view').hidden = typo;
    $('typo-view').hidden = !typo;
    $('slot-desc').hidden = !desc;
    if (typo) {
      renderTypo();
      applyEnabled();
      return;
    }
    for (const k of KEYS) renderCombo(k);
    renderSize();
    renderPreview();
    applyEnabled();
  }

  function renderAll() {
    renderNav();
    renderPane();
  }

  function changed() {
    renderNav();
    renderPane();
    persist();
  }

  /* comboboxes */
  function setupCombo(wrap) {
    const key = wrap.dataset.key;
    const input = wrap.querySelector('input');
    const list = wrap.querySelector('.list');
    const clear = wrap.querySelector('.clear');
    let items = [];
    let active = -1;

    const close = () => {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      active = -1;
    };
    const setActive = (i) => {
      active = i;
      [...list.children].forEach((li, n) => li.classList.toggle('active', n === i));
      if (i >= 0) list.children[i].scrollIntoView({ block: 'nearest' });
    };
    const choose = (name) => {
      input.value = name;
      slotData()[key] = name;
      close();
      input.blur();
      changed();
    };
    const open = () => {
      const q = input.value.trim().toLowerCase();
      items = families.filter((f) => f.toLowerCase().includes(q)).slice(0, MAX_SUGGESTIONS);
      const sel = input.value.trim().toLowerCase();
      list.replaceChildren(...(items.length ? items.map((f) => {
        const li = document.createElement('li');
        li.setAttribute('role', 'option');
        li.classList.toggle('sel', f.toLowerCase() === sel);
        const name = document.createElement('span');
        name.textContent = f;
        name.style.fontFamily = `"${f.replace(/["\\]/g, '')}", sans-serif`;
        const tick = document.createElement('span');
        tick.className = 'tick';
        tick.innerHTML = icon('check');
        tick.firstChild.setAttribute('width', '14');
        li.append(name, tick);
        li.addEventListener('mousedown', (e) => { e.preventDefault(); choose(f); });
        return li;
      }) : [Object.assign(document.createElement('li'), { className: 'empty', textContent: t('noMatch') })]));
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      const r = input.getBoundingClientRect();
      const below = window.innerHeight - r.bottom;
      list.classList.toggle('up', below < Math.min(list.scrollHeight, 248) + 12 && r.top > below);
      active = -1;
    };

    input.addEventListener('input', () => {
      slotData()[key] = input.value;
      clear.hidden = !input.value;
      wrap.querySelector('.badge').hidden = true;
      open();
      renderNav();
      renderPreview();
      renderPaneFoot();
      persist();
    });
    input.addEventListener('focus', open);
    input.addEventListener('blur', () => { close(); renderCombo(key); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (list.hidden) open();
        if (!items.length) return;
        const d = e.key === 'ArrowDown' ? 1 : -1;
        setActive((active + d + items.length) % items.length);
      } else if (e.key === 'Enter') {
        if (!list.hidden && active >= 0) { e.preventDefault(); choose(items[active]); } else close();
      } else if (e.key === 'Escape' && !list.hidden) {
        e.preventDefault();
        e.stopPropagation();
        close();
      }
    });
    clear.addEventListener('mousedown', (e) => e.preventDefault());
    clear.addEventListener('click', () => {
      slotData()[key] = '';
      input.value = '';
      close();
      changed();
    });
  }

  function renderPaneFoot() {
    applyEnabled();
  }

  /* size stepper */
  function setupSize() {
    const input = $('size');
    const stepper = $('stepper');
    const apply = (n) => {
      const v = normalizeSize(current, n);
      slotData().size = v === SIZE_SPEC[current].notion ? null : v;
    };
    const step = (dir) => {
      const spec = SIZE_SPEC[current];
      const inc = spec.unit === '%' ? 5 : 1;
      apply(Math.min(spec.max, Math.max(spec.min, effectiveSize() + dir * inc)));
      stepper.classList.remove('invalid');
      stepper.removeAttribute('title');
      if (document.activeElement === input) input.value = String(effectiveSize());
      changed();
    };
    $('size-dec').addEventListener('click', () => step(-1));
    $('size-inc').addEventListener('click', () => step(1));
    input.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
        e.preventDefault();
        step(e.key === 'ArrowUp' ? 1 : -1);
      } else if (e.key === 'Enter') {
        input.blur();
      }
    });
    input.addEventListener('focus', () => input.select());
    input.addEventListener('input', () => {
      const raw = input.value.trim();
      if (!raw) { stepper.classList.remove('invalid'); return; }
      const spec = SIZE_SPEC[current];
      const n = Number(raw);
      if (!Number.isFinite(n) || n < spec.min || n > spec.max) {
        stepper.classList.add('invalid');
        stepper.title = t('sizeRange', { min: spec.min, max: spec.max, unit: spec.unit === '%' ? '%' : 'px' });
        return;
      }
      stepper.classList.remove('invalid');
      stepper.removeAttribute('title');
      apply(n);
      input.classList.toggle('is-default', slotData().size === null);
      renderNav();
      renderPreview();
      renderPaneFoot();
      persist();
    });
    input.addEventListener('blur', () => {
      if (!input.value.trim()) { slotData().size = null; persist(); }
      stepper.classList.remove('invalid');
      stepper.removeAttribute('title');
      renderAll();
    });
  }

  /* catalog + refresh */
  function renderCatalog() {
    const b = $('refresh');
    let tip;
    if (families.length) {
      const d = new Date(catalog.updatedAt);
      const hhmm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
      tip = t(families.length === 1 ? 'catalogTipOne' : 'catalogTip', { n: families.length, time: `${d.getMonth() + 1}/${d.getDate()} ${hhmm}` });
      if (catalog.error) tip += t('catalogError', { error: catalog.error });
    } else {
      tip = (catalog && catalog.error) || t('catalogHint');
    }
    b.title = tip;
  }

  function finishRefresh(ok) {
    if (!refresh) return;
    clearTimeout(refresh.timer);
    refresh = null;
    const b = $('refresh');
    b.classList.remove('busy');
    b.querySelector('.label').textContent = t('refresh');
    if (ok) toast(t(families.length === 1 ? 'foundOne' : 'found', { n: families.length }));
    else toast(t('detectFailed'), true);
  }

  function startRefresh() {
    if (refresh) return;
    const b = $('refresh');
    b.classList.add('busy');
    b.querySelector('.label').textContent = t('refreshBusy');
    refresh = { at: Date.now(), timer: setTimeout(() => finishRefresh(false), REFRESH_TIMEOUT) };
    chrome.storage.local.set({ catalogRequestAt: refresh.at });
  }

  function applyCatalog(c) {
    catalog = c || null;
    faces = catalog && catalog.faces && typeof catalog.faces === 'object' ? catalog.faces : null;
    families = (catalog && Array.isArray(catalog.families) ? catalog.families : []).filter((f) => typeof f === 'string');
    familySet = new Set(families.map((f) => f.toLowerCase()));
    renderCatalog();
    renderAll();
    if (refresh && catalog) {
      if ((catalog.errorAt || 0) >= refresh.at) finishRefresh(false);
      else if ((catalog.updatedAt || 0) >= refresh.at) finishRefresh(true);
    }
  }

  /* about */
  let modalOpener = null;

  function openModal() {
    modalOpener = document.activeElement;
    $('about-version').textContent = `v${chrome.runtime.getManifest().version}`;
    const gh = $('about-github');
    gh.replaceChildren();
    if (GITHUB_URL) {
      gh.append(Object.assign(document.createElement('a'), { href: GITHUB_URL, textContent: GITHUB_URL }));
    } else {
      gh.textContent = '—';
      gh.classList.add('muted');
    }
    $('modal').hidden = false;
    $('modal-close').focus();
  }

  function closeModal() {
    $('modal').hidden = true;
    if (modalOpener && modalOpener.focus) modalOpener.focus();
  }

  function setupModal() {
    $('open-about').addEventListener('click', openModal);
    $('modal-close').addEventListener('click', closeModal);
    $('modal').addEventListener('mousedown', (e) => { if (e.target === $('modal')) closeModal(); });
  }

  /* popover tooltips on the settings rows */
  let tipTimer = 0;
  let tipAnchor = null;

  function hideTip() {
    clearTimeout(tipTimer);
    tipAnchor = null;
    $('tooltip').classList.remove('show');
  }

  function showTip(anchor) {
    const tip = $('tooltip');
    tip.textContent = anchor.dataset.tip;
    tipAnchor = anchor;
    tip.style.left = '0px';
    tip.style.top = '0px';
    const a = anchor.getBoundingClientRect();
    const t = tip.getBoundingClientRect();
    const left = Math.min(Math.max(8, a.left), window.innerWidth - t.width - 8);
    let top = a.bottom + 6;
    if (top + t.height > window.innerHeight - 8) top = Math.max(8, a.top - t.height - 6);
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
    tip.classList.add('show');
  }

  function setupTips() {
    for (const row of document.querySelectorAll('.group-row')) {
      const label = row.querySelector('.group-label');
      const sw = row.querySelector('.switch');
      label.addEventListener('mouseenter', () => {
        clearTimeout(tipTimer);
        tipTimer = setTimeout(() => showTip(label), 250);
      });
      label.addEventListener('mouseleave', hideTip);
      sw.addEventListener('focus', () => { if (sw.matches(':focus-visible')) showTip(label); });
      sw.addEventListener('blur', hideTip);
    }
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      if (tipAnchor) hideTip();
      if (!$('modal').hidden) { e.preventDefault(); closeModal(); }
    });
    window.addEventListener('blur', hideTip);
  }

  /* language: follows Notion's (notionLocale), navigator.language is only the fallback */
  function applyLanguage() {
    const lang = uiLanguage(locale, navigator.language);
    setLanguage(lang);
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    for (const el of document.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
    for (const [attr, target] of [['i18nAriaLabel', 'aria-label'], ['i18nTitle', 'title'], ['i18nPlaceholder', 'placeholder']]) {
      for (const el of document.querySelectorAll(`[data-${attr.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}]`)) el.setAttribute(target, t(el.dataset[attr]));
    }
    for (const el of document.querySelectorAll('[data-i18n-tip]')) el.dataset.tip = t(el.dataset.i18nTip);
    if (refresh) $('refresh').querySelector('.label').textContent = t('refreshBusy');
    renderCatalog();
    document.documentElement.classList.remove('pending');
  }

  async function init() {
    for (const el of document.querySelectorAll('i[data-icon]')) el.innerHTML = icon(el.dataset.icon);
    buildNav();
    document.querySelectorAll('.combo').forEach(setupCombo);
    setupSize();
    setupModal();
    setupTips();
    $('enabled').addEventListener('click', () => {
      settings.enabled = !settings.enabled;
      hideTip();
      renderAll();
      persist();
    });
    $('refresh').addEventListener('click', startRefresh);
    for (const [id, key] of [['typo-punct', 'cjkPunctuation'], ['typo-light', 'cjkLighterWeights']]) {
      $(id).addEventListener('click', () => {
        settings.typography[key] = !settings.typography[key];
        changed();
      });
    }
    $('reset').addEventListener('click', () => {
      settings.slots[current] = { latin: '', cjk: '', size: null };
      changed();
    });

    const r = await chrome.storage.local.get(['settings', 'fontCatalog', 'notionLocale']);
    settings = normalizeSettings(r.settings);
    locale = r.notionLocale || null;
    applyLanguage();
    applyCatalog(r.fontCatalog);
    renderAll();

    chrome.storage.onChanged.addListener((changes, area) => {
      if (area !== 'local') return;
      if (changes.notionLocale) {
        locale = changes.notionLocale.newValue || null;
        applyLanguage();
        renderAll();
      }
      if (changes.fontCatalog) applyCatalog(changes.fontCatalog.newValue);
      if (changes.settings) {
        const next = normalizeSettings(changes.settings.newValue);
        if (JSON.stringify(next) !== JSON.stringify(normalizeSettings(settings))) {
          settings = next;
          renderAll();
        }
      }
    });
  }

  init();
})();
