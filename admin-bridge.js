(function () {
  'use strict';

  const HOST = window.location.hostname;
  const IS_LOCAL_API = HOST === 'howlingoracle.cc' || HOST === 'localhost' || HOST === '127.0.0.1';
  const API_ENABLED = IS_LOCAL_API;
  const API_BASE = '/mi-heroes/api';
  const TOKEN_KEY = 'mi_admin_token';
  const ADMIN_UI_KEY = 'mi_admin_ui';
  const IS_ADMIN_PAGE = /(?:^|\/)admin(?:\/|$)/.test(window.location.pathname);
  const IS_SUBPAGE = !!document.querySelector('script[data-hero]') || IS_ADMIN_PAGE;
  const STATIC_JSON_FALLBACK = IS_SUBPAGE ? '../data/heroes.json' : 'data/heroes.json';

  let cachedHeroes = null;
  let isAuthed = false;
  let activeSlug = '';
  let drawerMounted = false;
  const updateListeners = [];

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatRichInline(str) {
    return escapeHtml(str).replace(
      /&lt;(\/?(?:b|strong|i|em)|br\s*\/?)&gt;/gi,
      (_, tag) => `<${tag.toLowerCase()}>`
    );
  }

  function showToast(msg, isError) {
    let el = document.getElementById('mi-admin-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'mi-admin-toast';
      el.style.cssText = [
        'position:fixed',
        'bottom:24px',
        'right:24px',
        'z-index:10050',
        'padding:12px 18px',
        'border-radius:12px',
        'font-family:Manrope,system-ui,sans-serif',
        'font-size:14px',
        'font-weight:700',
        'box-shadow:0 12px 32px rgba(0,0,0,0.55)',
        'transition:opacity 0.25s ease, transform 0.25s ease',
        'opacity:0',
        'transform:translateY(8px)',
        'pointer-events:none'
      ].join(';');
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.background = isError
      ? 'linear-gradient(135deg, #4b1220, #2a0a13)'
      : 'linear-gradient(135deg, #133128, #0c1f1a)';
    el.style.border = isError
      ? '1px solid rgba(255, 110, 130, 0.65)'
      : '1px solid rgba(86, 239, 198, 0.55)';
    el.style.color = isError ? '#ffc2cb' : '#c6fff0';
    el.style.opacity = '1';
    el.style.transform = 'translateY(0)';
    clearTimeout(el._timer);
    el._timer = setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateY(8px)';
    }, 2800);
  }

  function getStoredToken() {
    try { return sessionStorage.getItem(TOKEN_KEY) || ''; } catch (_) { return ''; }
  }

  function setStoredToken(tok) {
    try {
      if (tok) sessionStorage.setItem(TOKEN_KEY, tok);
      else sessionStorage.removeItem(TOKEN_KEY);
    } catch (_) {}
  }

  function hasAdminQueryParam() {
    try {
      return new URLSearchParams(window.location.search).get('admin') === '1';
    } catch (_) {
      return false;
    }
  }

  function setAdminUiFlag(enabled) {
    try {
      if (enabled) sessionStorage.setItem(ADMIN_UI_KEY, '1');
      else sessionStorage.removeItem(ADMIN_UI_KEY);
    } catch (_) {}
  }

  function isAdminUiEnabled() {
    try {
      if (hasAdminQueryParam()) {
        setAdminUiFlag(true);
        return true;
      }
      if (sessionStorage.getItem(ADMIN_UI_KEY) === '1') return true;
    } catch (_) {}
    return !!getStoredToken();
  }

  function syncAdminVisibility() {
    const visible = isAdminUiEnabled();
    if (document.body) {
      document.body.classList.toggle('mi-admin-visible', visible);
    }
    try {
      window.dispatchEvent(new CustomEvent('mi-admin-auth-change', {
        detail: { isAuthed, isAdminUiVisible: visible }
      }));
    } catch (_) {}
    return visible;
  }

  async function apiJson(url, opts) {
    const o = Object.assign({}, opts || {});
    const headers = Object.assign({}, o.headers || {});
    const tok = getStoredToken();
    if (tok && !headers['Authorization']) {
      headers['Authorization'] = `Bearer ${tok}`;
    }
    o.headers = headers;
    if (IS_LOCAL_API) o.credentials = 'same-origin';
    const res = await fetch(url, o);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `HTTP ${res.status}`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  async function checkAuth() {
    if (!API_ENABLED) {
      isAuthed = false;
      return false;
    }
    try {
      const data = await apiJson(`${API_BASE}/auth/me`);
      isAuthed = !!data.authenticated;
      if (!isAuthed) setStoredToken('');
    } catch (_) {
      isAuthed = false;
    }
    return isAuthed;
  }

  async function login(password) {
    const data = await apiJson(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password })
    });
    isAuthed = !!data.authenticated;
    if (data.token) setStoredToken(data.token);
    if (isAuthed) setAdminUiFlag(true);
    syncAdminVisibility();
    return isAuthed;
  }

  async function logout() {
    try {
      await apiJson(`${API_BASE}/auth/logout`, { method: 'POST' });
    } catch (_) {
      // ignore
    }
    setStoredToken('');
    setAdminUiFlag(false);
    isAuthed = false;
    syncAdminVisibility();
  }

  function mergeEditedFields(localHero, remoteHero) {
    if (!remoteHero || !remoteHero.isEdited) return localHero;
    const copy = Object.assign({}, localHero);
    const strFields = ['nameRu', 'tierBadge', 'teaser', 'roleSummary', 'verdictLead', 'verdictBody', 'updatedAt'];
    strFields.forEach(k => {
      if (typeof remoteHero[k] === 'string') copy[k] = remoteHero[k];
    });
    if (typeof remoteHero.hasGuide === 'boolean') copy.hasGuide = remoteHero.hasGuide;
    if (remoteHero.skillTexts && typeof remoteHero.skillTexts === 'object') {
      copy.skillTexts = Object.assign({}, copy.skillTexts || {}, remoteHero.skillTexts);
    }
    if (Array.isArray(remoteHero.pros)) copy.pros = remoteHero.pros.slice();
    if (Array.isArray(remoteHero.cons)) copy.cons = remoteHero.cons.slice();
    copy.isEdited = true;
    return copy;
  }

  async function fetchHeroes(force) {
    if (cachedHeroes && !force) return cachedHeroes;
    let baseList = [];
    try {
      const res = await fetch(STATIC_JSON_FALLBACK, { cache: 'no-cache' });
      if (res.ok) {
        const json = await res.json();
        baseList = Array.isArray(json) ? json : (json.heroes || []);
      }
    } catch (_) {
      // ignore
    }

    if (API_ENABLED) {
      try {
        const data = await apiJson(`${API_BASE}/heroes`);
        if (Array.isArray(data.heroes)) {
          if (!baseList.length) {
            cachedHeroes = data.heroes;
            return cachedHeroes;
          }
          const remoteMap = new Map(data.heroes.map(h => [h.slug, h]));
          cachedHeroes = baseList.map(localHero => mergeEditedFields(localHero, remoteMap.get(localHero.slug)));
          return cachedHeroes;
        }
      } catch (_) {
        // fallback to local static JSON when offline
      }
    }

    if (!baseList.length) throw new Error('Не удалось загрузить каталог героев');
    cachedHeroes = baseList;
    return cachedHeroes;
  }

  async function fetchHero(slug) {
    const all = await fetchHeroes();
    const localFound = all.find(h => h.slug === slug);
    if (localFound) return localFound;
    const data = await apiJson(`${API_BASE}/heroes/${encodeURIComponent(slug)}`);
    if (data.hero) return data.hero;
    throw new Error(`Герой "${slug}" не найден`);
  }

  async function saveHero(slug, patch) {
    const data = await apiJson(`${API_BASE}/heroes/${encodeURIComponent(slug)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch)
    });
    if (data.hero && cachedHeroes) {
      const idx = cachedHeroes.findIndex(h => h.slug === slug);
      if (idx !== -1) cachedHeroes[idx] = data.hero;
    }
    updateListeners.forEach(cb => {
      try { cb(data.hero); } catch (_) {}
    });
    return data.hero;
  }

  async function resetHero(slug) {
    const data = await apiJson(`${API_BASE}/heroes/${encodeURIComponent(slug)}/override`, {
      method: 'DELETE'
    });
    if (data.hero && cachedHeroes) {
      const idx = cachedHeroes.findIndex(h => h.slug === slug);
      if (idx !== -1) cachedHeroes[idx] = data.hero;
    }
    updateListeners.forEach(cb => {
      try { cb(data.hero); } catch (_) {}
    });
    return data.hero;
  }

  function getSkillText(hero, slotKey) {
    if (hero.skillTexts && typeof hero.skillTexts[slotKey] === 'string' && hero.skillTexts[slotKey].trim()) {
      return hero.skillTexts[slotKey];
    }
    const dbMap = { skill1: 'skill_2', skill2: 'skill_3', skill3: 'skill_4', ult: 'skill_1', relic: 'relic' };
    const dbSlot = dbMap[slotKey];
    const sk = (hero.skills || []).find(s => s.slot === dbSlot);
    if (!sk) return '';
    const ups = (sk.upgrades || []).map(u => `${u.level}: ${u.text}`).join('\n');
    return ups ? `${sk.description}\n\n${ups}` : (sk.description || '');
  }

  function applyStaticDomOverrides(hero) {
    if (!hero || !hero.isEdited) return;
    const setText = (attr, val) => {
      if (typeof val !== 'string' || !val.trim()) return;
      document.querySelectorAll(`[data-edit="${attr}"]`).forEach(el => {
        el.textContent = val;
      });
    };
    const setRichHtml = (attr, val) => {
      if (typeof val !== 'string' || !val.trim()) return;
      const html = formatRichInline(val);
      document.querySelectorAll(`[data-edit="${attr}"]`).forEach(el => {
        el.innerHTML = html;
      });
    };

    setText('nameRu', hero.nameRu);
    setText('tierBadge', hero.tierBadge);
    setRichHtml('roleSummary', hero.roleSummary);

    if (hero.skillTexts) {
      ['skill1', 'skill2', 'skill3', 'ult'].forEach(k => setRichHtml(k, hero.skillTexts[k]));
      if (typeof hero.skillTexts.relic === 'string' && hero.skillTexts.relic.trim()) {
        const relicWrap = document.querySelector('[data-edit="relic"]');
        if (relicWrap) {
          const parts = hero.skillTexts.relic.split(/\n\s*\n/).map(s => s.trim()).filter(Boolean);
          relicWrap.innerHTML = parts
            .map(p => `<div class="relic-paragraph-item">${formatRichInline(p)}</div>`)
            .join('');
        }
      }
    }

    if (typeof hero.verdictLead === 'string' || typeof hero.verdictBody === 'string') {
      const verdictBox = document.querySelector('[data-edit="verdict"]');
      if (verdictBox) {
        const lead = hero.verdictLead ? `<p class="verdict-lead">${formatRichInline(hero.verdictLead)}</p>` : '';
        const paras = (hero.verdictBody || '')
          .split(/\n\s*\n/)
          .map(s => s.trim())
          .filter(Boolean)
          .map(p => `<p>${formatRichInline(p)}</p>`)
          .join('');
        if (lead || paras) verdictBox.innerHTML = lead + paras;
      }
    }

    if (Array.isArray(hero.pros) && hero.pros.length) {
      const prosList = document.querySelector('[data-edit="pros"]');
      if (prosList) {
        prosList.innerHTML = hero.pros.map(item => `<li>• ${formatRichInline(item)}</li>`).join('');
      }
    }
    if (Array.isArray(hero.cons) && hero.cons.length) {
      const consList = document.querySelector('[data-edit="cons"]');
      if (consList) {
        consList.innerHTML = hero.cons.map(item => `<li>• ${formatRichInline(item)}</li>`).join('');
      }
    }
  }

  function mountDrawer() {
    if (drawerMounted) return;
    drawerMounted = true;

    const style = document.createElement('style');
    style.textContent = `
      .mi-admin-backdrop {
        position: fixed;
        inset: 0;
        z-index: 10000;
        background: rgba(5, 3, 10, 0.72);
        backdrop-filter: blur(6px);
        display: none;
        justify-content: flex-end;
      }
      .mi-admin-backdrop.open { display: flex; }
      .mi-admin-drawer {
        width: min(560px, 100vw);
        height: 100vh;
        background: linear-gradient(180deg, #130b1c 0%, #0a0610 100%);
        border-left: 1px solid rgba(242, 207, 120, 0.4);
        box-shadow: -16px 0 48px rgba(0, 0, 0, 0.85);
        display: flex;
        flex-direction: column;
        color: #f6eef8;
        font-family: Manrope, system-ui, sans-serif;
      }
      .mi-admin-head {
        padding: 18px 22px;
        border-bottom: 1px solid rgba(242, 207, 120, 0.25);
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }
      .mi-admin-title {
        font-family: 'Cormorant Garamond', Georgia, serif;
        font-size: 1.55rem;
        font-weight: 700;
        color: #ffe699;
      }
      .mi-admin-close {
        background: rgba(255,255,255,0.06);
        border: 1px solid rgba(242, 207, 120, 0.35);
        color: #ffe699;
        width: 34px;
        height: 34px;
        border-radius: 50%;
        cursor: pointer;
        font-size: 1.1rem;
      }
      .mi-admin-body {
        padding: 18px 22px 26px;
        overflow-y: auto;
        flex: 1;
        display: flex;
        flex-direction: column;
        gap: 14px;
      }
      .mi-field {
        display: flex;
        flex-direction: column;
        gap: 6px;
      }
      .mi-field label {
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.9px;
        font-weight: 700;
        color: #f2cf78;
      }
      .mi-input, .mi-select, .mi-textarea {
        width: 100%;
        background: rgba(8, 5, 14, 0.88);
        border: 1px solid rgba(242, 207, 120, 0.3);
        border-radius: 10px;
        padding: 10px 12px;
        color: #f6eef8;
        font-family: inherit;
        font-size: 0.9rem;
        line-height: 1.5;
      }
      .mi-textarea { min-height: 76px; resize: vertical; }
      .mi-input:focus, .mi-select:focus, .mi-textarea:focus {
        outline: none;
        border-color: #ffe699;
        box-shadow: 0 0 0 2px rgba(242, 207, 120, 0.2);
      }
      .mi-check-row {
        display: flex;
        align-items: center;
        gap: 10px;
        background: rgba(242, 207, 120, 0.08);
        border: 1px solid rgba(242, 207, 120, 0.25);
        border-radius: 10px;
        padding: 10px 12px;
        cursor: pointer;
        font-size: 0.88rem;
        font-weight: 600;
      }
      .mi-admin-actions {
        padding: 14px 22px;
        border-top: 1px solid rgba(242, 207, 120, 0.25);
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        background: rgba(10, 6, 16, 0.96);
      }
      .mi-btn {
        padding: 10px 16px;
        border-radius: 10px;
        border: 1px solid rgba(242, 207, 120, 0.45);
        background: rgba(28, 16, 40, 0.85);
        color: #ffe699;
        font-family: inherit;
        font-size: 0.85rem;
        font-weight: 700;
        cursor: pointer;
        transition: all 0.2s ease;
      }
      .mi-btn:hover { background: rgba(242, 207, 120, 0.2); }
      .mi-btn-primary {
        background: linear-gradient(135deg, #f2cf78, #c49234);
        color: #130b1c;
        border-color: #ffe699;
        flex: 1;
      }
      .mi-btn-primary:hover { filter: brightness(1.08); background: linear-gradient(135deg, #ffe699, #d4982f); }
      .mi-btn-danger {
        border-color: rgba(224, 82, 99, 0.55);
        color: #ff9eab;
      }
      .mi-admin-hint {
        font-size: 0.8rem;
        color: #b7a7c2;
        line-height: 1.5;
      }
      .mi-nav-edit-btn {
        margin-left: 6px;
      }
    `;
    document.head.appendChild(style);

    const backdrop = document.createElement('div');
    backdrop.id = 'mi-admin-backdrop';
    backdrop.className = 'mi-admin-backdrop';
    backdrop.innerHTML = `
      <aside class="mi-admin-drawer" role="dialog" aria-label="Редактор гайдов">
        <div class="mi-admin-head">
          <div class="mi-admin-title">✏️ Редактор текстов</div>
          <button type="button" class="mi-admin-close" id="miAdminCloseBtn" title="Закрыть">✕</button>
        </div>
        <div class="mi-admin-body" id="miAdminBody"></div>
        <div class="mi-admin-actions" id="miAdminActions"></div>
      </aside>
    `;
    document.body.appendChild(backdrop);

    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) closeDrawer();
    });
    document.getElementById('miAdminCloseBtn').addEventListener('click', closeDrawer);
  }

  function closeDrawer() {
    const backdrop = document.getElementById('mi-admin-backdrop');
    if (backdrop) backdrop.classList.remove('open');
  }

  async function renderDrawerContent(targetSlug) {
    const body = document.getElementById('miAdminBody');
    const actions = document.getElementById('miAdminActions');
    if (!body || !actions) return;

    body.innerHTML = '<div class="mi-admin-hint">Загрузка...</div>';
    actions.innerHTML = '';

    await checkAuth();

    if (!isAuthed) {
      body.innerHTML = `
        <p class="mi-admin-hint">Введите пароль администратора, чтобы редактировать имена, описания умений, реликвию и вердикт прямо на сайте. Все изменения сохраняются на сервере.</p>
        <div class="mi-field">
          <label for="miAdminPassInput">Пароль администратора</label>
          <input type="password" id="miAdminPassInput" class="mi-input" placeholder="Введите пароль...">
        </div>
        <div id="miLoginError" class="mi-admin-hint" style="color:#ff94a2;display:none;"></div>
      `;
      actions.innerHTML = `<button type="button" class="mi-btn mi-btn-primary" id="miLoginSubmitBtn">Войти в редактор</button>`;

      const passInput = document.getElementById('miAdminPassInput');
      const errBox = document.getElementById('miLoginError');
      const doLogin = async () => {
        try {
          errBox.style.display = 'none';
          await login(passInput.value);
          showToast('Вход выполнен');
          renderDrawerContent(targetSlug);
        } catch (err) {
          errBox.textContent = err.message || 'Ошибка входа';
          errBox.style.display = 'block';
        }
      };
      document.getElementById('miLoginSubmitBtn').addEventListener('click', doLogin);
      passInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') doLogin(); });
      setTimeout(() => passInput.focus(), 50);
      return;
    }

    const heroes = await fetchHeroes(true);
    if (!targetSlug || !heroes.some(h => h.slug === targetSlug)) {
      targetSlug = heroes[0] ? heroes[0].slug : '';
    }
    activeSlug = targetSlug;
    const hero = heroes.find(h => h.slug === activeSlug) || heroes[0];
    if (!hero) {
      body.innerHTML = '<div class="mi-admin-hint">Список героев пуст.</div>';
      return;
    }

    const sorted = [...heroes].sort((a, b) => (a.nameRu || a.nameEn).localeCompare(b.nameRu || b.nameEn, 'ru'));
    const optionsHtml = sorted.map(h =>
      `<option value="${escapeHtml(h.slug)}" ${h.slug === hero.slug ? 'selected' : ''}>${escapeHtml(h.nameRu || h.nameEn)} (${escapeHtml(h.nameEn)})${h.hasGuide ? ' ★' : ''}</option>`
    ).join('');

    body.innerHTML = `
      <div class="mi-field">
        <label for="miHeroSelect">Персонаж</label>
        <select id="miHeroSelect" class="mi-select">${optionsHtml}</select>
      </div>
      <label class="mi-check-row">
        <input type="checkbox" id="miEditHasGuide" ${hero.hasGuide ? 'checked' : ''}>
        <span>Отмечать как «Полный гайд» (золотая метка на карте)</span>
      </label>
      <div class="mi-field">
        <label for="miEditNameRu">Имя (RU)</label>
        <input type="text" id="miEditNameRu" class="mi-input" value="${escapeHtml(hero.nameRu || hero.nameEn)}">
      </div>
      <div class="mi-field">
        <label for="miEditTierBadge">Тир / Плашка роли</label>
        <input type="text" id="miEditTierBadge" class="mi-input" value="${escapeHtml(hero.tierBadge || '')}" placeholder="Например: PvE S · Релик +30">
      </div>
      <div class="mi-field">
        <label for="miEditTeaser">Короткое описание (оборот карты)</label>
        <textarea id="miEditTeaser" class="mi-textarea">${escapeHtml(hero.teaser || '')}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditRoleSummary">Роль и стратегическое назначение</label>
        <textarea id="miEditRoleSummary" class="mi-textarea">${escapeHtml(hero.roleSummary || '')}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditSkill1">Скил 1</label>
        <textarea id="miEditSkill1" class="mi-textarea">${escapeHtml(getSkillText(hero, 'skill1'))}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditSkill2">Скил 2</label>
        <textarea id="miEditSkill2" class="mi-textarea">${escapeHtml(getSkillText(hero, 'skill2'))}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditSkill3">Скил 3</label>
        <textarea id="miEditSkill3" class="mi-textarea">${escapeHtml(getSkillText(hero, 'skill3'))}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditUlt">Ульта</label>
        <textarea id="miEditUlt" class="mi-textarea">${escapeHtml(getSkillText(hero, 'ult'))}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditRelic">Релик (абзацы через пустую строку)</label>
        <textarea id="miEditRelic" class="mi-textarea">${escapeHtml(getSkillText(hero, 'relic'))}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditVerdictLead">Вывод — главная мысль</label>
        <textarea id="miEditVerdictLead" class="mi-textarea">${escapeHtml(hero.verdictLead || '')}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditVerdictBody">Вывод — подробный разбор (абзацы через пустую строку)</label>
        <textarea id="miEditVerdictBody" class="mi-textarea">${escapeHtml(hero.verdictBody || '')}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditPros">Сильные стороны (по одной с новой строки)</label>
        <textarea id="miEditPros" class="mi-textarea">${escapeHtml((hero.pros || []).join('\n'))}</textarea>
      </div>
      <div class="mi-field">
        <label for="miEditCons">Ограничения и слабости (по одной с новой строки)</label>
        <textarea id="miEditCons" class="mi-textarea">${escapeHtml((hero.cons || []).join('\n'))}</textarea>
      </div>
    `;

    actions.innerHTML = `
      <button type="button" class="mi-btn mi-btn-primary" id="miSaveBtn">💾 Сохранить</button>
      <button type="button" class="mi-btn mi-btn-danger" id="miResetBtn" title="Удалить пользовательские правки для этого героя">↩️ Сбросить</button>
      <button type="button" class="mi-btn" id="miLogoutBtn">Выйти</button>
    `;

    document.getElementById('miHeroSelect').addEventListener('change', (e) => {
      renderDrawerContent(e.target.value);
    });

    document.getElementById('miSaveBtn').addEventListener('click', async () => {
      const btn = document.getElementById('miSaveBtn');
      btn.disabled = true;
      btn.textContent = 'Сохранение...';
      try {
        const patch = {
          hasGuide: document.getElementById('miEditHasGuide').checked,
          nameRu: document.getElementById('miEditNameRu').value,
          tierBadge: document.getElementById('miEditTierBadge').value,
          teaser: document.getElementById('miEditTeaser').value,
          roleSummary: document.getElementById('miEditRoleSummary').value,
          skillTexts: {
            skill1: document.getElementById('miEditSkill1').value,
            skill2: document.getElementById('miEditSkill2').value,
            skill3: document.getElementById('miEditSkill3').value,
            ult: document.getElementById('miEditUlt').value,
            relic: document.getElementById('miEditRelic').value
          },
          verdictLead: document.getElementById('miEditVerdictLead').value,
          verdictBody: document.getElementById('miEditVerdictBody').value,
          pros: document.getElementById('miEditPros').value.split('\n').map(s => s.trim()).filter(Boolean),
          cons: document.getElementById('miEditCons').value.split('\n').map(s => s.trim()).filter(Boolean)
        };
        const updated = await saveHero(activeSlug, patch);
        applyStaticDomOverrides(updated);
        showToast('Сохранено на сервер!');
      } catch (err) {
        if (err.status === 401) {
          isAuthed = false;
          renderDrawerContent(activeSlug);
        }
        showToast(err.message || 'Ошибка сохранения', true);
      } finally {
        btn.disabled = false;
        btn.textContent = '💾 Сохранить';
      }
    });

    document.getElementById('miResetBtn').addEventListener('click', async () => {
      try {
        await resetHero(activeSlug);
        showToast('Правки сброшены');
        if (document.currentScript || document.querySelector('script[data-hero]')) {
          window.location.reload();
        } else {
          renderDrawerContent(activeSlug);
        }
      } catch (err) {
        showToast(err.message || 'Ошибка сброса', true);
      }
    });

    document.getElementById('miLogoutBtn').addEventListener('click', async () => {
      await logout();
      showToast('Вышли из админки');
      if (document.body && !document.body.hasAttribute('data-admin-page')) {
        closeDrawer();
      } else {
        renderDrawerContent(activeSlug);
      }
    });
  }

  async function openDrawer(slug) {
    mountDrawer();
    document.getElementById('mi-admin-backdrop').classList.add('open');
    await renderDrawerContent(slug);
  }

  function onUpdate(cb) {
    if (typeof cb === 'function') updateListeners.push(cb);
  }

  window.MIAdmin = {
    checkAuth,
    login,
    logout,
    isAdminUiEnabled,
    syncAdminVisibility,
    fetchHeroes,
    fetchHero,
    saveHero,
    resetHero,
    openDrawer,
    closeDrawer,
    onUpdate,
    getSkillText,
    formatRichInline,
    applyStaticDomOverrides,
    showToast
  };

  syncAdminVisibility();

  // Auto-wire static hero guide pages (/mazu/ and /yaoji/) and ?admin=1 shortcut
  const scriptEl = document.currentScript || document.querySelector('script[data-hero]');
  const staticHeroSlug = scriptEl && scriptEl.getAttribute('data-hero');

  function onDomReady() {
    syncAdminVisibility();
    if (staticHeroSlug) {
      const editBtn = document.getElementById('adminEditBtn');
      if (editBtn) {
        editBtn.addEventListener('click', () => openDrawer(staticHeroSlug));
      }
      if (API_ENABLED) {
        fetchHero(staticHeroSlug)
          .then(hero => applyStaticDomOverrides(hero))
          .catch(() => {});
      }
    }
    if (hasAdminQueryParam() && !IS_ADMIN_PAGE) {
      let targetSlug = staticHeroSlug;
      if (!targetSlug) {
        try {
          targetSlug = new URLSearchParams(window.location.search).get('id') || 'mazu';
        } catch (_) {
          targetSlug = 'mazu';
        }
      }
      openDrawer(targetSlug);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', onDomReady);
  } else {
    onDomReady();
  }
})();
