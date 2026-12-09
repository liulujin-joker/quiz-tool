/* 读书：书架 + 阅读器 + 在线找书（Gutenberg / Z-Library） */
const Books = {
  async renderList() {
    const main = $('#main');
    const list = await API.books.list();
    main.innerHTML = `
      <div class="page-head">
        <div><h1>读书</h1><div class="muted">自己上传的 PDF / EPUB / TXT，加上公版书在线下载</div></div>
        <div class="row" style="gap:8px">
          <label class="btn primary file-btn">＋ 上传书<input type="file" id="bk-file" accept=".pdf,.epub,.txt,.md" hidden></label>
        </div>
      </div>
      <div class="tabs">
        <button class="tab on" data-bt="shelf">我的书架（${list.length}）</button>
        <button class="tab" data-bt="gut">在线找书</button>
        <button class="tab" data-bt="zlib">Z-Library</button>
      </div>
      <div id="bk-body"></div>`;
    const body = $('#bk-body');
    main.querySelectorAll('[data-bt]').forEach(b => {
      b.onclick = () => {
        main.querySelectorAll('[data-bt]').forEach(x => x.classList.toggle('on', x === b));
        if (b.dataset.bt === 'shelf') this.renderShelf(body, list);
        else if (b.dataset.bt === 'gut') this.renderGut(body);
        else this.renderZlib(body);
      };
    });
    $('#bk-file').onchange = async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      fd.append('title', f.name.replace(/\.[^.]+$/, ''));
      toast('导入中…');
      try {
        await API.books.upload(fd);
        toast('已加入书架');
        await this.renderList();
      } catch (err) { toast(err.message, 'err'); }
    };
    this.renderShelf(body, list);
  },

  renderShelf(body, list) {
    if (!list.length) {
      body.innerHTML = `<div class="card empty" style="padding:34px">
        <h3 style="margin:0 0 6px">书架是空的</h3>
        <div class="muted">上传 PDF/EPUB/TXT，或者去「在线找书」下一本公版书试试</div></div>`;
      return;
    }
    body.innerHTML = `<div class="book-grid">${list.map(b => `
      <div class="book-card" data-id="${b.id}">
        <div class="book-cover ${b.format}">${(b.format || '').toUpperCase()}</div>
        <div class="book-meta">
          <div class="book-title" title="${esc(b.title)}">${esc(b.title)}</div>
          <div class="muted small">${esc(b.author || '—')} · ${b.size_mb} MB</div>
          <div class="row" style="gap:6px;margin-top:8px">
            <button class="btn sm primary" data-open="${b.id}">阅读</button>
            <button class="btn sm danger" data-delbook="${b.id}">删除</button>
          </div>
        </div>
      </div>`).join('')}</div>`;
    body.querySelectorAll('[data-open]').forEach(b => {
      b.onclick = () => { location.hash = `#/read/${b.dataset.open}`; };
    });
    body.querySelectorAll('[data-delbook]').forEach(b => {
      b.onclick = async () => {
        if (!confirm('删除这本书？（只删本地文件）')) return;
        await API.books.remove(+b.dataset.delbook);
        await this.renderList();
      };
    });
  },

  renderGut(body) {
    body.innerHTML = `
      <div class="card">
        <div class="row" style="gap:8px">
          <input id="gut-q" placeholder="搜公版书，例如: art of war / 论语 / tao te ching" style="flex:1">
          <button class="btn primary" id="gut-go">搜索</button>
        </div>
        <div class="muted small" style="margin-top:8px">
          Project Gutenberg：6 万+ 免费公版书，直连可用；多为外文，中文书较少。下载的是纯文本或 EPUB，直接进书架。
        </div>
        <div id="gut-out" style="margin-top:14px"></div>
      </div>`;
    const run = async () => {
      const q = $('#gut-q').value.trim();
      if (!q) return;
      const out = $('#gut-out');
      out.innerHTML = '<div class="muted">搜索中…</div>';
      try {
        const r = await API.books.gutSearch(q);
        if (!r.items.length) { out.innerHTML = '<div class="muted">没搜到，换个关键词或英文名试试</div>'; return; }
        out.innerHTML = r.items.map(it => `
          <div class="prov">
            <div class="prov-main"><div class="prov-name">${esc(it.title)}</div>
              <div class="muted small">${esc(it.author || '—')} · 编号 ${it.id}</div></div>
            <div class="prov-act"><button class="btn sm primary" data-gut="${it.id}">下载</button></div>
          </div>`).join('');
        out.querySelectorAll('[data-gut]').forEach(b => {
          b.onclick = async () => {
            b.disabled = true; b.textContent = '下载中…';
            try {
              await API.books.gutGet(b.dataset.gut);
              toast('已下载并加入书架');
              await this.renderList();
            } catch (e) { toast(e.message, 'err'); b.disabled = false; b.textContent = '下载'; }
          };
        });
      } catch (e) { out.innerHTML = `<div style="color:var(--red)">${esc(e.message)}</div>`; }
    };
    $('#gut-go').onclick = run;
    $('#gut-q').onkeydown = e => { if (e.key === 'Enter') run(); };
  },

  async renderZlib(body) {
    body.innerHTML = `<div class="card"><div class="muted">检测网络与配置…</div></div>`;
    let st;
    try { st = await API.books.zlibStatus(); } catch (e) { body.innerHTML = `<div class="card" style="color:var(--red)">${esc(e.message)}</div>`; return; }
    const probeRows = st.probes.map(p => `
      <div class="prov"><div class="prov-main"><div class="prov-name">${esc(p.domain)}</div>
        <div class="muted small">${esc(p.detail || '')}</div></div>
        <div class="prov-act"><span class="tag ${p.ok ? '' : 'bad'}">${p.ok ? '可达' : '不可达'}</span></div></div>`).join('');
    body.innerHTML = `
      <div class="card">
        <h3 style="margin:0 0 4px">Z-Library</h3>
        <div class="muted small">
          Z-Library 没有公开 API，能用的只有「个人域名 + 登录 Cookie」。本机现在的探测结果在下面——
          <b>不可达就说明这台机器连不上</b>（需要你自己有通路），工具不内置任何代理、也不会帮你绕过。
        </div>
        <div style="margin-top:12px">${probeRows}</div>
      </div>
      <div class="card" style="margin-top:14px">
        <h3 style="margin:0 0 10px">配置</h3>
        <label class="field"><span>个人域名（登录 Z-Library 后首页给你那个）</span>
          <input id="zl-domain" placeholder="https://xxxxx.z-lib.gs" value="${esc(st.configured ? '' : '')}"></label>
        <label class="field" style="margin-top:10px"><span>Cookie（浏览器 F12 → Network → 任请求的 Cookie 整段粘贴）</span>
          <textarea id="zl-cookie" rows="2" placeholder="siteLanguage=zh-CN; remix_userid=...; remix_userkey=..."></textarea></label>
        <div class="row" style="gap:8px;margin-top:10px">
          <button class="btn primary" id="zl-save">保存配置</button>
          <input id="zl-q" placeholder="搜书名/作者" style="flex:1">
          <button class="btn" id="zl-go">检索</button>
        </div>
        <div id="zl-out" style="margin-top:12px"></div>
        <div class="muted small" style="margin-top:10px">
          检索能通了也只是给出链接，下载仍要你在浏览器里完成（可能要登录）；下完回到「我的书架」上传即可阅读。
        </div>
      </div>`;
    $('#zl-save').onclick = async () => {
      await API.books.zlibConfig({ domain: $('#zl-domain').value.trim(), cookie: $('#zl-cookie').value.trim() });
      toast('已保存');
      this.renderZlib(body);
    };
    $('#zl-go').onclick = async () => {
      const q = $('#zl-q').value.trim();
      if (!q) return;
      const out = $('#zl-out');
      out.innerHTML = '<div class="muted">检索中…</div>';
      const r = await API.books.zlibSearch(q);
      if (!r.reachable) {
        out.innerHTML = `<div style="color:var(--red)">${esc(r.error || '不可达')}</div>
          <div class="muted small" style="margin-top:6px">这条路依赖你能访问 Z-Library；访问不了就用上面的 Gutenberg，或者自己找书上传。</div>`;
        return;
      }
      out.innerHTML = (r.items.length ? r.items.map(it => `
        <div class="prov"><div class="prov-main"><div class="prov-name">${esc(it.title)}</div>
          <div class="muted small">${esc(it.author || '')}</div></div>
          <div class="prov-act"><a class="btn sm" href="${esc(it.url)}" target="_blank">打开</a></div></div>`).join('')
        : '<div class="muted">解析到 0 条（站点结构可能变了）</div>')
        + `<div class="muted small" style="margin-top:8px">${esc(r.note || '')}</div>`;
    };
  },

  /* ---------------------------------------------------------- 阅读器 */
  async renderRead(bid) {
    const main = $('#main');
    main.innerHTML = `<div class="card"><div class="muted">打开中…</div></div>`;
    let mf;
    try { mf = await API.books.manifest(bid); } catch (e) {
      main.innerHTML = `<div class="empty"><h3>打不开</h3><div class="muted">${esc(e.message)}</div>
        <div style="margin-top:12px"><a href="#/books">回书架</a></div></div>`;
      return;
    }
    const book = (await API.books.list()).find(b => b.id === +bid) || { title: mf.title };

    if (mf.format === 'pdf') {
      main.innerHTML = `
        <div class="reader-bar">
          <a class="btn sm" href="#/books">← 书架</a>
          <div class="reader-title">${esc(book.title)}</div>
          <div class="spacer"></div>
          <a class="btn sm" href="/api/books/${bid}/file" target="_blank">新窗口打开</a>
        </div>
        <div class="pdf-wrap"><iframe src="/api/books/${bid}/file#view=FitH" title="PDF"></iframe></div>`;
      return;
    }

    if (mf.format === 'txt' || mf.format === 'md') {
      main.innerHTML = `
        <div class="reader-bar">
          <a class="btn sm" href="#/books">← 书架</a>
          <div class="reader-title">${esc(book.title)}</div>
          <div class="spacer"></div>
          <button class="btn sm" id="rd-smaller">A−</button>
          <button class="btn sm" id="rd-bigger">A+</button>
        </div>
        <div class="reading" id="rd-body"><pre class="txt-body">${esc(mf.text)}</pre></div>`;
      let fs = 17;
      const body = $('#rd-body');
      const applyFs = () => { body.style.fontSize = fs + 'px'; };
      applyFs();
      $('#rd-bigger').onclick = () => { fs = Math.min(30, fs + 1); applyFs(); };
      $('#rd-smaller').onclick = () => { fs = Math.max(12, fs - 1); applyFs(); };
      const pos = parseFloat(mf.pos || '0') || 0;
      if (pos) setTimeout(() => window.scrollTo(0, pos), 60);
      let t;
      window.onscroll = () => {
        clearTimeout(t);
        t = setTimeout(() => {
          API.books.update(bid, { read_pos: String(window.scrollY) }).catch(() => {});
        }, 800);
      };
      return;
    }

    // epub
    let cur = parseInt(mf.pos || '0', 10) || 0;
    const total = mf.count || 1;
    main.innerHTML = `
      <div class="reader-bar">
        <a class="btn sm" href="#/books">← 书架</a>
        <div class="reader-title">${esc(mf.title || book.title)}</div>
        <div class="spacer"></div>
        <select id="rd-toc" style="max-width:220px"></select>
        <button class="btn sm" id="rd-prev">←</button>
        <span class="muted small" id="rd-pos">${cur + 1}/${total}</span>
        <button class="btn sm" id="rd-next">→</button>
      </div>
      <div class="reading" id="rd-epub"></div>`;
    const sel = $('#rd-toc');
    sel.innerHTML = (mf.toc || []).map(t => `<option value="${t.index}">${esc(t.index + 1)}. ${esc(t.title)}</option>`).join('');
    const load = async (i) => {
      if (i < 0 || i >= total) return;
      const el = $('#rd-epub');
      el.innerHTML = '<div class="muted">加载中…</div>';
      const ch = await API.books.chapter(bid, i);
      cur = i;
      el.innerHTML = ch.html;
      $('#rd-pos').textContent = `${i + 1}/${total}`;
      sel.value = String(i);
      window.scrollTo(0, 0);
      API.books.update(bid, { read_pos: String(i) }).catch(() => {});
    };
    sel.onchange = () => load(+sel.value);
    $('#rd-prev').onclick = () => load(cur - 1);
    $('#rd-next').onclick = () => load(cur + 1);
    window.onkeydown = (e) => {
      if (e.key === 'ArrowLeft') load(cur - 1);
      if (e.key === 'ArrowRight') load(cur + 1);
    };
    await load(Math.min(cur, total - 1));
  },
};
