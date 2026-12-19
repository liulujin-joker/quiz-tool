/* 个人主页：个人资料库 + 概览。保留试卷设置与上传对话框供学习页复用 */
const LIB_ICON = {
  pdf: 'PDF', docx: 'DOC', doc: 'DOC', xlsx: 'XLS', xls: 'XLS', pptx: 'PPT', ppt: 'PPT',
  txt: 'TXT', md: 'MD', py: 'PY', js: 'JS', json: 'JSON', c: 'C', cpp: 'CPP', h: 'H',
  zip: 'ZIP', rar: 'ZIP', '7z': 'ZIP', png: 'IMG', jpg: 'IMG', jpeg: 'IMG', gif: 'IMG', webp: 'IMG', svg: 'IMG',
  mp3: 'AUDIO', wav: 'AUDIO', m4a: 'AUDIO', mp4: 'VIDEO', mkv: 'VIDEO', webm: 'VIDEO',
  epub: 'EPUB', url: 'URL',
};
const LibColors = {
  PDF: '#e5484d', DOC: '#2b6cb0', XLS: '#2f855a', PPT: '#d69e2e', TXT: '#64748b', MD: '#64748b',
  PY: '#3572A5', JS: '#d7b100', JSON: '#8a8f98', C: '#555', CPP: '#00599C', H: '#555',
  IMG: '#0ea5e9', AUDIO: '#8b5cf6', VIDEO: '#db2777', ZIP: '#b45309', EPUB: '#7c3aed', URL: '#0ea5e9',
};
const libIcon = ext => {
  const k = LIB_ICON[(ext || '').toLowerCase()] || (ext ? ext.toUpperCase().slice(0, 4) : 'FILE');
  return `<span class="lib-ico" style="background:${LibColors[k] || '#64748b'}">${esc(k)}</span>`;
};
const fmtSize = n => n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB';

const Home = {
  libPath: '',

  async render() {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const o = await API.home.overview();
    const c = o.counts || {};
    const ai = o.ai;
    main.innerHTML = `
      <div class="page-head">
        <div>
          <h1 class="page-title">个人主页</h1>
          <div class="page-sub">本地优先 · 你的资料、笔记和练习都在这一台电脑上</div>
        </div>
        <div class="row">
          <a class="btn" href="#/settings/ai" title="AI 接口">✦ ${ai ? esc(ai.name) : '未配置 AI 接口'}</a>
          <a class="btn" href="#/settings/look">设置</a>
        </div>
      </div>
      <div class="home-grid">
        <div class="card card-pad home-lib">
          <div class="row">
            <h3 style="margin:0">个人资料库</h3>
            <span class="spacer"></span>
            <button class="btn sm" id="lib-newfolder">+ 文件夹</button>
            <button class="btn sm primary" id="lib-upload">上传文件</button>
          </div>
          <div class="lib-crumbs" id="lib-crumbs"></div>
          <div class="lib-list" id="lib-list"><div class="empty"><span class="spin"></span></div></div>
          <input type="file" id="lib-file" multiple style="display:none">
        </div>
        <div class="home-side">
          <div class="card card-pad">
            <div class="row"><h3 style="margin:0">学习概览</h3><span class="spacer"></span>
              <a class="linkbtn small" href="#/study">进入学习 →</a></div>
            <div class="home-stats">
              <div class="hstat"><b>${c.subjects || 0}</b><span>学科</span></div>
              <div class="hstat"><b>${c.textbooks || 0}</b><span>教材</span></div>
              <div class="hstat"><b>${c.chapters || 0}</b><span>章节</span></div>
              <div class="hstat"><b>${c.questions || 0}</b><span>题目</span></div>
              <div class="hstat"><b>${c.notes || 0}</b><span>笔记</span></div>
              <div class="hstat"><b>${c.resources || 0}</b><span>资源</span></div>
            </div>
            <div class="row" style="margin-top:14px;flex-wrap:wrap">
              <a class="btn sm primary" href="#/study">开始学习</a>
              <a class="btn sm" href="#/p">自由练习</a>
              ${o.current_session ? `<a class="btn sm" href="#/p/${o.current_session.id}">继续上次练习</a>` : ''}
            </div>
          </div>
          <div class="card card-pad">
            <h3 style="margin-top:0">最近笔记</h3>
            <div id="home-notes"></div>
          </div>
        </div>
      </div>`;

    /* 最近笔记 */
    const nb = $('#home-notes');
    if (!o.recent_notes.length) {
      nb.innerHTML = `<div class="small muted">还没有笔记。在「学习」里进入教材或章节，就可以记。</div>`;
    } else {
      nb.innerHTML = o.recent_notes.map(n => `
        <a class="recent-note" href="#/study/n/${n.node_id}?tab=notes">
          <b>${esc(n.title || '（无标题）')}</b>
          <span class="small muted">${esc(n.node_title || '')} · ${esc(fmtTime(n.created_at))}</span>
          <span class="small note-ex">${esc((n.content || '').replace(/\s+/g, ' ').slice(0, 60))}</span>
        </a>`).join('');
    }

    /* 资料库 */
    $('#lib-newfolder').onclick = async () => {
      const m = modal({
        title: '新建文件夹', width: 420,
        body: `<label class="field"><span>文件夹名</span><input id="lf-name" placeholder="例如：考研数学 / 课本 / 笔记"></label>`,
        footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="lf-ok">创建</button>`,
      });
      m.el.querySelector('#lf-name').focus();
      const ok = async () => {
        const name = m.el.querySelector('#lf-name').value.trim();
        if (!name) return toast('写个名字', 'err');
        try { await API.library.folder(Home.libPath, name); m.close(); Home.loadLib(); toast('已创建'); }
        catch (e) { toast(e.message, 'err'); }
      };
      m.el.querySelector('#lf-ok').onclick = ok;
      m.el.querySelector('#lf-name').addEventListener('keydown', e => { if (e.key === 'Enter') ok(); });
    };
    $('#lib-upload').onclick = () => $('#lib-file').click();
    $('#lib-file').onchange = async (e) => {
      const files = [...e.target.files];
      if (!files.length) return;
      const bt = $('#lib-upload');
      bt.disabled = true; bt.textContent = '上传中…';
      try {
        await API.library.upload(Home.libPath, files);
        toast(`已上传 ${files.length} 个文件`);
        Home.loadLib();
      } catch (err) { toast(err.message, 'err'); }
      bt.disabled = false; bt.textContent = '上传文件';
      e.target.value = '';
    };
    Home.libPath = Home.libPath || '';
    Home.loadLib();
  },

  async loadLib(path) {
    if (path !== undefined) Home.libPath = path;
    const list = $('#lib-list'); if (!list) return;
    const cur = Home.libPath || '';
    const crumbs = $('#lib-crumbs');
    const parts = cur.split('/').filter(Boolean);
    let acc = '';
    crumbs.innerHTML = `<a href="javascript:void(0)" data-p="">资料库</a>` + parts.map(p => {
      acc = acc ? acc + '/' + p : p;
      return ` <span class="sep">/</span> <a href="javascript:void(0)" data-p="${esc(acc)}">${esc(p)}</a>`;
    }).join('');
    crumbs.querySelectorAll('a').forEach(a => a.onclick = () => Home.loadLib(a.dataset.p));

    let data;
    try { data = await API.library.list(cur); }
    catch (e) { list.innerHTML = `<div class="empty"><div class="muted">${esc(e.message)}</div></div>`; return; }
    if (!data.entries.length) {
      list.innerHTML = `<div class="empty"><h3>这里还是空的</h3>
        <div>支持拖进来的任何学习资料：PDF / Word / PPT / 图片 / 文本 / 压缩包…<br>也可以在「学习」里把资料关联到具体章节。</div></div>`;
      return;
    }
    const rows = data.entries.map(e => `
      <div class="lib-row" data-path="${esc(e.path)}" data-dir="${e.is_dir ? 1 : 0}">
        ${e.is_dir ? `<span class="lib-ico dir">▸</span>` : libIcon(e.ext)}
        <div class="lib-name ${e.is_dir ? 'dir' : ''}">${esc(e.name)}</div>
        <div class="lib-meta small muted">${e.is_dir ? '文件夹' : fmtSize(e.size)} · ${esc(e.mtime || '')}</div>
        <div class="lib-acts">
          ${e.is_dir ? '' : `<button class="btn ghost sm" data-act="preview">预览</button>
            <button class="btn ghost sm" data-act="attach">关联学习</button>`}
          <button class="btn ghost sm" data-act="rename">重命名</button>
          <button class="btn ghost sm danger" data-act="delete">删除</button>
        </div>
      </div>`).join('');
    list.innerHTML = rows;

    list.querySelectorAll('.lib-row').forEach(row => {
      const p = row.dataset.path;
      const isDir = row.dataset.dir === '1';
      const entry = data.entries.find(x => x.path === p);
      const nameEl = row.querySelector('.lib-name');
      if (isDir) {
        row.addEventListener('click', ev => { if (!ev.target.closest('.lib-acts')) Home.loadLib(p); });
      } else {
        nameEl.addEventListener('click', () => Home.preview(entry));
      }
      const on = (act, fn) => { const b = row.querySelector(`[data-act=${act}]`); if (b) b.onclick = ev => { ev.stopPropagation(); fn(); }; };
      on('preview', () => Home.preview(entry));
      on('attach', () => Home.attachDialog(entry));
      on('rename', async () => {
        const m = modal({
          title: '重命名', width: 420,
          body: `<label class="field"><span>新名称</span><input id="lr-name" value="${esc(entry.name)}"></label>`,
          footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="lr-ok">保存</button>`,
        });
        m.el.querySelector('#lr-ok').onclick = async () => {
          const nm = m.el.querySelector('#lr-name').value.trim();
          if (!nm) return toast('写个名字', 'err');
          try { await API.library.rename(p, nm); m.close(); Home.loadLib(); }
          catch (e) { toast(e.message, 'err'); }
        };
      });
      on('delete', async () => {
        if (!await confirmBox(`删除「${entry.name}」？`, '删除')) return;
        try { await API.library.remove(p); Home.loadLib(); toast('已删除'); }
        catch (e) { toast(e.message, 'err'); }
      });
    });
  },

  async preview(entry) {
    const ext = (entry.ext || '').toLowerCase();
    const url = API.library.previewUrl(entry.path);
    const img = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp'];
    const aud = ['mp3', 'wav', 'ogg', 'm4a', 'flac'];
    const vid = ['mp4', 'webm', 'mov', 'mkv', 'ogv'];
    const txt = ['txt', 'md', 'py', 'js', 'json', 'csv', 'html', 'css', 'tex', 'c', 'cpp', 'h', 'java', 'xml', 'yml', 'yaml', 'log'];
    let body = '';
    let wide = false;
    if (ext === 'pdf') {
      body = `<iframe class="lib-preview" src="${url}" style="height:72vh"></iframe>`; wide = true;
    } else if (img.includes(ext)) {
      body = `<div class="lib-imgwrap"><img src="${url}" alt=""></div>`; wide = true;
    } else if (aud.includes(ext)) {
      body = `<audio controls src="${url}" style="width:100%;margin-top:8px"></audio>`;
    } else if (vid.includes(ext)) {
      body = `<video controls src="${url}" style="width:100%;max-height:70vh;border-radius:8px"></video>`; wide = true;
    } else if (txt.includes(ext)) {
      try {
        const r = await fetch(url);
        const t = await r.text();
        body = `<pre class="lib-pre">${esc(t.slice(0, 200000))}</pre>`;
        wide = true;
      } catch (e) { body = `<div class="muted">读取失败：${esc(e.message)}</div>`; }
    } else {
      body = `<div class="muted">这种文件（.${esc(ext || '?')}）没法在浏览器里预览，可以用本机程序打开。</div>`;
    }
    const m = modal({
      title: entry.name, body, width: wide ? 920 : 560,
      footer: `<button class="btn" data-close>关闭</button>
        <button class="btn" id="lp-open">用本机程序打开</button>
        <a class="btn primary" href="${url}" download>下载</a>`,
    });
    m.el.querySelector('#lp-open').onclick = async () => {
      try { await API.library.open(entry.path); } catch (e) { toast(e.message, 'err'); }
    };
  },

  async attachDialog(entry) {
    const t = await API.study.tree();
    const flat = [];
    const walk = (ns, d) => (ns || []).forEach(n => { flat.push({ ...n, _d: d }); walk(n.children, d + 1); });
    walk(t.tree, 0);
    if (!flat.length) return toast('还没有学习节点。先在「学习」里建一个学科');
    const opts = flat.map(n => `<option value="${n.id}">${'　'.repeat(n._d)}${esc(n.title)}（${KIND_LABEL[n.kind] || n.kind}）</option>`).join('');
    const m = modal({
      title: '关联到学习节点', width: 480,
      body: `<div class="small muted" style="margin-bottom:10px">把「${esc(entry.name)}」挂到某个教材或章节下面，AI 助教就能读到它。</div>
        <label class="field"><span>学习节点</span><select id="la-node">${opts}</select></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="la-ok">关联</button>`,
    });
    m.el.querySelector('#la-ok').onclick = async () => {
      try {
        await API.library.attach(entry.path, +m.el.querySelector('#la-node').value);
        m.close(); toast('已关联并建立索引');
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  paperSettings(p, onDone) {
    const per = p.score_rules?.per_type || {};
    const types = TYPE_ORDER.filter(t => t).map(t => `
      <div class="row" style="margin-bottom:8px">
        <div style="width:96px" class="small muted">${TYPE_LABEL[t]}</div>
        <input type="number" step="0.5" min="0" style="width:100px" data-type="${t}" value="${per[t] ?? ''}" placeholder="沿用">
      </div>`).join('');
    const m = modal({
      title: '试卷设置',
      body: `
        <label class="field"><span>试卷名称</span><input type="text" id="pt" value="${esc(p.title)}"></label>
        <label class="row" style="margin-bottom:14px">
          <input type="checkbox" id="se" ${p.score_enabled ? 'checked' : ''} style="width:auto">
          <span>启用计分（交卷后按分值算总分，适合整卷模拟考）</span>
        </label>
        <div class="small muted" style="margin-bottom:6px">按题型设置每题分值（留空则不修改）</div>
        <div style="max-height:260px;overflow:auto">${types}</div>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" data-ok>保存</button>`,
      width: 560,
    });
    m.el.querySelector('[data-ok]').onclick = async () => {
      const per_type = { ...per };
      m.el.querySelectorAll('[data-type]').forEach(inp => {
        const v = inp.value.trim();
        if (v !== '') per_type[inp.dataset.type] = parseFloat(v);
      });
      await API.papers.update(p.id, {
        title: m.el.querySelector('#pt').value.trim() || p.title,
        score_enabled: m.el.querySelector('#se').checked ? 1 : 0,
        score_rules: { ...(p.score_rules || {}), per_type },
      });
      m.close(); toast('已保存'); onDone && onDone();
    };
  },

  uploadDialog(sid, subjectName, nodeId) {
    if (!sid) return toast('该节点没有所属学科，先在学习页建一个学科', 'err');
    const body = `
      <div class="drop" id="drop">
        <div style="font-size:28px;margin-bottom:6px">📄</div>
        <div><strong>点击选择</strong> 或把文件拖进来</div>
        <div class="small muted" style="margin-top:6px">.docx / .pdf / .txt &nbsp;·&nbsp; 扫描版 PDF 会自动 OCR（较慢）</div>
        <div id="fname" class="small" style="margin-top:10px;color:var(--accent)"></div>
      </div>
      <label class="field" style="margin-top:16px"><span>试卷标题（留空用文件名）</span>
        <input type="text" id="ptitle" placeholder="例如：2026 高三第一次模拟">
      </label>
      <div id="up-progress" style="display:none">
        <div class="progress"><i></i></div>
        <div class="small muted" id="up-msg" style="margin-top:8px"></div>
      </div>`;
    const m = modal({
      title: `上传到「${subjectName || ''}」`,
      body,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="do-up" disabled>开始解析</button>`,
      width: 560,
    });
    let file = null;
    const drop = m.el.querySelector('#drop');
    const fname = m.el.querySelector('#fname');
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.docx,.pdf,.txt,.md';
    input.style.display = 'none';
    document.body.appendChild(input);

    const pick = f => {
      file = f;
      fname.textContent = `${f.name} · ${(f.size / 1024 / 1024).toFixed(2)} MB`;
      m.el.querySelector('#do-up').disabled = false;
      input.remove();
    };
    drop.onclick = () => input.click();
    input.onchange = () => { if (input.files[0]) pick(input.files[0]); };
    ['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
    ['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
    drop.addEventListener('drop', e => { if (e.dataTransfer.files[0]) pick(e.dataTransfer.files[0]); });

    m.el.querySelector('#do-up').onclick = async () => {
      if (!file) return;
      const fd = new FormData();
      fd.append('file', file);
      fd.append('subject_id', sid);
      fd.append('title', m.el.querySelector('#ptitle').value.trim());
      m.el.querySelector('#up-progress').style.display = 'block';
      m.el.querySelector('#do-up').disabled = true;
      const bar = m.el.querySelector('.progress > i');
      const msg = m.el.querySelector('#up-msg');
      try {
        const r = await API.upload(fd);
        const poll = async () => {
          const j = await API.job(r.job_id);
          bar.style.width = j.pct + '%';
          msg.textContent = j.msg || '';
          if (j.status === 'running') return setTimeout(poll, 400);
          if (j.status === 'error') {
            msg.innerHTML = `<span style="color:var(--red)">解析失败：${esc(j.error)}</span>`;
            m.el.querySelector('#do-up').disabled = false;
            return;
          }
          if (nodeId) { try { await API.papers.update(j.result.paper_id, { node_id: nodeId }); } catch (e) { /* ignore */ } }
          const st = j.result.stats;
          const byType = Object.entries(st.by_type || {}).map(([k, v]) => `${TYPE_LABEL[k] || k} ${v}`).join(' · ');
          msg.innerHTML = `<span style="color:var(--green)">解析完成：${st.questions} 道题（有答案 ${st.with_answer} 道）</span><br>${byType}`;
          setTimeout(() => { m.close(); location.hash = `#/r/${j.result.paper_id}`; }, 900);
        };
        poll();
      } catch (e) {
        msg.innerHTML = `<span style="color:var(--red)">${esc(e.message)}</span>`;
        m.el.querySelector('#do-up').disabled = false;
      }
    };
  },
};
