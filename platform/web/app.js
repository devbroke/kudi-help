// Straylink closed workspace. Plain JS, no third-party code, no tracking.
// Text from the server is always inserted as text, never as HTML.
(() => {
  'use strict';
  const LANGS = ['en', 'ka', 'ru'];
  let lang = LANGS.includes(localStorage.getItem('lang')) ? localStorage.getItem('lang') : 'en';
  let me = null;
  const main = document.getElementById('main');
  const t = (k) => (window.I18N[lang] && window.I18N[lang][k]) || window.I18N.en[k] || k;

  // h('tag', {attrs}, ...children): children are strings (as text) or nodes.
  function h(tag, attrs = {}, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) el.setAttribute(k, v === true ? '' : v);
    }
    for (const c of children.flat()) if (c != null) el.append(c instanceof Node ? c : String(c));
    return el;
  }

  function toast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => { el.hidden = true; }, 3500);
  }

  async function api(path, body) {
    const res = await fetch(`api/${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'same-origin',
      cache: 'no-store',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = res.status === 429 ? t('rateLimited') : res.status === 403 ? t('notAllowed')
        : data.error === 'taken' ? t('taken') : (data.message || t('error'));
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function form(fields, submitLabel, onSubmit) {
    const f = h('form', { class: 'card' }, fields, h('button', { type: 'submit' }, submitLabel));
    f.addEventListener('submit', async (e) => {
      e.preventDefault();
      try { await onSubmit(Object.fromEntries(new FormData(f))); } catch (err) { toast(err.message); }
    });
    return f;
  }

  const field = (name, label, attrs = {}) => h('label', {}, label, h('input', { name, required: true, autocomplete: 'off', ...attrs }));

  function showKey(key) {
    main.replaceChildren(h('div', { class: 'card' },
      h('p', { class: 'warn' }, t('keyOnce')),
      h('p', { class: 'key' }, key),
      h('div', { class: 'row' },
        h('button', { type: 'button', class: 'secondary', onclick: () => navigator.clipboard.writeText(key).then(() => toast(t('copied'))) }, t('copy')),
        h('button', { type: 'button', onclick: () => start() }, t('saved')))));
  }

  function viewAuth() {
    main.replaceChildren(
      h('p', { class: 'muted' }, t('welcome')),
      h('h2', {}, t('signIn')),
      form([field('access_key', t('accessKey'), { type: 'password' })], t('signIn'), async (d) => { await api('login', d); start(); }),
      h('h2', {}, t('haveInvite')),
      form([field('token', t('inviteToken')), field('pseudonym', t('pseudonym'), { minlength: 2, maxlength: 40 })], t('join'),
        async (d) => showKey((await api('redeem', d)).access_key)),
      h('h2', {}, t('register')),
      form([field('pseudonym', t('pseudonym'), { minlength: 2, maxlength: 40 })], t('create'),
        async (d) => showKey((await api('register', d)).access_key)),
    );
  }

  function profileCard() {
    return h('div', { class: 'card small' },
      h('div', {}, `${me.pseudonym} · ${t('tier')}: ${t('tier' + me.tier)}`),
      me.zones.length ? h('div', {}, `${t('zones')}: ${me.zones.join(', ')}`) : null,
      me.cities.length ? h('div', {}, `${t('cities')}: ${me.cities.join(', ')}`) : null);
  }

  async function viewCases() {
    const cases = await api('cases');
    const list = cases.length ? cases.map((c) => {
      const pointBox = h('div');
      const actions = [];
      if (c.can_see_point) {
        actions.push(h('button', { type: 'button', onclick: async () => {
          try {
            const p = await api(`cases/${c.id}/point`);
            const coords = `${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}`;
            pointBox.replaceChildren(
              h('p', { class: 'warn small' }, t('pointWarn')),
              h('p', { class: 'key' }, coords),
              h('div', { class: 'row' },
                // geo: opens the device's own map app; no request to any web service.
                h('a', { href: `geo:${p.lat},${p.lon}` }, t('openMap')),
                h('button', { type: 'button', class: 'secondary', onclick: () => navigator.clipboard.writeText(coords).then(() => toast(t('copied'))) }, t('copy'))));
          } catch (err) { toast(err.message); }
        } }, t('showPoint')));
      }
      if (!c.mine && c.status === 'open' && me.tier >= 2) {
        actions.push(h('button', { type: 'button', class: 'secondary', onclick: async () => {
          try { await api(`cases/${c.id}/confirm`, {}); toast(t('confirm')); } catch (err) { toast(err.message); }
        } }, t('confirm')));
      }
      if (c.status === 'open' && (c.mine || me.tier >= 2)) {
        actions.push(h('button', { type: 'button', class: 'secondary', onclick: async () => {
          try { await api(`cases/${c.id}/close`, {}); route(); } catch (err) { toast(err.message); }
        } }, t('close')));
      }
      return h('div', { class: 'card' },
        h('div', {}, h('strong', {}, c.zone_id), ` · ${t(c.species)} · ${t(c.status)} · ${c.created_on}`),
        h('div', { class: 'row' }, actions), pointBox);
    }) : [h('p', { class: 'muted' }, t('noCases'))];
    main.replaceChildren(profileCard(), ...list);
  }

  async function viewNew() {
    const zones = (await api('zones')).map((z) => z.id);
    const lat = field('lat', t('lat'), { inputmode: 'decimal' });
    const lon = field('lon', t('lon'), { inputmode: 'decimal' });
    const locate = h('button', { type: 'button', class: 'secondary', onclick: () => {
      navigator.geolocation.getCurrentPosition(
        (pos) => { lat.querySelector('input').value = pos.coords.latitude.toFixed(5); lon.querySelector('input').value = pos.coords.longitude.toFixed(5); },
        () => toast(t('error')), { enableHighAccuracy: true, timeout: 15000 });
    } }, t('useLocation'));
    main.replaceChildren(
      h('p', { class: 'muted' }, t('newCaseNote')),
      form([
        h('label', {}, t('zone'), h('select', { name: 'zone' }, zones.map((z) => h('option', { value: z }, z)))),
        h('label', {}, t('species'), h('select', { name: 'species' }, h('option', { value: 'dog' }, t('dog')), h('option', { value: 'cat' }, t('cat')))),
        lat, lon, h('p', {}, locate),
      ], t('save'), async (d) => { await api('cases', d); toast(t('savedCase')); location.hash = '#cases'; }));
  }

  async function viewInvite() {
    const zones = (await api('zones')).map((z) => z.id);
    const out = h('div');
    const tierOptions = [1, 2, 3].filter((n) => n <= me.tier).map((n) => h('option', { value: n }, t('tier' + n)));
    main.replaceChildren(
      h('h2', {}, t('createInvite')),
      form([
        h('label', {}, t('inviteTier'), h('select', { name: 'tier' }, tierOptions)),
        h('label', {}, t('inviteZones'), h('select', { name: 'zones', multiple: true, size: 6 }, zones.map((z) => h('option', { value: z }, z)))),
        me.tier >= 3 ? field('cities', t('inviteCities'), { required: false, placeholder: me.cities.join(', ') }) : null,
      ], t('createInvite'), async () => {
        const f = main.querySelector('form');
        const zonesSel = [...f.querySelector('[name=zones]').selectedOptions].map((o) => o.value);
        const citiesRaw = f.querySelector('[name=cities]')?.value || '';
        const { token } = await api('invitations', {
          tier: Number(f.querySelector('[name=tier]').value), zones: zonesSel,
          cities: citiesRaw.split(',').map((s) => s.trim()).filter(Boolean),
        });
        out.replaceChildren(h('div', { class: 'card' }, h('p', { class: 'small' }, t('inviteCode')), h('p', { class: 'key' }, token)));
      }),
      out,
      h('h2', {}, t('vouch')),
      form([field('token', t('inviteToken'))], t('vouch'), async (d) => { await api('vouch', d); toast(t('vouchDone')); }),
      me.tier >= 3 ? h('h2', {}, t('revoke')) : null,
      me.tier >= 3 ? form([field('member_id', t('memberId'))], t('revoke'), async (d) => {
        const r = await api('revoke', d); toast(`${t('revoked')}: ${r.revoked}`);
      }) : null,
    );
  }

  async function viewAlerts() {
    const alerts = await api('alerts');
    main.replaceChildren(alerts.length
      ? h('table', {}, h('tr', {}, h('th', {}, t('who')), h('th', {}, t('reason')), h('th', {}, t('when'))),
        alerts.map((a) => h('tr', {}, h('td', {}, a.pseudonym), h('td', {}, a.reason), h('td', {}, a.raised_at.slice(0, 16).replace('T', ' ')))))
      : h('p', { class: 'muted' }, t('noAlerts')));
  }

  function renderChrome() {
    document.documentElement.lang = lang;
    document.getElementById('lang').value = lang;
    for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t);
    const nav = document.getElementById('nav');
    nav.hidden = !me;
    for (const el of nav.querySelectorAll('[data-min-tier]')) el.hidden = !me || me.tier < Number(el.dataset.minTier);
  }

  async function route() {
    renderChrome();
    if (!me) return viewAuth();
    const views = { '#cases': viewCases, '#new': viewNew, '#invite': viewInvite, '#alerts': viewAlerts };
    try { await (views[location.hash] || viewCases)(); } catch (err) {
      if (err.status === 401) { me = null; return route(); }
      toast(err.message);
    }
  }

  async function start() {
    try { me = await api('me'); } catch { me = null; }
    if (me && !location.hash) location.hash = '#cases';
    route();
  }

  document.getElementById('lang').addEventListener('change', (e) => {
    lang = e.target.value;
    localStorage.setItem('lang', lang);
    route();
  });
  document.getElementById('logout').addEventListener('click', async () => { await api('logout', {}); me = null; location.hash = ''; route(); });
  window.addEventListener('hashchange', route);
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
  start();
})();
