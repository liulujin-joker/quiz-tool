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
  { hash: '#/', label: '题库首页', ico: 'home', match: h => h === '' || h === '/' || h.startsWith('/s/') },
  { hash: '#/p', label: '开始练习', ico: 'play', match: h => h === '/p' || h.startsWith('/p/') || h.startsWith('/result/') },
  { hash: '#/wrong', label: '错题本', ico: 'wrong', match: h => h.startsWith('/wrong') },
  { hash: '#/fav', label: '收藏夹', ico: 'star', match: h => h.startsWith('/fav') },
  { hash: '#/books', label: '读书', ico: 'book', match: h => h.startsWith('/books') || h.startsWith('/read/') },
  { hash: '#/settings', label: '设置', ico: 'gear', match: h => h.startsWith('/settings') || h.startsWith('/ai') },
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
    </a>`).join('') + `
    <div class="nav-sep"></div>
    <a class="nav-item" href="javascript:void(0)" id="nav-new-subject">
      ${svgIcon('plus')}<span>新建科目</span></a>`;
  $('#nav-new-subject').onclick = () => App.newSubject();
}

async function renderSideStat() {
  try {
    const subjects = await API.subjects.list();
    const qn = subjects.reduce((a, s) => a + (s.question_count || 0), 0);
    $('#side-stat').innerHTML = `
      <div><b>${subjects.length}</b> 科目 · <b>${qn}</b> 题</div>`;
  } catch (e) { /* 静默 */ }
}

const App = {
  async newSubject() {
    const m = modal({
      title: '新建科目',
      body: `<label class="field"><span>科目名称</span><input id="ns-name" placeholder="例如 高等数学 / 计算机网络"></label>
             <label class="field" style="margin-top:10px"><span>备注（可选）</span><input id="ns-note" placeholder="考试范围、教材等"></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="ns-ok">创建</button>`,
    });
    m.el.querySelector('#ns-name').focus();
    m.el.querySelector('#ns-ok').onclick = async () => {
      const name = m.el.querySelector('#ns-name').value.trim();
      if (!name) return toast('填个名字', 'err');
      try {
        await API.subjects.create(name, m.el.querySelector('#ns-note').value.trim());
        m.close();
        toast('科目已创建');
        await route();
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  async boot() {
    await Theme.load();
    window.addEventListener('hashchange', route);
    await route();
    renderSideStat();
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
    if (seg[0] === 's' && seg[1] && seg[2] === 'videos') return await Video.render(+seg[1]);
    if (seg[0] === 's' && seg[1]) return await Home.renderSubject(+seg[1]);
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
