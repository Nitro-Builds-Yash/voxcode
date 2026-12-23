/* VoxCode app shell: navigation rail, command palette (Ctrl/Cmd+K), theme, shared helpers. */
(function () {
  'use strict';
  // Read per request: the server injects window.VOXCODE_TOKEN after this script has loaded.
  const token = () => window.VOXCODE_TOKEN || '';
  const store = {
    get(k, d = '') { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } },
  };

  // Theme first, before paint, to avoid a flash.
  const preferred = window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  const applyTheme = (t) => { document.documentElement.dataset.theme = t; document.dispatchEvent(new CustomEvent('vx-theme', { detail: t })); };
  applyTheme(store.get('voxcode.theme', preferred));

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  async function api(path, options = {}) {
    const res = await fetch(path, { ...options, headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(token() ? { 'X-VoxCode-Token': token() } : {}), ...(options.headers || {}) } });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
    return res.json();
  }
  let toastEl;
  function toast(text, ms = 3200) {
    if (!toastEl) { toastEl = document.createElement('div'); toastEl.className = 'vx-toast'; toastEl.setAttribute('role', 'status'); document.body.appendChild(toastEl); }
    toastEl.textContent = text; toastEl.style.display = 'block'; clearTimeout(toastEl._h); toastEl._h = setTimeout(() => (toastEl.style.display = 'none'), ms);
  }
  const theme = () => document.documentElement.dataset.theme || 'dark';
  function toggleTheme() { const t = theme() === 'dark' ? 'light' : 'dark'; store.set('voxcode.theme', t); applyTheme(t); }

  window.vox = { api, esc, toast, store, theme, toggleTheme, repo: () => store.get('voxcode.repo'), setRepo: (r) => store.set('voxcode.repo', r) };

  const I = {
    ask: '<path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z"/><path d="M19 11a7 7 0 0 1-14 0M12 18v3"/>',
    crew: '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.4"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M15 14.5c3 0 5.5 2 5.5 5"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    map: '<circle cx="5.5" cy="6" r="2.2"/><circle cx="18.5" cy="6" r="2.2"/><circle cx="12" cy="18" r="2.2"/><circle cx="12" cy="10.5" r="1.6"/><path d="M7.5 7l3.3 2.6M16.5 7l-3.3 2.6M12 12.2V16"/>',
    review: '<path d="M4 5h16v11H8l-4 4z"/><path d="M8 10h8M8 13h5"/>',
    stats: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    flow: '<path d="M4 5h7v5H4zM13 14h7v5h-7z"/><path d="M11 7.5h2a3 3 0 0 1 3 3V14"/>',
    docs: '<path d="M7 3h8l4 4v14H7z"/><path d="M15 3v4h4M10 12h6M10 16h6"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    cmd: '<path d="M9 6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3z"/>',
    run: '<path d="M7 4v16l13-8z"/>',
    go: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  };
  const svg = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true">${I[k]}</svg>`;
  const PAGES = [
    { href: '/', icon: 'ask', label: 'Ask', hint: 'Voice and chat with your code' },
    { href: '/crew', icon: 'crew', label: 'Agent crew', hint: 'Multi-agent runs' },
    { href: '/flow', icon: 'flow', label: 'Flow', hint: 'Gated, test-first workflow' },
    { href: '/search', icon: 'search', label: 'Search playground', hint: 'Compare retrieval strategies' },
    { href: '/map', icon: 'map', label: 'Codebase map', hint: 'Interactive call graph' },
    { href: '/review', icon: 'review', label: 'Reviews', hint: 'Plan and patch review' },
  ];
  const here = location.pathname.replace(/\/+$/, '') || '/';
  const active = (href) => (href === '/' ? here === '/' : here === href || here.startsWith(href + '/'));

  function mountRail() {
    const nav = document.createElement('nav');
    nav.className = 'vx-rail'; nav.setAttribute('aria-label', 'VoxCode');
    nav.innerHTML = `<a class="vx-logo" href="/" aria-label="VoxCode home" style="border:0"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 10v4M8 6v12M12 9v6M16 4v16M20 10v4"/></svg></a>
      ${PAGES.map((p) => `<a href="${p.href}" class="${active(p.href) ? 'on' : ''}" aria-label="${p.label}"${active(p.href) ? ' aria-current="page"' : ''}>${svg(p.icon)}<span class="tip">${p.label}</span></a>`).join('')}
      <span class="grow"></span>
      <button type="button" id="vx-pal-btn" class="vx-hide-sm" aria-label="Command palette">${svg('cmd')}<span class="tip">Commands <span class="vx-kbd">Ctrl K</span></span></button>
      <a href="/docs" class="vx-hide-sm" aria-label="API docs">${svg('docs')}<span class="tip">API docs</span></a>
      <button type="button" id="vx-theme" aria-label="Toggle theme">${svg(theme() === 'dark' ? 'sun' : 'moon')}<span class="tip">Theme</span></button>`;
    document.body.prepend(nav);
    document.body.classList.add('vx-shell');
    nav.querySelector('#vx-theme').onclick = toggleTheme;
    nav.querySelector('#vx-pal-btn').onclick = () => palette.open();
    document.addEventListener('vx-theme', (e) => { nav.querySelector('#vx-theme').innerHTML = `${svg(e.detail === 'dark' ? 'sun' : 'moon')}<span class="tip">Theme</span>`; });
  }

  // ---------------------------------------------------------------- palette
  const palette = (() => {
    let bg, input, list, items = [], sel = 0, recent = null;
    function build() {
      bg = document.createElement('div'); bg.className = 'vx-pal-bg';
      bg.innerHTML = `<div class="vx-pal" role="dialog" aria-modal="true" aria-label="Command palette"><input type="text" placeholder="Type a command, a question, or a page…" aria-label="Command"><ul role="listbox"></ul>
        <div class="foot"><span><span class="vx-kbd">↑↓</span> move</span><span><span class="vx-kbd">Enter</span> run</span><span><span class="vx-kbd">Esc</span> close</span></div></div>`;
      document.body.appendChild(bg);
      input = bg.querySelector('input'); list = bg.querySelector('ul');
      bg.addEventListener('mousedown', (e) => { if (e.target === bg) close(); });
      input.addEventListener('input', () => { sel = 0; draw(); });
      input.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowDown') { sel = Math.min(items.length - 1, sel + 1); draw(); e.preventDefault(); }
        else if (e.key === 'ArrowUp') { sel = Math.max(0, sel - 1); draw(); e.preventDefault(); }
        else if (e.key === 'Enter') { const it = items[sel]; if (it) { close(); it.run(); } e.preventDefault(); }
        else if (e.key === 'Escape') close();
      });
    }
    async function loadRecent() {
      const [runs, reviews] = await Promise.all([api('/crews?limit=6').catch(() => []), api('/reviews').catch(() => [])]);
      recent = [
        ...runs.map((r) => ({ group: 'Recent crew runs', icon: 'crew', label: r.task, hint: r.status, run: () => (location.href = `/crew/${r.id}`) })),
        ...(Array.isArray(reviews) ? reviews : []).slice(0, 4).map((r) => ({ group: 'Recent reviews', icon: 'review', label: r.title, hint: r.status || r.kind, run: () => (location.href = `/review/${r.id}`) })),
      ];
      if (bg.classList.contains('open')) draw();
    }
    function commands(q) {
      const out = [];
      if (q) {
        const e = encodeURIComponent(q);
        out.push(
          { group: 'Do it', icon: 'ask', label: `Ask “${q}”`, hint: 'Ask', run: () => (location.href = `/?q=${e}`) },
          { group: 'Do it', icon: 'run', label: `Run the crew on “${q}”`, hint: 'Crew', run: () => (location.href = `/crew?task=${e}`) },
          { group: 'Do it', icon: 'search', label: `Search code for “${q}”`, hint: 'Playground', run: () => (location.href = `/search?q=${e}`) },
          { group: 'Do it', icon: 'map', label: `Find “${q}” on the map`, hint: 'Map', run: () => (location.href = `/map?q=${e}`) },
        );
      }
      out.push(...PAGES.map((p) => ({ group: 'Go to', icon: p.icon, label: p.label, hint: p.hint, run: () => (location.href = p.href) })));
      out.push(
        { group: 'Go to', icon: 'stats', label: 'Crew insights', hint: 'Cost and outcomes', run: () => (location.href = '/crew#insights') },
        { group: 'Go to', icon: 'docs', label: 'API docs', hint: '/docs', run: () => (location.href = '/docs') },
        { group: 'Settings', icon: theme() === 'dark' ? 'sun' : 'moon', label: `Switch to ${theme() === 'dark' ? 'light' : 'dark'} theme`, hint: 'Theme', run: toggleTheme },
      );
      if (recent) out.push(...recent);
      if (!q) return out;
      const terms = q.toLowerCase().split(/\s+/);
      return out.filter((it) => it.group === 'Do it' || terms.every((t) => (it.label + ' ' + it.hint).toLowerCase().includes(t)));
    }
    function draw() {
      items = commands(input.value.trim());
      let last = '', html = '';
      items.forEach((it, i) => {
        if (it.group !== last) { html += `<li class="grp">${esc(it.group)}</li>`; last = it.group; }
        html += `<li class="it ${i === sel ? 'sel' : ''}" role="option" aria-selected="${i === sel}" data-i="${i}"><span class="ic">${svg(it.icon)}</span><span class="t">${esc(it.label)}</span><span class="h">${esc(it.hint || '')}</span></li>`;
      });
      list.innerHTML = html || '<li class="grp">No matches</li>';
      list.querySelectorAll('li.it').forEach((li) => {
        li.onmouseenter = () => { sel = +li.dataset.i; list.querySelectorAll('li.it').forEach((x) => x.classList.toggle('sel', x === li)); };
        li.onclick = () => { const it = items[+li.dataset.i]; close(); it.run(); };
      });
      const s = list.querySelector('li.sel'); if (s) s.scrollIntoView({ block: 'nearest' });
    }
    function open() { if (!bg) build(); bg.classList.add('open'); input.value = ''; sel = 0; draw(); input.focus(); loadRecent(); }
    function close() { if (bg) bg.classList.remove('open'); }
    return { open, close };
  })();
  window.vox.palette = palette;

  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); palette.open(); }
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mountRail); else mountRail();
})();
