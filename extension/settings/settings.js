(function () {
  'use strict';
  const { SLOT_IDS, NOTION_STACKS, SIZE_SPEC, DEFAULT_SETTINGS, normalizeSettings, normalizeSize, buildStack } = NFH;

  const SLOTS = {
    default: { title: '默认', desc: '页面样式为「默认」时的正文、标题和页面标题（不含侧边栏等界面）。', sample: 'The quick brown fox 0123 敏捷的棕色狐狸跳过了懒狗。“引号”' },
    serif: { title: '衬线', desc: '页面样式为「衬线」时的正文、标题和页面标题。', sample: 'The quick brown fox 0123 敏捷的棕色狐狸跳过了懒狗。“引号”' },
    mono: { title: '等宽', desc: '页面样式为「等宽」时的正文、标题和页面标题。', sample: 'The quick brown fox 0123 敏捷的棕色狐狸跳过了懒狗。“引号”' },
    code: { title: '代码', desc: '页面内容中的代码块和行内代码。', sample: 'const 变量 = "Hello, 世界";' },
  };
  const FIELDS = [['latin', '西文字体'], ['cjk', '中文字体']];
  const MAX_SUGGESTIONS = 50;
  const PREVIEW_BASE_PX = 16;
  const round2 = (n) => Math.round(n * 100) / 100;

  const $ = (id) => document.getElementById(id);
  const el = (tag, props, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    n.append(...kids);
    return n;
  };

  let settings = normalizeSettings(DEFAULT_SETTINGS);
  let families = [];
  let catalog = null;
  let familySet = new Set();
  const refs = {};
  let saveTimer = 0;
  let savedTimer = 0;

  function persist() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      settings = normalizeSettings(settings);
      await chrome.storage.local.set({ settings });
      const s = $('saved');
      s.textContent = '已保存';
      s.classList.add('show');
      clearTimeout(savedTimer);
      savedTimer = setTimeout(() => s.classList.remove('show'), 1500);
    }, 300);
  }

  function renderSlot(id) {
    const r = refs[id];
    const slot = settings.slots[id];
    r.preview.style.fontFamily = buildStack(id, slot) || NOTION_STACKS[id];
    const spec = SIZE_SPEC[id];
    if (id === 'code') {
      r.preview.style.fontSize = `${round2((PREVIEW_BASE_PX * (slot.size ?? spec.notion)) / 100)}px`;
      r.sizeHint.textContent = `相对周围文字的比例，Notion 默认 ${spec.notion}%`;
    } else {
      r.preview.style.fontSize = `${slot.size ?? spec.notion}px`;
      r.sizeHint.textContent = slot.size === null
        ? '保持 Notion 默认'
        : `Notion 默认 ${spec.notion}px；开启「小号文字」的页面：${spec.notionSmall}px → ${round2((slot.size * spec.notionSmall) / spec.notion)}px`;
    }
    for (const [key] of FIELDS) {
      const v = (slot[key] || '').trim();
      const missing = v && familySet.size && !familySet.has(v.toLowerCase());
      r[key].warn.textContent = missing ? '本机字体列表中没有找到该字体' : '';
    }
  }

  function renderAll() {
    $('enabled').checked = settings.enabled;
    for (const id of SLOT_IDS) {
      refs[id].card.classList.toggle('off', !settings.enabled);
      for (const [key] of FIELDS) {
        const input = refs[id][key].input;
        if (document.activeElement !== input) input.value = settings.slots[id][key];
      }
      if (document.activeElement !== refs[id].sizeInput) refs[id].sizeInput.value = settings.slots[id].size ?? '';
      refs[id].sizeWarn.textContent = '';
      renderSlot(id);
    }
  }

  function renderCatalog() {
    const st = $('catalog-status');
    if (families.length) {
      st.textContent = `已检测到 ${families.length} 个字体族，更新于 ${new Date(catalog.updatedAt).toLocaleString('zh-CN')}。`;
    } else {
      st.textContent = '尚未检测到本机字体列表。在 Notion 页面中点击一下即可完成检测。';
      if (catalog && catalog.error) st.textContent += `（${catalog.error}）`;
    }
  }

  function combo(id, key, label) {
    const input = el('input', { type: 'text', id: `${id}-${key}`, autocomplete: 'off', spellcheck: false, placeholder: '留空表示不修改' });
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('aria-autocomplete', 'list');
    const list = el('ul', { className: 'list', hidden: true, role: 'listbox' });
    const warn = el('div', { className: 'warn' });
    let items = [];
    let active = -1;

    const setActive = (i) => {
      active = i;
      [...list.children].forEach((li, n) => li.classList.toggle('active', n === i));
      if (i >= 0) list.children[i].scrollIntoView({ block: 'nearest' });
    };
    const close = () => {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      active = -1;
    };
    const choose = (name) => {
      input.value = name;
      settings.slots[id][key] = name;
      close();
      renderSlot(id);
      persist();
    };
    const open = () => {
      const q = input.value.trim().toLowerCase();
      items = families.filter((f) => f.toLowerCase().includes(q)).slice(0, MAX_SUGGESTIONS);
      list.replaceChildren(...items.map((f) => {
        const li = el('li', { textContent: f, role: 'option' });
        li.style.fontFamily = `"${f.replace(/["\\]/g, '')}", sans-serif`;
        li.addEventListener('mousedown', (e) => { e.preventDefault(); choose(f); });
        return li;
      }));
      list.hidden = !items.length;
      input.setAttribute('aria-expanded', String(items.length > 0));
      active = -1;
    };

    input.addEventListener('input', () => {
      settings.slots[id][key] = input.value;
      open();
      renderSlot(id);
      persist();
    });
    input.addEventListener('focus', open);
    input.addEventListener('blur', close);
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
        close();
      }
    });

    refs[id][key] = { input, warn };
    return el('div', { className: 'field' },
      el('label', { htmlFor: input.id, textContent: label }),
      el('div', { className: 'combo' }, input, list),
      warn);
  }

  function sizeRow(id) {
    const spec = SIZE_SPEC[id];
    const input = el('input', { type: 'number', id: `${id}-size`, min: spec.min, max: spec.max, step: spec.step, placeholder: String(spec.notion) });
    const hint = el('span', { className: 'muted size-hint' });
    const warn = el('div', { className: 'warn' });
    const range = `范围 ${spec.min}–${spec.max}${spec.unit}`;
    input.addEventListener('input', () => {
      const raw = input.value.trim();
      const n = Number(raw);
      if (!raw) {
        settings.slots[id].size = null;
      } else if (!Number.isFinite(n) || n < spec.min || n > spec.max) {
        warn.textContent = range;
        return;
      } else {
        settings.slots[id].size = normalizeSize(id, n);
      }
      warn.textContent = '';
      renderSlot(id);
      persist();
    });
    input.addEventListener('blur', () => {
      warn.textContent = '';
      input.value = settings.slots[id].size ?? '';
      renderSlot(id);
      persist();
    });
    Object.assign(refs[id], { sizeInput: input, sizeHint: hint, sizeWarn: warn });
    return el('div', { className: 'size-row' },
      el('label', { htmlFor: input.id, textContent: '字号' }),
      el('div', { className: 'size-input' }, input, el('span', { textContent: spec.unit })),
      hint, warn);
  }

  function buildCards() {
    const host = $('cards');
    for (const id of SLOT_IDS) {
      refs[id] = {};
      const info = SLOTS[id];
      const preview = el('div', { className: 'preview', textContent: info.sample });
      const reset = el('button', { type: 'button', textContent: '恢复 Notion 默认' });
      reset.addEventListener('click', () => {
        settings.slots[id] = { latin: '', cjk: '', size: null };
        renderAll();
        persist();
      });
      const card = el('section', { className: 'card' },
        el('h2', { textContent: info.title }),
        el('p', { className: 'muted', textContent: info.desc }),
        el('div', { className: 'fields' }, ...FIELDS.map(([k, l]) => combo(id, k, l))),
        sizeRow(id),
        preview,
        el('div', { className: 'card-foot' }, reset));
      Object.assign(refs[id], { card, preview });
      host.append(card);
    }
  }

  function setIoMsg(text, isErr) {
    const m = $('io-msg');
    m.textContent = text;
    m.classList.toggle('err', !!isErr);
  }

  function bindIo() {
    const io = $('io');
    $('export').addEventListener('click', () => {
      io.value = JSON.stringify(normalizeSettings(settings), null, 2);
      setIoMsg('已生成当前设置。');
    });
    $('copy').addEventListener('click', async () => {
      if (!io.value) io.value = JSON.stringify(normalizeSettings(settings), null, 2);
      try {
        await navigator.clipboard.writeText(io.value);
        setIoMsg('已复制到剪贴板。');
      } catch (e) {
        io.focus();
        io.select();
        setIoMsg('无法自动复制，已选中全部内容，请按 Ctrl+C。', true);
      }
    });
    $('import').addEventListener('click', () => {
      let parsed;
      try {
        parsed = JSON.parse(io.value);
      } catch (e) {
        setIoMsg(`JSON 格式无效：${e.message}`, true);
        return;
      }
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        setIoMsg('JSON 格式无效：应为对象。', true);
        return;
      }
      settings = normalizeSettings(parsed);
      renderAll();
      persist();
      setIoMsg('已导入。');
    });
  }

  function applyCatalog(c) {
    catalog = c || null;
    families = (catalog && Array.isArray(catalog.families) ? catalog.families : []).filter((f) => typeof f === 'string');
    familySet = new Set(families.map((f) => f.toLowerCase()));
    renderCatalog();
    for (const id of SLOT_IDS) renderSlot(id);
  }

  async function init() {
    $('version').textContent = `v${chrome.runtime.getManifest().version}`;
    buildCards();
    bindIo();
    $('enabled').addEventListener('change', (e) => {
      settings.enabled = e.target.checked;
      renderAll();
      persist();
    });
    $('rescan').addEventListener('click', () => {
      chrome.storage.local.set({ catalogRequestAt: Date.now() });
      $('catalog-status').textContent = '已请求重新检测，请切换到 Notion 页面并点击一下。';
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
