/* 路由与外壳 */
const ICONS = {
  home: '<path d="M3.2 10.6 12 3.4l8.8 7.2"/><path d="M5.4 9.4V20.6h13.2V9.4"/>',
  play: '<circle cx="12" cy="12" r="8.6"/><path d="M10.2 8.4 16 12l-5.8 3.6z"/>',
  wrong: '<circle cx="12" cy="12" r="8.6"/><path d="M9.2 9.2l5.6 5.6M14.8 9.2l-5.6 5.6"/>',
  star: '<path d="M12 3.6l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17.1l-5.2 2.8 1-5.9-4.3-4.2 5.9-.8z"/>',
  book: '<path d="M4.2 5.6A2.4 2.4 0 0 1 6.6 3.2H19.8v14.4H6.6a2.4 2.4 0 0 0-2.4 2.4z"/><path d="M4.2 20V5.6"/>',
  gear: '<circle cx="12" cy="12" r="3.1"/><path d="M12 2.9v2.3M12 18.8v2.3M4.95 4.95l1.63 1.63M17.42 17.42l1.63 1.63M2.9 12h2.3M18.8 12h2.3M4.95 19.05l1.63-1.63M17.42 6.58l1.63-1.63"/>',
  plus: '<path d="M12 5.2v13.6M5.2 12h13.6"/>',
};
const svgIcon = k => `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
  stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[k] || ''}</svg>`;

const NAV = [
  { hash: '#/', label: '个人主页', ico: 'home', match: h => h === '' || h === '/' || h.startsWith('/s/') },
  { hash: '#/study', label: '学习', ico: 'book', match: h => h.startsWith('/study') },
];

function parseHash() {
  const raw = location.hash.replace(/^#/, '') || '/';
  const [path, qs] = raw.split('?');
  return { path, params: new URLSearchParams(qs || '') };
}

function renderNav(activePath) {
  $('#nav').innerHTML = NAV.map(n => `
    <a class="nav-item ${n.match(activePath) ? 'active' : ''}" href="${n.hash}">
      ${svgIcon(n.ico)}<span>${n.label}</span>
    </a>`).join('');
}

async function renderSideStat() {
  try {
    const o = await API.home.overview();
    const c = o.counts || {};
    $('#side-stat').innerHTML = `
      <div><b>${c.subjects || 0}</b> 学科 · <b>${c.textbooks || 0}</b> 教材 · <b>${c.questions || 0}</b> 题</div>
      <div style="margin-top:2px"><b>${c.notes || 0}</b> 笔记 · <b>${c.papers || 0}</b> 试卷</div>`;
  } catch (e) { /* 静默 */ }
}

async function findNodeBySubject(sid) {
  try {
    const t = await API.study.tree();
    const flat = [];
    const walk = ns => (ns || []).forEach(n => { flat.push(n); if (n.children) walk(n.children); });
    walk(t.tree);
    return flat.find(n => n.meta && +n.meta.subject_id === +sid) || null;
  } catch (e) { return null; }
}

const App = {
  async boot() {
    await Theme.load();
    window.addEventListener('hashchange', route);
    await route();
  },
};

async function route() {
  const { path, params } = parseHash();
  renderNav(path);
  const seg = path.split('/').filter(Boolean);
  const main = $('#main');
  main.scrollTop = 0;
  try {
    if (!seg.length) return await Home.render();
    if (seg[0] === 'study' && seg[1] === 'n' && seg[2]) return await Study.renderNode(+seg[2], params.get('tab') || '');
    if (seg[0] === 'study') return await Study.renderSubjects();
    if (seg[0] === 's' && seg[1] && seg[2] === 'videos') return await Video.render(+seg[1]);
    if (seg[0] === 's' && seg[1]) {
      const node = await findNodeBySubject(+seg[1]);
      if (node) { location.hash = `#/study/n/${node.id}`; return; }
      return await Home.render();
    }
    if (seg[0] === 'ai') { location.hash = '#/settings/ai'; return; }
    if (seg[0] === 'settings') return await Settings.render(seg[1] || 'ai');
    if (seg[0] === 'books') return await Books.renderList();
    if (seg[0] === 'read' && seg[1]) return await Books.renderRead(+seg[1]);
    if (seg[0] === 'r' && seg[1]) return await Review.render(+seg[1]);
    if (seg[0] === 'p' && seg[1]) return await Practice.renderSession(+seg[1]);
    if (seg[0] === 'p') return await Practice.renderConfig(params);
    if (seg[0] === 'result' && seg[1]) return await Practice.renderResult(+seg[1]);
    if (seg[0] === 'wrong') return await Misc.renderWrong(params);
    if (seg[0] === 'fav') return await Misc.renderFav(params);
    main.innerHTML = `<div class="empty"><h3>页面不存在</h3><a href="#/">回首页</a></div>`;
  } catch (e) {
    console.error(e);
    main.innerHTML = `<div class="empty"><h3>出错了</h3><div class="muted">${esc(e.message)}</div>
      <div style="margin-top:12px"><a href="#/">回首页</a></div></div>`;
  } finally {
    renderSideStat();
  }
}

document.addEventListener('DOMContentLoaded', () => App.boot());
