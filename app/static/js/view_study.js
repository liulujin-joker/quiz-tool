/* 学习：学科 → 方向 → 教材 → 章节 的树形学习空间
   每个节点可挂：资料/网课/教材 PDF、笔记、试卷，以及 AI 助教（问答/总结/出题）。 */
const KIND_LABEL = { subject: '学科', branch: '方向', textbook: '教材', chapter: '章节' };
const KIND_ICON = { subject: '📚', branch: '🗂', textbook: '📖', chapter: '📄' };
const NEXT_KIND = { subject: ['branch', '方向'], branch: ['textbook', '教材'], textbook: ['chapter', '章节'], chapter: ['chapter', '小节'] };

const Study = {
  chats: {},
  tab: '',
  summaryCache: {},
  cur: null,

  /* ================= 学习首页：学科列表 ================= */
  async renderSubjects() {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const t = await API.study.tree();
    const roots = t.tree.filter(n => n.kind === 'subject');
    main.innerHTML = `
      <div class="page-head">
        <div>
          <h1 class="page-title">学习</h1>
          <div class="page-sub">按「学科 → 方向 → 教材 → 章节」组织资料、网课、笔记和练习，AI 助教读的就是这里的资料</div>
        </div>
        <button class="btn primary" id="st-new-subj">+ 新建学科</button>
      </div>
      ${roots.length ? `<div class="grid c3" id="st-subjects"></div>`
        : `<div class="card empty"><h3>还没有学科</h3>
             <div>先建一个学科（比如「高等数学」「毛概」），再往里加方向、教材和章节。</div></div>`}`;

    const grid = $('#st-subjects');
    if (grid) roots.forEach(s => {
      const card = h(`<div class="card subj-card">
        <div class="row"><h3>${esc(s.title)}</h3><span class="spacer"></span>
          <span class="badge">${s.children.length} 个方向</span></div>
        <div class="subj-meta"><span>${s.paper_count} 份试卷</span><span>${s.question_count} 道题</span><span>${s.note_count} 条笔记</span></div>
        <div class="row" style="margin-top:6px"><button class="btn sm primary" data-act="open">进入</button></div>
      </div>`);
      card.addEventListener('click', () => location.hash = `#/study/n/${s.id}`);
      card.querySelector('[data-act=open]').addEventListener('click', e => { e.stopPropagation(); location.hash = `#/study/n/${s.id}`; });
      grid.appendChild(card);
    });
    $('#st-new-subj').onclick = () => Study.newNodeModal(null, 'subject');
  },

  /* ================= 节点页 ================= */
  async renderNode(nid, tab) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    let d;
    try { d = await API.study.node(nid); }
    catch (e) {
      main.innerHTML = `<div class="empty"><h3>节点不存在</h3><a href="#/study">回学习</a></div>`;
      return;
    }
    Study.cur = d;
    localStorage.setItem('study_last_node', String(nid));
    const n = d.node, kind = n.kind;

    const tabs = [];
    if (kind === 'subject') {
      tabs.push(['children', '方向'], ['material', '资料'], ['notes', '笔记'], ['practice', '练习'], ['ai', 'AI 助教']);
    } else if (kind === 'branch') {
      tabs.push(['children', '教材'], ['material', '资料'], ['notes', '笔记'], ['practice', '练习'], ['ai', 'AI 助教']);
    }
    else if (kind === 'textbook') {
      tabs.push(['children', '章节']); tabs.push(['material', '教材与资料']);
      tabs.push(['notes', '笔记']); tabs.push(['practice', '练习']); tabs.push(['ai', 'AI 助教']);
    } else {
      if (d.children.length) tabs.push(['children', '小节']);
      tabs.push(['material', '资料']); tabs.push(['notes', '笔记']);
      tabs.push(['practice', '练习']); tabs.push(['ai', 'AI 助教']);
    }
    let curTab = tab && tabs.some(x => x[0] === tab) ? tab : tabs[0][0];
    Study.tab = curTab;

    const subBits = [];
    if (kind === 'subject') subBits.push(`${d.children.length} 个方向`, `${d.paper_count} 份试卷`, `${d.question_count} 道题`);
    else if (kind === 'branch') subBits.push(`${d.children.length} 本教材`);
    else if (kind === 'textbook') subBits.push(`${d.children.length} 章`, `${d.resources.length} 个资料`, `${d.papers.length} 份试卷`, `资料索引 ${d.chunk_count} 段`);
    else subBits.push(`${d.papers.length} 份试卷`, `${d.resources.length} 个资料`, `${d.notes.length} 条笔记`, `资料索引 ${d.chunk_count} 段`,
      ...(n.meta && n.meta.page ? [`起始页 P${n.meta.page}`] : []));
    const addLabel = kind === 'subject' ? '新建方向' : kind === 'branch' ? '添加教材' : kind === 'textbook' ? '新增章节' : '新增小节';

    main.innerHTML = `
      <div class="study-crumbs">
        <a href="#/study">学习</a>
        ${d.crumbs.map(c => `<span class="sep">/</span><a href="#/study/n/${c.id}">${esc(c.title)}</a>`).join('')}
      </div>
      <div class="page-head">
        <div>
          <h1 class="page-title">${KIND_ICON[kind] || ''} ${esc(n.title)} <span class="badge">${KIND_LABEL[kind] || kind}</span></h1>
          <div class="page-sub">${subBits.join(' · ')}</div>
        </div>
        <div class="row">
          ${kind === 'subject' ? `<a class="btn" href="#/p?subject=${d.subject_id}">自由练习</a>` : ''}
          ${(kind === 'chapter' || kind === 'textbook') ? `<a class="btn" href="#/p?node=${n.id}&mode=random">随机练这里</a>` : ''}
          <button class="btn primary" id="st-add-child">+ ${addLabel}</button>
          <button class="btn" id="st-rename">重命名</button>
          <button class="btn danger" id="st-delete">删除</button>
        </div>
      </div>
      <div class="tabs" id="st-tabs">
        ${tabs.map(([k, l]) => `<button class="tab ${k === curTab ? 'active' : ''}" data-tab="${k}">${l}</button>`).join('')}
      </div>
      <div id="st-panel"><div class="empty"><span class="spin"></span></div></div>`;

    $$('#st-tabs .tab').forEach(b => b.onclick = () => {
      $$('#st-tabs .tab').forEach(x => x.classList.toggle('active', x === b));
      Study.tab = b.dataset.tab;
      history.replaceState(null, '', `#/study/n/${nid}?tab=${Study.tab}`);
      Study.fillPanel(d, Study.tab);
    });
    $('#st-add-child').onclick = () => {
      if (kind === 'branch') Study.addTextbookModal(d);
      else Study.newNodeModal(d, NEXT_KIND[kind][0]);
    };
    $('#st-rename').onclick = () => Study.renameNode(d);
    $('#st-delete').onclick = () => Study.deleteNode(d);

    await Study.fillPanel(d, curTab);
  },

  async fillPanel(d, tab) {
    const panel = $('#st-panel');
    if (!panel) return;
    panel.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    try {
      if (tab === 'children') await Study.renderChildren(panel, d);
      else if (tab === 'material') await Study.renderMaterial(panel, d);
      else if (tab === 'notes') Study.renderNotes(panel, d);
      else if (tab === 'practice') Study.renderPractice(panel, d);
      else await Study.renderAI(panel, d);
    } catch (e) {
      console.error(e);
      panel.innerHTML = `<div class="empty"><div class="muted">${esc(e.message)}</div></div>`;
    }
  },

  /* ================= 子节点（方向 / 教材 / 章节） ================= */
  async renderChildren(panel, d) {
    const n = d.node, kind = n.kind;
    const nextLabel = kind === 'subject' ? '新建方向' : kind === 'branch' ? '添加教材' : kind === 'textbook' ? '新增章节' : '新增小节';
    let extra = '';
    const pdf = (d.resources || []).find(r => r.kind === 'pdf');
    if (kind === 'textbook') {
      extra = pdf
        ? `<div class="card card-pad tb-banner"><div class="row">
             <div><b>${esc(pdf.title)}</b>
               <div class="small muted">${pdf.meta && pdf.meta.pages ? pdf.meta.pages + ' 页 · ' : ''}已建索引 ${d.chunk_count} 段 · ${d.children.length} 章</div></div>
             <span class="spacer"></span>
             <button class="btn sm" id="tb-preview">打开 PDF</button>
             <button class="btn sm" id="tb-reindex">重建索引</button>
             <button class="btn sm" id="tb-reupload">重新上传（替换目录）</button>
           </div></div>`
        : `<div class="card card-pad tb-banner"><div class="row">
             <div><b>上传教材 PDF</b>
               <div class="small muted">上传后会自动按 PDF 目录建章、抽取文本建索引，供 AI 助教引用</div></div>
             <span class="spacer"></span>
             <button class="btn primary" id="tb-upload">选择 PDF</button>
           </div></div>`;
    }
    panel.innerHTML = `
      ${extra}
      <div class="row" style="margin:4px 0 12px">
        <span class="small muted">${d.children.length ? `共 ${d.children.length} 个${NEXT_KIND[kind][1]}` : ''}</span>
        <span class="spacer"></span>
        <button class="btn ${d.children.length ? '' : 'primary'}" id="ch-add">+ ${nextLabel}</button>
      </div>
      ${d.children.length ? `<div class="grid c3" id="ch-grid"></div>`
        : `<div class="card empty"><h3>这里还是空的</h3>
             <div>${kind === 'branch' ? '点「添加教材」：从内置教材目录里选一本，或者上传你自己的 PDF 教材。' : `点「${nextLabel}」开始建${NEXT_KIND[kind][1]}。`}</div></div>`}`;

    const grid = $('#ch-grid');
    if (grid) d.children.forEach(c => {
      const bits = [];
      if (c.kind === 'textbook') bits.push(`${c.child_count} 章`);
      if (c.kind === 'chapter' && c.meta && c.meta.page) bits.push(`P${c.meta.page}`);
      if (c.paper_count) bits.push(`${c.paper_count} 份试卷`);
      if (c.note_count) bits.push(`${c.note_count} 条笔记`);
      if (c.resource_count) bits.push(`${c.resource_count} 个资料`);
      const card = h(`<div class="card subj-card kind-${c.kind}">
        <div class="row"><h3>${KIND_ICON[c.kind] || ''} ${esc(c.title)}</h3><span class="spacer"></span>
          <span class="badge">${KIND_LABEL[c.kind] || c.kind}</span></div>
        <div class="subj-meta"><span>${bits.join(' · ') || '暂无内容'}</span></div>
        <div class="row" style="margin-top:6px"><button class="btn sm" data-act="open">进入</button></div>
      </div>`);
      card.addEventListener('click', () => location.hash = `#/study/n/${c.id}`);
      card.querySelector('[data-act=open]').addEventListener('click', e => { e.stopPropagation(); location.hash = `#/study/n/${c.id}`; });
      grid.appendChild(card);
    });
    $('#ch-add').onclick = () => {
      if (kind === 'branch') Study.addTextbookModal(d);
      else Study.newNodeModal(d, NEXT_KIND[kind][0]);
    };
    if (kind === 'textbook') {
      const uploadBtn = $('#tb-upload') || $('#tb-reupload');
      if (uploadBtn) uploadBtn.onclick = () => Study.uploadTextbookModal(d, !!$('#tb-reupload'));
      if ($('#tb-preview')) $('#tb-preview').onclick = () => Study.playerModal({ title: pdf.title, file_url: pdf.file_url, kind: 'pdf' });
      if ($('#tb-reindex')) $('#tb-reindex').onclick = async () => {
        try { const r = await API.study.reindex(n.id); toast(`索引完成：${r.chunks} 段`); Study.renderNode(n.id, 'children'); }
        catch (e) { toast(e.message, 'err'); }
      };
    }
  },

  uploadTextbookModal(d, replace) {
    const n = d.node;
    const input = document.createElement('input');
    input.type = 'file'; input.accept = '.pdf';
    const m = modal({
      title: replace ? '重新上传教材 PDF' : '上传教材 PDF', width: 480,
      body: `<div class="small muted">给「${esc(n.title)}」上传 PDF。会按 PDF 目录建章，并抽取文本建索引${replace ? '；原来的章节会被替换' : ''}。</div>
        <div id="tb-msg" class="small" style="margin-top:12px"></div>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="tb-go">选择 PDF</button>`,
    });
    const go = async () => {
      if (!input.files[0]) { input.click(); return; }
      const msg = m.el.querySelector('#tb-msg');
      m.el.querySelector('#tb-go').disabled = true;
      msg.textContent = '上传并建索引中…（大 PDF 可能要半分钟）';
      try {
        const r = await API.study.uploadTextbook(n.id, input.files[0], replace);
        msg.innerHTML = `<span style="color:var(--green)">完成：${r.pages} 页，目录 ${r.toc_count} 条，新建 ${r.chapters_created} 章，索引 ${r.chunks} 段</span>`;
        setTimeout(() => { m.close(); Study.renderNode(n.id, 'children'); }, 900);
      } catch (e) {
        msg.innerHTML = `<span style="color:var(--red)">${esc(e.message)}</span>`;
        m.el.querySelector('#tb-go').disabled = false;
      }
    };
    input.onchange = () => { if (input.files[0]) { m.el.querySelector('#tb-go').textContent = input.files[0].name; go(); } };
    m.el.querySelector('#tb-go').onclick = go;
  },

  newNodeModal(parent, kind) {
    const label = { subject: '学科', branch: '方向', textbook: '教材', chapter: parent && parent.node.kind === 'chapter' ? '小节' : '章节' }[kind] || '节点';
    const m = modal({
      title: parent ? `${parent.node.title} · 新建${label}` : '新建学科', width: 440,
      body: `<label class="field"><span>${label}名称</span><input id="nd-name" placeholder="${kind === 'subject' ? '例如：高等数学' : kind === 'branch' ? '例如：大学物理' : kind === 'chapter' ? '例如：第一章 函数与极限' : '名称'}"></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="nd-ok">创建</button>`,
    });
    const inp = m.el.querySelector('#nd-name');
    inp.focus();
    const ok = async () => {
      const title = inp.value.trim();
      if (!title) return toast('写个名字', 'err');
      try {
        const r = await API.study.create({ parent_id: parent ? parent.node.id : null, title, kind });
        m.close(); toast('已创建');
        if (parent) Study.renderNode(parent.node.id, 'children');
        else location.hash = `#/study/n/${r.id}`;
      } catch (e) { toast(e.message, 'err'); }
    };
    m.el.querySelector('#nd-ok').onclick = ok;
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') ok(); });
  },

  async addTextbookModal(d) {
    const m = modal({
      title: `给「${d.node.title}」添加教材`, width: 640,
      body: `<div class="tabs" style="margin-bottom:12px">
          <button class="tab active" data-tb="cat">教材目录</button>
          <button class="tab" data-tb="pdf">上传 PDF 教材</button>
        </div>
        <div id="tb-body"></div>`,
      footer: `<button class="btn" data-close>关闭</button>`,
    });
    const body = m.el.querySelector('#tb-body');
    m.el.querySelectorAll('[data-tb]').forEach(b => b.onclick = () => {
      m.el.querySelectorAll('[data-tb]').forEach(x => x.classList.toggle('active', x === b));
      if (b.dataset.tb === 'cat') renderCat(); else renderPdf();
    });

    const renderCat = async () => {
      body.innerHTML = `<div class="row" style="margin-bottom:10px">
          <input id="tb-q" placeholder="搜书名 / 学科 / 学段" style="flex:1">
        </div><div id="tb-list" class="tb-list"><div class="empty"><span class="spin"></span></div></div>`;
      const load = async q => {
        const r = await API.study.catalog(q || '');
        const list = body.querySelector('#tb-list');
        if (!list) return;
        if (!r.books.length) { list.innerHTML = `<div class="empty"><div class="muted">没搜到</div></div>`; return; }
        list.innerHTML = r.books.map((b, i) => `
          <div class="tb-book" data-i="${i}">
            <div><b>${esc(b.book)}</b>
              <div class="small muted">${esc(b.subject)} · ${esc(b.stage)} · ${esc(b.publisher)} · ${b.chapters.length} 章</div></div>
            <span class="spacer"></span>
            <button class="btn sm primary" data-add="${i}">添加</button>
          </div>`).join('');
        list.querySelectorAll('[data-add]').forEach(btn => btn.onclick = async () => {
          const b = r.books[+btn.dataset.add];
          btn.disabled = true; btn.textContent = '创建中…';
          try {
            const t = await API.study.create({ parent_id: d.node.id, title: b.book, kind: 'textbook', meta: { publisher: b.publisher, subject: b.subject, stage: b.stage, catalog_key: b.key } });
            for (let i = 0; i < b.chapters.length; i++) {
              await API.study.create({ parent_id: t.id, title: b.chapters[i], kind: 'chapter', meta: { order: i + 1 } });
            }
            toast(`已添加《${b.book}》· 建了 ${b.chapters.length} 章`);
            m.close(); Study.renderNode(d.node.id, 'children');
          } catch (e) { toast(e.message, 'err'); btn.disabled = false; btn.textContent = '添加'; }
        });
      };
      load('');
      body.querySelector('#tb-q').addEventListener('input', debounce(e => load(e.target.value.trim()), 250));
    };

    const renderPdf = () => {
      body.innerHTML = `
        <div class="small muted" style="margin-bottom:8px">适合有完整 PDF 的教材：会自动按 PDF 目录建章 + 抽取全文建索引。</div>
        <label class="field"><span>教材名称</span><input id="tp-name" placeholder="例如：同济大学《高等数学》上册"></label>
        <label class="field"><span>PDF 文件</span><input type="file" id="tp-file" accept=".pdf"></label>
        <div id="tp-msg" class="small" style="margin-top:8px"></div>`;
      body.querySelector('#tp-msg').textContent = '';
      body.querySelector('#tp-msg').innerHTML = '';
      const btnWrap = document.createElement('div');
      btnWrap.className = 'row'; btnWrap.style.marginTop = '12px';
      btnWrap.innerHTML = `<button class="btn primary" id="tp-go">上传并建章</button>`;
      body.appendChild(btnWrap);
      btnWrap.querySelector('#tp-go').onclick = async () => {
        const title = body.querySelector('#tp-name').value.trim() || (body.querySelector('#tp-file').files[0] ? body.querySelector('#tp-file').files[0].name.replace(/\.pdf$/i, '') : '');
        const file = body.querySelector('#tp-file').files[0];
        const msg = body.querySelector('#tp-msg');
        if (!file) return toast('选一个 PDF', 'err');
        btnWrap.querySelector('#tp-go').disabled = true;
        msg.textContent = '上传并建索引中…';
        try {
          const t = await API.study.create({ parent_id: d.node.id, title, kind: 'textbook' });
          const r = await API.study.uploadTextbook(t.id, file, false);
          msg.innerHTML = `<span style="color:var(--green)">完成：新建 ${r.chapters_created} 章 · 索引 ${r.chunks} 段</span>`;
          setTimeout(() => { m.close(); Study.renderNode(d.node.id, 'children'); }, 900);
        } catch (e) { msg.innerHTML = `<span style="color:var(--red)">${esc(e.message)}</span>`; btnWrap.querySelector('#tp-go').disabled = false; }
      };
    };
    await renderCat();
  },

  async renameNode(d) {
    const m = modal({
      title: '重命名', width: 420,
      body: `<label class="field"><span>名称</span><input id="rn-name" value="${esc(d.node.title)}"></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="rn-ok">保存</button>`,
    });
    m.el.querySelector('#rn-ok').onclick = async () => {
      const title = m.el.querySelector('#rn-name').value.trim();
      if (!title) return toast('写个名字', 'err');
      try { await API.study.update(d.node.id, { title }); m.close(); toast('已保存'); Study.renderNode(d.node.id, Study.tab); }
      catch (e) { toast(e.message, 'err'); }
    };
  },

  async deleteNode(d) {
    const n = d.node;
    const extra = n.kind === 'subject' ? '（该学科下的试卷、错题、练习记录会一起删除）' : '（子节点、挂的资料、笔记会一起删除；试卷会退回所属学科）';
    if (!await confirmBox(`删除${KIND_LABEL[n.kind] || ''}「${n.title}」${extra}？`, '删除')) return;
    try {
      const r = await API.study.remove(n.id);
      toast('已删除');
      if (n.parent_id) Study.renderNode(n.parent_id, 'children'); else location.hash = '#/study';
    } catch (e) { toast(e.message, 'err'); }
  },

  /* ================= 资料 ================= */
  resCard(r) {
    const isVid = r.kind === 'video', isPdf = r.kind === 'pdf' || r.kind === 'file';
    const acts = [];
    if (isVid) acts.push(`<button class="btn sm primary" data-act="play">▶ 播放</button>`);
    else if (isPdf) acts.push(`<button class="btn sm primary" data-act="play">打开</button>`);
    else acts.push(`<button class="btn sm primary" data-act="openurl">打开链接</button>`);
    if (r.url && r.platform === 'bilibili') acts.push(`<a class="btn sm" href="${esc(r.url)}" target="_blank" rel="noreferrer">去 B 站</a>`);
    acts.push(`<button class="btn sm ghost danger" data-act="del">删除</button>`);
    const metaBits = [];
    if (r.platform) metaBits.push(r.platform);
    if (r.meta && r.meta.bvid) metaBits.push('BV ' + r.meta.bvid + (r.meta.page > 1 ? ' · P' + r.meta.page : ''));
    if (r.meta && r.meta.pages) metaBits.push(r.meta.pages + ' 页');
    if (r.kind === 'pdf') metaBits.push('已建索引');
    const ic = isVid ? '▶' : isPdf ? '📄' : '🔗';
    return h(`<div class="res-card">
      <div class="res-ic">${ic}</div>
      <div class="res-main">
        <div class="res-title">${esc(r.title || r.url || '未命名')}</div>
        <div class="small muted">${esc(metaBits.join(' · ') || (r.url || ''))}</div>
      </div>
      <div class="res-acts">${acts.join('')}</div>
    </div>`);
  },

  async renderMaterial(panel, d) {
    const n = d.node;
    const isBookNode = n.kind === 'textbook';
    let pdf = null;
    if (isBookNode) pdf = d.resources.find(r => r.kind === 'pdf');
    if (pdf) pdf._isTextbook = true;
    const resList = d.resources.filter(r => !isBookNode || r.kind !== 'pdf' || r !== pdf);
    panel.innerHTML = `
      ${isBookNode ? (pdf ? `<div class="card card-pad tb-banner"><div class="row">
          <div><b>${esc(pdf.title)}</b><div class="small muted">${pdf.meta && pdf.meta.pages ? pdf.meta.pages + ' 页 · ' : ''}索引 ${d.chunk_count} 段 · ${d.children.length} 章</div></div>
          <span class="spacer"></span>
          <button class="btn sm primary" data-pdf="open">打开 PDF</button>
          <button class="btn sm danger" data-pdf="del">移除教材 PDF</button>
        </div></div>` : `<div class="card card-pad tb-banner"><div class="row">
          <div><b>还没有上传教材 PDF</b><div class="small muted">上传后自动建章、抽取文本建索引，AI 助教才能引用教材原文</div></div>
          <span class="spacer"></span><button class="btn primary" data-pdf="upload">上传 PDF</button>
        </div></div>`) : ''}
      <div class="row" style="margin:4px 0 12px">
        <button class="btn" id="mat-add-video">+ 网课 / 视频链接</button>
        <button class="btn" id="mat-add-link">+ 其他链接</button>
        <button class="btn" id="mat-add-lib">+ 从资料库关联</button>
        <span class="spacer"></span>
        <span class="small muted">${d.resources.length} 个资料</span>
      </div>
      <div id="mat-list"></div>`;
    panel.querySelector('#mat-list').innerHTML = resList.length ? '' : `<div class="card empty"><h3>还没有添加资料</h3>
      <div>可以贴 B 站网课链接、其他网页链接，或者从「个人主页 · 个人资料库」里把 PDF / 讲义关联过来。</div></div>`;
    const list = panel.querySelector('#mat-list');
    resList.forEach(r => {
      const c = Study.resCard(r);
      list.appendChild(c);
      const play = c.querySelector('[data-act=play]');
      if (play) play.onclick = () => Study.playerModal(r);
      const ou = c.querySelector('[data-act=openurl]');
      if (ou) ou.onclick = () => window.open(r.url, '_blank');
      c.querySelector('[data-act=del]').onclick = async () => {
        if (!await confirmBox(`删除资料「${r.title || r.url}」？`, '删除')) return;
        try { await API.study.removeResource(r.id); toast('已删除'); Study.renderNode(n.id, Study.tab); }
        catch (e) { toast(e.message, 'err'); }
      };
    });
    panel.querySelector('#mat-add-video').onclick = () => Study.addResourceModal(d, 'video');
    panel.querySelector('#mat-add-link').onclick = () => Study.addResourceModal(d, 'link');
    panel.querySelector('#mat-add-lib').onclick = () => Study.libraryPickModal(d);
    panel.querySelectorAll('[data-pdf]').forEach(b => b.onclick = async () => {
      if (b.dataset.pdf === 'upload') return Study.uploadTextbookModal(d, false);
      if (b.dataset.pdf === 'open') return Study.playerModal({ title: pdf.title, file_url: pdf.file_url, kind: 'pdf' });
      if (b.dataset.pdf === 'del') {
        if (!await confirmBox('移除教材 PDF 和索引？章节节点会保留。', '移除')) return;
        try { await API.study.removeResource(pdf.id); toast('已移除'); Study.renderNode(n.id, Study.tab); }
        catch (e) { toast(e.message, 'err'); }
      }
    });
  },

  addResourceModal(d, kind) {
    const isVid = kind === 'video';
    const m = modal({
      title: isVid ? '添加网课 / 视频' : '添加链接', width: 520,
      body: `<label class="field"><span>${isVid ? 'B 站视频链接（或 MP4 地址）' : '链接地址'}</span>
          <input id="ar-url" placeholder="${isVid ? 'https://www.bilibili.com/video/BV…' : 'https://…'}"></label>
        ${isVid ? `<label class="field"><span>分 P（可选，默认 1）</span><input id="ar-page" type="number" min="1" value="1"></label>` : ''}
        <label class="field"><span>标题（可选）</span><input id="ar-title" placeholder="留空自动取"></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="ar-ok">添加</button>`,
    });
    m.el.querySelector('#ar-url').focus();
    m.el.querySelector('#ar-ok').onclick = async () => {
      const url = m.el.querySelector('#ar-url').value.trim();
      if (!url) return toast('贴个地址', 'err');
      const payload = { kind, url, title: m.el.querySelector('#ar-title').value.trim() || undefined };
      if (isVid && m.el.querySelector('#ar-page')) payload.page = +m.el.querySelector('#ar-page').value || 1;
      try {
        const r = await API.study.addResource(d.node.id, payload);
        m.close(); toast('已添加');
        if (d.node.kind === 'branch' && isVid) { /* 方向节点没有资料面板 */ }
        Study.renderNode(d.node.id, Study.tab);
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  playerModal(r) {
    let body = '', wide = 560;
    if (r.embed) {
      wide = 940;
      body = `<iframe class="lib-preview" src="${esc(r.embed)}" style="height:70vh" allowfullscreen></iframe>
        <div class="small muted" style="margin-top:8px">在线播放走 B 站播放器（需联网）。</div>`;
    } else if (r.file_url && (r.kind === 'pdf' || /\.pdf(\?|$)/i.test(r.file_url))) {
      wide = 940;
      body = `<iframe class="lib-preview" src="${esc(r.file_url)}" style="height:72vh"></iframe>`;
    } else if (r.url) {
      wide = 760;
      body = `<video controls src="${esc(r.url)}" style="width:100%;max-height:70vh;border-radius:8px"></video>
        <div class="small muted" style="margin-top:8px">如果是网页视频可能直接播不了，可以 <a href="${esc(r.url)}" target="_blank">在新窗口打开</a>。</div>`;
    } else {
      body = `<div class="muted">没有可预览的内容。</div>`;
    }
    const foot = r.url ? `<button class="btn" data-close>关闭</button><a class="btn" href="${esc(r.url)}" target="_blank" rel="noreferrer">新窗口打开</a>` : `<button class="btn" data-close>关闭</button>`;
    modal({ title: r.title || '资料', body, footer: foot, width: wide });
  },

  async libraryPickModal(d) {
    const m = modal({
      title: '从资料库关联', width: 560,
      body: `<div class="lib-crumbs" id="lp-crumbs"></div><div class="lib-list" id="lp-list"><div class="empty"><span class="spin"></span></div></div>
        <div class="small muted" style="margin-top:8px">关联后会自动建索引，AI 助教就能读到这份文件。</div>`,
      footer: `<button class="btn" data-close>关闭</button>`,
    });
    let cur = '';
    const load = async path => {
      cur = path;
      const data = await API.library.list(path);
      const parts = cur.split('/').filter(Boolean);
      let acc = '', cr = `<a href="javascript:void(0)" data-p="">资料库</a>`;
      parts.forEach(p => { acc = acc ? acc + '/' + p : p; cr += ` <span class="sep">/</span> <a href="javascript:void(0)" data-p="${esc(acc)}">${esc(p)}</a>`; });
      const crumbs = m.el.querySelector('#lp-crumbs');
      crumbs.innerHTML = cr;
      crumbs.querySelectorAll('a').forEach(a => a.onclick = () => load(a.dataset.p));
      const list = m.el.querySelector('#lp-list');
      if (!data.entries.length) { list.innerHTML = `<div class="empty"><div class="muted">空目录</div></div>`; return; }
      list.innerHTML = data.entries.map(e => `
        <div class="lib-row" data-path="${esc(e.path)}">
          ${e.is_dir ? '<span class="lib-ico dir">▸</span>' : libIcon(e.ext)}
          <div class="lib-name ${e.is_dir ? 'dir' : ''}">${esc(e.name)}</div>
          <div class="lib-acts">${e.is_dir ? '' : `<button class="btn sm primary" data-attach="${esc(e.path)}">关联</button>`}</div>
        </div>`).join('');
      list.querySelectorAll('.lib-row').forEach(row => {
        const p = row.dataset.path;
        if (row.querySelector('.lib-name').classList.contains('dir')) row.onclick = () => load(p);
      });
      list.querySelectorAll('[data-attach]').forEach(b => b.onclick = async () => {
        b.disabled = true; b.textContent = '关联中…';
        try {
          await API.library.attach(b.dataset.attach, d.node.id);
          m.close(); toast('已关联并建立索引');
          Study.renderNode(d.node.id, Study.tab);
        } catch (e) { toast(e.message, 'err'); b.disabled = false; b.textContent = '关联'; }
      });
    };
    await load('');
  },

  /* ================= 笔记 ================= */
  renderNotes(panel, d) {
    const n = d.node;
    panel.innerHTML = `
      <div class="row" style="margin-bottom:12px">
        <span class="small muted">${d.notes.length} 条笔记 · 可绑定资源时间点（秒）</span>
        <span class="spacer"></span>
        <button class="btn primary" id="nt-add">+ 新建笔记</button>
      </div>
      ${d.notes.length ? `<div class="note-list" id="nt-list"></div>`
        : `<div class="card empty"><h3>还没有笔记</h3><div>看网课或读书时随手记两句，AI 助教回答时会参考你的笔记。</div></div>`}`;
    $('#nt-add').onclick = () => Study.noteModal(d, null);
    const list = $('#nt-list');
    if (list) d.notes.forEach(nt => {
      const c = h(`<div class="card card-pad note-card">
        <div class="row"><b>${esc(nt.title || '（无标题）')}</b>
          ${nt.time_sec ? `<span class="badge">${Math.floor(nt.time_sec / 60)}:${String(Math.floor(nt.time_sec % 60)).padStart(2, '0')}</span>` : ''}
          <span class="spacer"></span><span class="small muted">${esc(fmtTime(nt.created_at))}</span></div>
        <div class="rich note-body">${nt.content ? mdLite(nt.content) : '<span class="muted">（空）</span>'}</div>
        <div class="row" style="margin-top:8px">
          <button class="btn sm" data-act="edit">编辑</button>
          <button class="btn sm ghost danger" data-act="del">删除</button>
        </div>
      </div>`);
      c.querySelector('[data-act=edit]').onclick = () => Study.noteModal(d, nt);
      c.querySelector('[data-act=del]').onclick = async () => {
        if (!await confirmBox(`删除笔记「${nt.title || '（无标题）'}」？`, '删除')) return;
        try { await API.study.removeNote(nt.id); toast('已删除'); Study.renderNode(n.id, 'notes'); }
        catch (e) { toast(e.message, 'err'); }
      };
      list.appendChild(c);
    });
  },

  noteModal(d, note) {
    const m = modal({
      title: note ? '编辑笔记' : '新建笔记', width: 600,
      body: `<label class="field"><span>标题</span><input id="nn-title" value="${esc(note ? note.title : '')}" placeholder="一句话标题"></label>
        <label class="field"><span>内容（支持 Markdown）</span><textarea id="nn-content" rows="10" placeholder="记点什么…">${esc(note ? note.content : '')}</textarea></label>
        <label class="field"><span>关联时间点（秒，可选；看视频时记的可以填）</span>
          <input id="nn-time" type="number" min="0" value="${note && note.time_sec ? note.time_sec : ''}"></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="nn-ok">保存</button>`,
    });
    m.el.querySelector('#nn-ok').onclick = async () => {
      const title = m.el.querySelector('#nn-title').value.trim() || '（无标题）';
      const content = m.el.querySelector('#nn-content').value;
      const time_sec = +m.el.querySelector('#nn-time').value || 0;
      try {
        if (note) await API.study.updateNote(note.id, { title, content, time_sec });
        else await API.study.addNote(d.node.id, { title, content, time_sec });
        m.close(); toast('已保存');
        Study.renderNode(d.node.id, 'notes');
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  /* ================= 练习（试卷） ================= */
  renderPractice(panel, d) {
    const n = d.node;
    const subjCrumb = d.crumbs.find(c => c.kind === 'subject');
    const subjName = subjCrumb ? subjCrumb.title : '';
    panel.innerHTML = `
      <div class="row" style="margin-bottom:12px">
        <button class="btn primary" id="pr-upload">+ 上传试卷（Word / PDF）</button>
        <a class="btn" href="#/p?node=${n.id}&mode=random">随机抽题练习</a>
        <span class="spacer"></span>
        <button class="btn" id="pr-ai-quiz">✦ 让 AI 出几道题</button>
      </div>
      ${d.papers.length ? `<div class="card" style="padding:0;overflow:hidden"><table class="tbl">
        <thead><tr><th>试卷</th><th style="width:70px">题数</th><th style="width:80px">总分</th>
        <th style="width:110px">时间</th><th style="width:330px"></th></tr></thead>
        <tbody id="pr-body"></tbody></table></div>`
        : `<div class="card empty"><h3>这里还没有试卷</h3>
             <div>上传 Word / PDF 试卷，自动拆题；也可以让 AI 按本章资料出一组题。</div></div>`}`;
    $('#pr-upload').onclick = () => Home.uploadDialog(d.subject_id, subjName, n.id);
    $('#pr-ai-quiz').onclick = () => {
      $$('#st-tabs .tab').forEach(x => x.classList.toggle('active', x.dataset.tab === 'ai'));
      Study.tab = 'ai';
      history.replaceState(null, '', `#/study/n/${n.id}?tab=ai`);
      Study.fillPanel(d, 'ai');
    };
    const tbody = $('#pr-body');
    if (tbody) d.papers.forEach(p => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><div style="font-weight:600">${esc(p.title)}</div>
            <div class="small muted">${p.source_type || '—'}</div></td>
        <td>${p.question_count}</td>
        <td>${p.total_score}</td>
        <td class="small muted">${esc(fmtTime(p.created_at))}</td>
        <td><div class="row" style="justify-content:flex-end;gap:6px"></div></td>`;
      const acts = tr.querySelector('.row');
      const mk = (label, cls, fn) => { const b = document.createElement('button'); b.className = 'btn sm ' + (cls || ''); b.textContent = label; b.onclick = fn; acts.appendChild(b); };
      mk('校对', '', () => location.hash = `#/r/${p.id}`);
      mk('练习', '', () => location.hash = `#/p?paper=${p.id}&mode=paper`);
      mk('模拟考', '', () => location.hash = `#/p?paper=${p.id}&mode=exam`);
      mk('设置', '', () => Home.paperSettings(p, () => Study.renderNode(n.id, 'practice')));
      mk('删除', 'danger', async () => {
        if (!await confirmBox(`删除试卷「${p.title}」及其中 ${p.question_count} 道题？`, '删除')) return;
        try { await API.papers.remove(p.id); toast('已删除'); Study.renderNode(n.id, 'practice'); }
        catch (e) { toast(e.message, 'err'); }
      });
      tbody.appendChild(tr);
    });
  },

  /* ================= AI 助教 ================= */
  async renderAI(panel, d) {
    const n = d.node;
    const st = d.ai || {};
    const prov = st.provider;
    if (!Study.chats[n.id]) Study.chats[n.id] = [];
    panel.innerHTML = `
      ${!prov ? `<div class="card card-pad" style="margin-bottom:14px;border-color:#f0d5d1;background:var(--red-soft)">
        <div class="row"><div><b>还没有配置 AI 接口</b>
          <div class="small muted">配置一个大模型接口后才能用 AI 助教。想免费又不把资料传到网上，推荐本地 Ollama。</div></div>
          <span class="spacer"></span><a class="btn primary" href="#/settings/ai">去配置</a></div></div>` : ''}
      <div class="ai-grid">
        <div class="card card-pad ai-chat-card">
          <div class="row">
            <h3 style="margin:0">✦ AI 助教</h3><span class="spacer"></span>
            <span class="badge">${prov ? esc((prov.name || '') + ' · ' + (prov.model || '')) : '未配置'}</span>
            <span class="badge">资料索引 ${d.chunk_count} 段</span>
          </div>
          <div class="small muted" style="margin-top:6px">只基于「${esc(n.title)}」范围内的资料和笔记作答；资料里没写的会直说，回答里用 [1] 标注出处。</div>
          <div class="ai-msgs" id="ai-msgs"></div>
          <div class="row ai-input-row">
            <textarea id="ai-q" rows="2" placeholder="问点什么…（Enter 发送，Shift+Enter 换行）"></textarea>
            <button class="btn primary" id="ai-send">发送</button>
          </div>
        </div>
        <div class="ai-side">
          <div class="card card-pad">
            <div class="row"><h3 style="margin:0">阶段总结</h3><span class="spacer"></span>
              <button class="btn sm primary" id="ai-sum-gen">${st.has_summary ? '重新生成' : '生成总结'}</button></div>
            <div class="small muted" style="margin-top:6px">把当前范围的教材内容和你的笔记压成一页复习提纲。</div>
            <div id="ai-sum-box"></div>
            <div class="row" id="ai-sum-acts" style="margin-top:8px;display:none">
              <button class="btn sm" id="ai-sum-copy">复制</button>
              <button class="btn sm" id="ai-sum-note">存为笔记</button>
            </div>
          </div>
          <div class="card card-pad">
            <h3 style="margin-top:0">AI 出题</h3>
            <div class="small muted">按当前范围的资料出一组题（带答案和解析），放进「练习」里。</div>
            <div class="row" style="margin-top:10px">
              <select id="ai-quiz-count" style="width:110px">
                <option value="3">3 题</option><option value="5" selected>5 题</option><option value="10">10 题</option>
              </select>
              <button class="btn primary" id="ai-quiz-go">出题</button>
            </div>
            <div id="ai-quiz-result" class="small" style="margin-top:10px"></div>
          </div>
        </div>
      </div>`;

    const sendBtn = panel.querySelector('#ai-send');
    const ta = panel.querySelector('#ai-q');
    Study.renderChat(panel, d);
    sendBtn.onclick = () => Study.sendChat(panel, d);
    ta.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); Study.sendChat(panel, d); }
    });

    // 已有总结 → 直接取缓存显示（不会触发调用）
    if (st.has_summary) {
      try {
        const s = await API.studyAI.summary(n.id, false);
        Study.showSummary(panel, n.id, s.content, s.cached ? 'cached' : '');
      } catch (e) { /* 读缓存失败就不显示 */ }
    } else {
      panel.querySelector('#ai-sum-box').innerHTML = `<div class="small muted" style="margin-top:10px">还没有生成过总结。</div>`;
    }
    panel.querySelector('#ai-sum-gen').onclick = () => Study.summaryFlow(panel, d);
    panel.querySelector('#ai-quiz-go').onclick = () => Study.quizFlow(panel, d);
    panel.querySelector('#ai-sum-copy').onclick = async () => {
      try { await navigator.clipboard.writeText(Study.summaryCache[n.id] || ''); toast('已复制'); }
      catch (e) { toast('复制失败', 'err'); }
    };
    panel.querySelector('#ai-sum-note').onclick = async () => {
      const content = Study.summaryCache[n.id] || '';
      if (!content) return;
      try {
        await API.study.addNote(n.id, { title: `阶段总结 · ${n.title}`, content, time_sec: 0 });
        toast('已存为笔记');
        Study.renderNode(n.id, 'ai');
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  showSummary(panel, nid, content, tag) {
    Study.summaryCache[nid] = content;
    const box = panel.querySelector('#ai-sum-box');
    if (!box) return;
    box.innerHTML = `<div class="rich ai-summary">${mdLite(content)}</div>
      ${tag === 'cached' ? '<div class="small muted" style="margin-top:6px">（上一次生成的，点「重新生成」可更新）</div>' : ''}`;
    const acts = panel.querySelector('#ai-sum-acts');
    if (acts) acts.style.display = 'flex';
  },

  async summaryFlow(panel, d) {
    const n = d.node;
    const btn = panel.querySelector('#ai-sum-gen');
    const box = panel.querySelector('#ai-sum-box');
    btn.disabled = true; btn.textContent = '生成中…';
    box.innerHTML = `<div class="small muted" style="margin-top:10px">正在读资料并生成总结${d.ai && d.ai.provider && /ollama/i.test(d.ai.provider.name) ? '（本地模型可能要几十秒）' : ''}…</div>`;
    try {
      const s = await API.studyAI.summary(n.id, true);
      Study.showSummary(panel, n.id, s.content, '');
      toast('总结已生成');
      btn.textContent = '重新生成';
    } catch (e) {
      box.innerHTML = `<div class="small" style="margin-top:10px;color:var(--red)">${esc(e.message)}</div>`;
    }
    btn.disabled = false;
  },

  async quizFlow(panel, d) {
    const n = d.node;
    const btn = panel.querySelector('#ai-quiz-go');
    const res = panel.querySelector('#ai-quiz-result');
    const count = +panel.querySelector('#ai-quiz-count').value || 5;
    btn.disabled = true; btn.textContent = '出题中…';
    res.innerHTML = `<span class="muted">正在按资料出 ${count} 题…</span>`;
    try {
      const r = await API.studyAI.quiz(n.id, count);
      res.innerHTML = `<span style="color:var(--green)">已生成 ${r.question_count} 题（总分 ${r.total_score}）</span>
        ${r.dropped ? `<span class="muted"> · 丢弃 ${r.dropped} 条不合规</span>` : ''}
        <div class="row" style="margin-top:8px">
          <a class="btn sm primary" href="#/r/${r.paper_id}">查看 / 校对</a>
          <a class="btn sm" href="#/p?paper=${r.paper_id}&mode=paper">去练习</a>
        </div>`;
      toast('AI 出题完成，已加进「练习」');
    } catch (e) {
      res.innerHTML = `<span style="color:var(--red)">${esc(e.message)}</span>`;
    }
    btn.disabled = false; btn.textContent = '出题';
  },

  renderChat(panel, d) {
    const n = d.node;
    const msgs = Study.chats[n.id] || [];
    const box = panel.querySelector('#ai-msgs');
    if (!box) return;
    if (!msgs.length) {
      box.innerHTML = `<div class="ai-welcome">
        <div>可以这样问：</div>
        <button class="ai-chip" data-q="用通俗的话讲一下这一${KIND_LABEL[n.kind] || ''}的核心内容">这一${KIND_LABEL[n.kind] || ''}讲了什么？</button>
        <button class="ai-chip" data-q="列出这一${KIND_LABEL[n.kind] || ''}最重要的公式和结论，并说明适用条件">重点公式和结论？</button>
        <button class="ai-chip" data-q="帮我出 3 道这一${KIND_LABEL[n.kind] || ''}的练习题，先别给答案">出几道题考考我</button>
      </div>`;
      box.querySelectorAll('.ai-chip').forEach(b => b.onclick = () => {
        const q = panel.querySelector('#ai-q');
        q.value = b.dataset.q; q.focus();
      });
      return;
    }
    box.innerHTML = msgs.map(m => {
      if (m.role === 'user') return `<div class="ai-msg user"><div class="bubble">${esc(m.content)}</div></div>`;
      const src = (m.sources || []).length ? `<div class="ai-src">${m.sources.map(s => `<span class="badge" title="${esc(s.title || '')}">[${s.n}] ${esc(s.title || '')}${s.locator ? ' · ' + esc(s.locator) : ''}</span>`).join(' ')}</div>` : '';
      const prov = m.provider ? `<div class="ai-meta small muted">${esc(m.provider.name || '')}${m.provider.model ? ' · ' + esc(m.provider.model) : ''}</div>` : '';
      return `<div class="ai-msg bot"><div class="bubble rich">${m.error ? `<span style="color:var(--red)">${esc(m.content)}</span>` : mdLite(m.content || '')}</div>${src}${prov}</div>`;
    }).join('');
    box.scrollTop = box.scrollHeight;
  },

  async sendChat(panel, d) {
    const n = d.node;
    const ta = panel.querySelector('#ai-q');
    const text = (ta.value || '').trim();
    if (!text) return;
    const msgs = Study.chats[n.id] || (Study.chats[n.id] = []);
    if (msgs.some(m => m.pending)) return toast('上一条还在回答中…');
    ta.value = '';
    const hist = msgs.slice(-6).map(m => ({ role: m.role, content: m.content }));
    msgs.push({ role: 'user', content: text });
    msgs.push({ role: 'assistant', content: '思考中…', pending: true });
    Study.renderChat(panel, d);
    const btn = panel.querySelector('#ai-send');
    if (btn) btn.disabled = true;
    try {
      const r = await API.studyAI.ask(n.id, text, hist);
      msgs[msgs.length - 1] = { role: 'assistant', content: r.answer || '', sources: r.sources || [], provider: r.provider || null };
    } catch (e) {
      msgs[msgs.length - 1] = { role: 'assistant', content: e.message || '请求失败', error: true };
    }
    if (btn) btn.disabled = false;
    Study.renderChat(panel, d);
    const box = panel.querySelector('#ai-msgs'); if (box) box.scrollTop = box.scrollHeight;
  },
};
