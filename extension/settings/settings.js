(function () {
  'use strict';
  const { SLOT_IDS, NOTION_STACKS, SIZE_SPEC, DEFAULT_SETTINGS, normalizeSettings, normalizeSize, buildStacks } = NFH;

  const ICONS = {
    refresh: '<path d="M13 8a5 5 0 1 1-1.6-3.7"/><path d="M13 2.5v3h-3"/>',
    swap: '<path d="M5 13V3M2.5 5.5L5 3l2.5 2.5M11 3v10M8.5 10.5L11 13l2.5-2.5"/>',
    x: '<path d="M4 4l8 8M12 4l-8 8"/>',
    minus: '<path d="M3.5 8h9"/>',
    plus: '<path d="M8 3.5v9M3.5 8h9"/>',
    reset: '<path d="M3 8a5 5 0 1 0 1.6-3.7"/><path d="M3 2.5v3h3"/>',
    check: '<path d="M3.5 8.5l3 3 6-7"/>',
    tune: '<path d="M2.5 4.5h6M12 4.5h1.5M2.5 11.5h1.5M7.5 11.5h6"/><circle cx="10.2" cy="4.5" r="1.7"/><circle cx="5.8" cy="11.5" r="1.7"/>',
  };
  const SLOTS = {
    default: { title: '默认', desc: '页面样式为「默认」时的正文与标题' },
    serif: { title: '衬线', desc: '页面样式为「衬线」时的正文与标题' },
    mono: { title: '等宽', desc: '页面样式为「等宽」时的正文与标题' },
    code: { title: '代码', desc: '代码块与行内代码' },
    typography: { title: '排版', desc: '以下规则对所有设置了中文字体的项生效' },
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
      toast('已保存');
    }, SAVE_DELAY);
  }

  function rebuild() {
    built = buildStacks(settings, faces);
    const el = $('nfh-face');
    if (el.textContent !== built.fontFaceCss) el.textContent = built.fontFaceCss;
  }

  const stackFor = (id) => built.stacks[id] || NOTION_STACKS[id];

  function summary(id) {
    if (id === 'typography') {
      const t = settings.typography;
      return [t.cjkPunctuation && '中文标点', t.cjkLighterWeights && '字重偏细'].filter(Boolean).join(' · ') || '均未开启';
    }
    const s = slotData(id);
    const fonts = [s.latin, s.cjk].filter(Boolean).join(' · ') || 'Notion 默认';
    if (s.size === null) return fonts;
    return `${fonts} · ${s.size}${SIZE_SPEC[id].unit === '%' ? '%' : 'px'}`;
  }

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
      b.innerHTML = '<span class="tile"></span><span class="nav-text"><span class="nav-label"></span><span class="nav-sum"></span></span>';
      b.querySelector('.nav-label').textContent = SLOTS[id].title;
      b.addEventListener('click', () => select(id));
      b.addEventListener('keydown', (e) => {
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
      if (id === 'typography') {
        if (!tile.firstChild) tile.innerHTML = icon('tune');
      } else {
        tile.textContent = id === 'code' ? '{ }' : 'Ag';
        tile.style.fontFamily = stackFor(id);
      }
      b.querySelector('.nav-sum').textContent = summary(id);
      b.setAttribute('aria-selected', String(id === current));
      b.tabIndex = id === current ? 0 : -1;
    }
    $('enabled').setAttribute('aria-checked', String(settings.enabled));
    $('subtitle').textContent = `${settings.enabled ? '' : '已停用 · '}v${chrome.runtime.getManifest().version}`;
    document.querySelector('.sidebar').classList.toggle('off', !settings.enabled);
    $('pane').classList.toggle('off', !settings.enabled);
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
    $('size-unit').textContent = spec.unit;
    $('small-note').textContent = current === 'code' ? '' : `小字号 ${round2((effectiveSize() * spec.notionSmall) / spec.notion)}px`;
  }

  function renderTypo() {
    const t = settings.typography;
    for (const [id, key] of [['typo-punct', 'cjkPunctuation'], ['typo-light', 'cjkLighterWeights']]) $(id).setAttribute('aria-checked', String(t[key]));
    const card = $('typo-preview');
    const hasCjk = !!settings.slots.default.cjk;
    $('typo-lines').hidden = !hasCjk;
    $('typo-note').hidden = hasCjk;
    card.style.fontFamily = stackFor('default');
    card.style.fontSize = `${effectiveSize('default')}px`;
    card.querySelector('.tv-title').style.fontSize = `${round2(effectiveSize('default') * 1.5)}px`;
  }

  function renderPane() {
    $('slot-title').textContent = SLOTS[current].title;
    $('slot-desc').textContent = SLOTS[current].desc;
    const typo = current === 'typography';
    $('slot-view').hidden = typo;
    $('typo-view').hidden = !typo;
    if (typo) {
      renderTypo();
      return;
    }
    for (const k of KEYS) renderCombo(k);
    renderSize();
    renderPreview();
    const s = slotData();
    $('reset').disabled = !s.latin && !s.cjk && s.size === null;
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
      }) : [Object.assign(document.createElement('li'), { className: 'empty', textContent: '没有匹配的字体' })]));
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
    const s = slotData();
    $('reset').disabled = !s.latin && !s.cjk && s.size === null;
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
        stepper.title = `范围 ${spec.min}–${spec.max}${spec.unit === '%' ? '%' : 'px'}`;
        return;
      }
      stepper.classList.remove('invalid');
      stepper.removeAttribute('title');
      apply(n);
      input.classList.toggle('is-default', slotData().size === null);
      renderNav();
      renderPreview();
      $('small-note').textContent = current === 'code' ? '' : `小字号 ${round2((effectiveSize() * spec.notionSmall) / spec.notion)}px`;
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
      tip = `本机字体 ${families.length} 个 · 更新于 ${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
      if (catalog.error) tip += `（${catalog.error}）`;
    } else {
      tip = (catalog && catalog.error) || '在 Notion 页面中点击一下即可完成检测';
    }
    b.title = tip;
  }

  function finishRefresh(ok) {
    if (!refresh) return;
    clearTimeout(refresh.timer);
    refresh = null;
    const b = $('refresh');
    b.classList.remove('busy');
    b.querySelector('.label').textContent = '刷新字体列表';
    if (ok) toast(`已检测到 ${families.length} 个字体`);
    else toast('字体检测失败', true);
  }

  function startRefresh() {
    if (refresh) return;
    const b = $('refresh');
    b.classList.add('busy');
    b.querySelector('.label').textContent = '检测中…';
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

  /* import / export */
  const ioText = () => JSON.stringify(normalizeSettings(settings), null, 2);
  let modalOpener = null;

  function setIoMsg(text, isErr) {
    const m = $('io-msg');
    m.textContent = text;
    m.classList.toggle('err', !!isErr);
  }

  function openModal() {
    modalOpener = document.activeElement;
    $('io').value = ioText();
    setIoMsg('');
    $('modal').hidden = false;
    $('io').focus();
    $('io').scrollTop = 0;
    $('io').setSelectionRange(0, 0);
  }

  function closeModal() {
    $('modal').hidden = true;
    if (modalOpener && modalOpener.focus) modalOpener.focus();
  }

  function setupModal() {
    $('open-io').addEventListener('click', openModal);
    $('modal-close').addEventListener('click', closeModal);
    $('modal').addEventListener('mousedown', (e) => { if (e.target === $('modal')) closeModal(); });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !$('modal').hidden) { e.preventDefault(); closeModal(); }
    });
    $('copy').addEventListener('click', async () => {
      const io = $('io');
      try {
        await navigator.clipboard.writeText(io.value);
        setIoMsg('');
        toast('已复制');
      } catch (e) {
        io.focus();
        io.select();
        setIoMsg('请按 Ctrl+C 复制');
      }
    });
    $('import').addEventListener('click', () => {
      let parsed;
      try {
        parsed = JSON.parse($('io').value);
      } catch (e) {
        setIoMsg('JSON 格式无效', true);
        return;
      }
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        setIoMsg('JSON 格式无效', true);
        return;
      }
      settings = normalizeSettings(parsed);
      closeModal();
      renderAll();
      persist();
      toast('已导入');
    });
  }

  async function init() {
    for (const el of document.querySelectorAll('i[data-icon]')) el.innerHTML = icon(el.dataset.icon);
    buildNav();
    document.querySelectorAll('.combo').forEach(setupCombo);
    setupSize();
    setupModal();
    $('enabled').addEventListener('click', () => {
      settings.enabled = !settings.enabled;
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

    const r = await chrome.storage.local.get(['settings', 'fontCatalog']);
    settings = normalizeSettings(r.settings);
    applyCatalog(r.fontCatalog);
    renderAll();

    chrome.storage.onChanged.addListener((changes, area) => {
      if (area !== 'local') return;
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
