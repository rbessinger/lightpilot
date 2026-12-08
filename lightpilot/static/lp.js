// LightPilot shared page chrome: view switcher and light / dark theme.
// Every page loads this. Inside the combined view's frames it only applies the theme.
(function () {
  const KEY = 'lp-theme';
  const read = () => { try { return localStorage.getItem(KEY) || 'dark'; } catch (e) { return 'dark'; } };
  const mq = window.matchMedia ? matchMedia('(prefers-color-scheme: light)') : null;
  function apply(mode) {
    const light = mode === 'light';
    document.documentElement.dataset.theme = light ? 'light' : 'dark';
    document.documentElement.dataset.themeMode = mode;
    const b = document.getElementById('lpTheme');
    if (b) { b.textContent = light ? '\u2600\uFE0E Light' : '\u263E Dark'; b.title = light ? 'Switch to dark mode' : 'Switch to light mode'; }
  }
  apply(read());
  if (mq && mq.addEventListener) mq.addEventListener('change', () => apply(read()));
  window.addEventListener('storage', e => { if (e.key === KEY) apply(read()); });

  const css = `
  html[data-theme=light] { color-scheme: light; --bg:#f3f3f6; --card:#ffffff; --card2:#f0f0f5; --line:#d9d9e2; --text:#14141b; --dim:#5d5d6c; }
  html[data-theme=light] body { background:var(--bg); color:var(--text); }
  html[data-theme=light] input, html[data-theme=light] select, html[data-theme=light] textarea { background:#fff !important; color:var(--text) !important; border-color:var(--line) !important; }
  html[data-theme=light] [style*="#0f0f14"], html[data-theme=light] [style*="#16161d"] { background:var(--card2) !important; color:var(--text) !important; }
  html[data-theme=light] .np, html[data-theme=light] .nowcard, html[data-theme=light] .panel, html[data-theme=light] .pset, html[data-theme=light] .card { background:var(--card); }
  html[data-theme=light] aside, html[data-theme=light] header { background:var(--card); }
  html[data-theme=light] .ltabs button.on { color:#fff; }
  html[data-theme=light] .meter, html[data-theme=light] .meter i + * { background:var(--card2); }
  html[data-theme=light] button:not(.on):not(.primary):not(.go):not(.arm):not(.fire):not(.stopall):not(.pick),
  html[data-theme=light] .seg button:not(.on), html[data-theme=light] a.btn.alt, html[data-theme=light] .upd button.ghost {
    background:var(--card2); color:var(--text); border-color:var(--line); }
  html[data-theme=light] .fx.sel, html[data-theme=light] .lib div:hover, html[data-theme=light] .lib div.sel { background:#ffecef; }
  html[data-theme=light] .fx .nm, html[data-theme=light] .fx { color:var(--text); }
  html[data-theme=light] .kbadge { background:#e6e6ef; color:#3a3a48; }
  html[data-theme=light] .msg.err { background:#ffe8eb; color:#a3132b; border-color:#f3b5bf; }
  html[data-theme=light] .msg.ok { background:#e6f7ed; color:#146c38; border-color:#a9e2c0; }
  html[data-theme=light] .patch div { background:#ececf2; color:#8a8a99; }
  html[data-theme=light] .card { background:var(--card); border-color:var(--line); }
  html[data-theme=light] .url { background:var(--card2); color:var(--text); }
  html[data-theme=light] .warn { background:#fff4dc; border-color:#f0c96a; color:#7a5200; }
  html[data-theme=light] .arm { background:#fff1dc; color:#a05a00; }
  html[data-theme=light] .fire { background:#ffe8e8; color:#b01e1e; }
  html[data-theme=light] .np { background:var(--card); }
  html[data-theme=light] h1, html[data-theme=light] h2, html[data-theme=light] h3, html[data-theme=light] label, html[data-theme=light] b { color:inherit; }
  .lpback { position:fixed; left:8px; bottom:8px; z-index:60; font:600 13px -apple-system, system-ui, sans-serif; padding:8px 14px; border-radius:99px;
    border:1px solid var(--line, #2a2a35); background:var(--card, #16161d); color:var(--text, #f2f2f5); box-shadow:0 4px 16px rgba(0,0,0,.35); cursor:pointer; }
  .lpnav { display:inline-flex; align-items:center; gap:6px; }
  .lpnav select { font:600 12px -apple-system, system-ui, sans-serif; padding:6px 26px 6px 10px; border-radius:99px; border:1px solid var(--line, #2a2a35);
    background:var(--card, #16161d) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%238a8a99'/%3E%3C/svg%3E") no-repeat right 10px center;
    color:var(--text, #f2f2f5); -webkit-appearance:none; appearance:none; cursor:pointer; max-width:190px; }
  .lpnav button { white-space:nowrap; font:600 12px -apple-system, system-ui, sans-serif; padding:6px 10px; border-radius:99px; border:1px solid var(--line, #2a2a35);
    background:var(--card, #16161d); color:var(--text, #f2f2f5); cursor:pointer; }
  .lpnav-float { position:fixed; top:8px; right:8px; z-index:50; }
  @media (max-width: 480px) { .lpnav select { max-width:118px; padding-right:22px; } .lpnav button { padding:6px 8px; } }`;
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  const inFrame = window.self !== window.top;
  const VIEWS = [
    ['/both', 'Rig + Controller'], ['/rig', 'Rig Studio'], ['/', 'Controller'], ['/rig?previs=1', 'Previs only'],
    ['/show', 'Run of show (MC)'], ['/mapping', 'MIDI and Stream Deck'], ['/paperwork', 'Plot and patch (PDF)'], ['/settings', 'Settings'], ['/start', 'Start page'],
  ];
  function here() {
    const p = location.pathname.replace(/\/$/, '') || '/';
    if (p === '/rig' && new URLSearchParams(location.search).has('previs')) return '/rig?previs=1';
    if (p === '/mc') return '/show';
    return p;
  }
  function build() {
    if (inFrame) {
      // inside Rig + Controller: a page opened from a link (Settings, Run of show...) gets a way back
      const home = window.name || (window.name = 'lp-' + (location.pathname.replace(/\/$/, '') || '/'));
      if ('lp-' + (location.pathname.replace(/\/$/, '') || '/') !== home) {
        const b = document.createElement('button');
        b.className = 'lpback'; b.textContent = '\u2190 Back';
        b.onclick = () => { location.href = home.slice(3) || '/'; };
        document.body.appendChild(b);
      }
      return;
    }
    const slot = document.getElementById('lpnav');
    const box = document.createElement('span');
    box.className = 'lpnav' + (slot ? '' : ' lpnav-float');
    const cur = here();
    box.innerHTML = `<select aria-label="View">${VIEWS.map(([u, t]) => `<option value="${u}" ${u === cur ? 'selected' : ''}>${t}</option>`).join('')}</select>` +
      `<button id="lpTheme" title="Switch to light mode">Dark</button>`;
    box.querySelector('select').onchange = e => { location.href = e.target.value; };
    box.querySelector('#lpTheme').onclick = () => {
      const next = read() === 'light' ? 'dark' : 'light';
      try { localStorage.setItem(KEY, next); } catch (e) {}
      apply(next);
      document.querySelectorAll('iframe').forEach(f => { try { f.contentWindow.postMessage({ lpTheme: next }, '*'); } catch (e) {} });
    };
    (slot || document.body).appendChild(box);
    apply(read());
  }
  window.addEventListener('message', e => { if (e.data && e.data.lpTheme) { try { localStorage.setItem(KEY, e.data.lpTheme); } catch (x) {} apply(e.data.lpTheme); } });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
