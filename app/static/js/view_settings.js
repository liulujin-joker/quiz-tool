/* 设置：AI 接口 / 外观 / 数据 / 关于 */
const Settings = {
  tab: 'ai',

  TABS: [
    { id: 'ai', label: '✦ AI 接口' },
    { id: 'look', label: '◐ 外观' },
    { id: 'data', label: '⇅ 数据与分享' },
    { id: 'about', label: 'ⓘ 关于' },
  ],

  async render(tab) {
    this.tab = tab || this.tab || 'ai';
    const main = $('#main');
    main.innerHTML = `
      <div class="page-head"><div><h1>设置</h1>
        <div class="muted">只做一次，后面都在这里改</div></div></div>
      <div class="tabs">${this.TABS.map(t =>
        `<button class="tab ${t.id === this.tab ? 'on' : ''}" data-tab="${t.id}">${t.label}</button>`).join('')}</div>
      <div id="set-body"></div>`;
    main.querySelectorAll('.tab').forEach(b => {
      b.onclick = () => { this.render(b.dataset.tab); };
    });
    const box = $('#set-body');
    if (this.tab === 'ai') await this.renderAI(box);
    else if (this.tab === 'look') await this.renderLook(box);
    else if (this.tab === 'data') await this.renderData(box);
    else this.renderAbout(box);
  },

  /* ---------------------------------------------------------- AI */
  async renderAI(box) {
    box.innerHTML = `<div class="card"><div class="row-between">
      <div><h3 style="margin:0">AI 接口</h3>
      <div class="muted small">选厂商 → 填 Key → 选模型。地址已经内置好，不用你查。</div></div>
      <button class="btn primary" id="ai-add">+ 添加接口</button></div>
      <div id="ai-list" style="margin-top:14px"><div class="muted">读取中…</div></div></div>
      <div class="card" style="margin-top:14px">
        <h3 style="margin:0 0 8px">这些接口能干什么</h3>
        <ul class="muted small" style="margin:0;padding-left:18px;line-height:1.9">
          <li>做题时点「AI 讲解」，按题给思路、易错点，不会只丢个答案</li>
          <li>交卷后对主观题点「AI 批改」，按标准答案给分和点评，你可以采纳</li>
          <li>没有配置也能用，只是这两处会提示先设置</li>
        </ul></div>`;
    $('#ai-add').onclick = () => this.addProvider();
    await this.refreshProviders();
  },

  async refreshProviders() {
    const el = $('#ai-list');
    if (!el) return;
    let list = [];
    try { list = await API.ai.providers(); } catch (e) { el.innerHTML = `<div class="muted">${esc(e.message)}</div>`; return; }
    if (!list.length) {
      el.innerHTML = `<div class="empty" style="padding:22px"><div>还没配置接口</div>
        <div class="muted small" style="margin-top:6px">点右上角「添加接口」；不想花钱可以选「本地 Ollama」</div></div>`;
      return;
    }
    el.innerHTML = list.map(p => `
      <div class="prov" data-id="${p.id}">
        <div class="prov-main">
          <div class="prov-name">${esc(p.name)} ${p.is_default ? '<span class="tag">默认</span>' : ''}</div>
          <div class="muted small">${esc(p.model)} · ${esc(p.base_url)}</div>
        </div>
        <div class="prov-act">
          <span class="muted small" data-test="${p.id}"></span>
          <button class="btn sm" data-testbtn="${p.id}">测试</button>
          <button class="btn sm danger" data-del="${p.id}">删除</button>
        </div>
      </div>`).join('');
    el.querySelectorAll('[data-testbtn]').forEach(b => {
      b.onclick = async () => {
        const id = +b.dataset.testbtn;
        const out = el.querySelector(`[data-test="${id}"]`);
        b.disabled = true; out.textContent = '连接中…'; out.style.color = 'var(--ink-3)';
        try {
          const r = await API.ai.test(id);
          out.textContent = r.ok ? `通了 · ${r.detail || ''}` : `失败：${r.detail || r.error || ''}`;
          out.style.color = r.ok ? 'var(--green)' : 'var(--red)';
        } catch (e) {
          out.textContent = '失败：' + e.message; out.style.color = 'var(--red)';
        } finally { b.disabled = false; }
      };
    });
    el.querySelectorAll('[data-del]').forEach(b => {
      b.onclick = async () => {
        if (!confirm('删除这个接口？')) return;
        await API.ai.removeProvider(+b.dataset.del);
        await this.refreshProviders();
        toast('已删除');
      };
    });
  },

  async addProvider() {
    const { presets } = await API.ai.presets();
    const m = modal({
      title: '添加 AI 接口',
      wide: false,
      body: `
        <label class="field"><span>厂商</span>
          <select id="pv-preset">${presets.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select>
        </label>
        <label class="field" style="margin-top:10px"><span>API Key</span>
          <input id="pv-key" placeholder="粘贴 Key（本地 Ollama 可留空）">
          <small class="muted" id="pv-keyurl"></small>
        </label>
        <label class="field" style="margin-top:10px" id="pv-base-wrap" style="display:none"><span>服务地址</span>
          <input id="pv-base" placeholder="https://example.com/v1">
        </label>
        <label class="field" style="margin-top:10px"><span>模型</span>
          <div style="display:flex;gap:8px">
            <select id="pv-model" style="flex:1"></select>
            <button class="btn sm" id="pv-pull">拉取列表</button>
          </div>
          <input id="pv-model-input" placeholder="或直接手填模型名" style="margin-top:8px">
        </label>
        <label class="field" style="margin-top:10px"><span>备注名（可空）</span>
          <input id="pv-name" placeholder="例如 我的 DeepSeek">
        </label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="pv-ok">保存并测试</button>`,
    });
    const q = s => m.el.querySelector(s);
    const fill = (preset, models) => {
      const sel = q('#pv-model');
      sel.innerHTML = (models || []).map(x => `<option>${esc(x)}</option>`).join('') || '<option value="">（先拉取或手填）</option>';
      q('#pv-keyurl').innerHTML = preset.key_url
        ? `没有 Key？<a href="${preset.key_url}" target="_blank">去 ${esc(preset.name)} 官网申请</a>` : '';
      q('#pv-base-wrap').style.display = preset.id === 'custom' ? '' : 'none';
      q('#pv-name').placeholder = preset.name;
    };
    let current = presets[0];
    fill(current, current.models);
    q('#pv-preset').onchange = () => {
      current = presets.find(p => p.id === q('#pv-preset').value);
      fill(current, current.models);
    };
    q('#pv-pull').onclick = async () => {
      const key = q('#pv-key').value.trim();
      const base = current.id === 'custom' ? q('#pv-base').value.trim() : current.base_url;
      if (!base) return toast('先填服务地址', 'err');
      q('#pv-pull').disabled = true;
      q('#pv-pull').textContent = '拉取中…';
      try {
        const tmp = await API.ai.createProvider({
          name: current.name, base_url: base, api_key: key || 'ollama', model: 'tmp', is_default: 0,
        });
        const r = await API.req('GET', `/api/ai/providers/${tmp.id}/models`);
        await API.ai.removeProvider(tmp.id);
        if (!r.ok) throw new Error(r.error || '拉取失败');
        fill(current, r.models);
        toast(`拉到 ${r.models.length} 个模型`);
      } catch (e) {
        toast(e.message, 'err');
      } finally {
        q('#pv-pull').disabled = false;
        q('#pv-pull').textContent = '拉取列表';
      }
    };
    q('#pv-ok').onclick = async () => {
      const model = q('#pv-model-input').value.trim() || q('#pv-model').value;
      try {
        const p = await API.post('/api/ai/providers/preset', {
          preset: current.id,
          api_key: q('#pv-key').value.trim(),
          base_url: current.id === 'custom' ? q('#pv-base').value.trim() : '',
          model,
          name: q('#pv-name').value.trim() || current.name,
        });
        m.close();
        toast('已保存，正在测试连接…');
        await this.refreshProviders();
        const out = document.querySelector(`[data-test="${p.id}"]`);
        if (out) {
          const r = await API.ai.test(p.id);
          out.textContent = r.ok ? `通了 · ${r.detail || ''}` : `失败：${r.detail || r.error || ''}`;
          out.style.color = r.ok ? 'var(--green)' : 'var(--red)';
        }
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  /* ---------------------------------------------------------- 外观 */
  async renderLook(box) {
    const c = await API.get('/api/settings/appearance');
    const colorRow = (key, label) => `
      <label class="field"><span>${label}</span>
        <div style="display:flex;gap:8px;align-items:center">
          <input type="color" data-c="${key}" value="${c[key]}" style="width:46px;height:34px;padding:2px">
          <input data-c-hex="${key}" value="${c[key]}" style="flex:1">
        </div></label>`;
    box.innerHTML = `
      <div class="card">
        <h3 style="margin:0 0 4px">字体</h3>
        <div class="muted small">改完立刻生效，自动保存</div>
        <div class="field" style="margin-top:14px">
          <span>字体<button type="button" class="linkbtn" id="font-import">＋ 导入字体</button></span>
            <select data-f="font_family">${Theme.options().map(f =>
              `<option value='${f.css}' ${c.font_family === f.css ? 'selected' : ''}>${esc(f.name)}</option>`).join('')}</select>
        </div>
        <div class="grid3" style="margin-top:16px">
          <label class="field"><span>字号 <b data-v="font_size">${c.font_size}</b> px</span>
            <input type="range" min="12" max="22" step="0.5" data-f="font_size" value="${c.font_size}"></label>
          <label class="field"><span>行距 <b data-v="line_height">${c.line_height}</b></span>
            <input type="range" min="1.3" max="2.2" step="0.05" data-f="line_height" value="${c.line_height}"></label>
          <label class="field"><span>圆角 <b data-v="radius">${c.radius}</b> px</span>
            <input type="range" min="0" max="22" step="1" data-f="radius" value="${c.radius}"></label>
        </div>
        ${Theme.custom.length ? `<div class="font-lib">${Theme.custom.map(f => `
          <span class="font-chip"><b style="font-family:'${f.css_family}'">${esc(f.label)}</b>
          <button type="button" class="chip-x" data-fontdel="${f.id}" title="删除这个字体">×</button></span>`).join('')}</div>` : ''}
        <input type="file" id="font-file" accept=".ttf,.otf,.woff,.woff2" hidden>
        <div class="preview" id="look-preview">
          <div class="q-stem">设函数 f(x)=sin(ωx+β)，其中 ω=2，β=π/3，则 f(0) 的值为（　）</div>
          <div class="muted small">A. √3/2　　B. 1/2　　C. −1/2　　D. −√3/2</div>
        </div>
      </div>

      <div class="card" style="margin-top:14px">
        <h3 style="margin:0 0 12px">配色</h3>
        <div class="grid2">
          ${colorRow('accent', '主色')}
          ${colorRow('text', '文字')}
          ${colorRow('bg', '页面底色')}
          ${colorRow('card', '卡片')}
          ${colorRow('sidebar', '侧栏')}
        </div>
        <div class="row" style="margin-top:12px;gap:8px;flex-wrap:wrap">
          ${[['#2563eb', '蓝'], ['#7c3aed', '紫'], ['#0f766e', '墨绿'], ['#b45309', '琥珀'], ['#be123c', '玫红'], ['#334155', '石板']]
            .map(([v, n]) => `<button class="btn sm" data-quick="${v}">${n}</button>`).join('')}
          <span class="spacer"></span>
          <button class="btn sm" id="look-reset">恢复默认</button>
        </div>
      </div>

      <div class="card" style="margin-top:14px">
        <h3 style="margin:0 0 12px">背景图</h3>
        <div class="row" style="gap:10px;flex-wrap:wrap">
          <label class="btn sm file-btn">选图片<input type="file" id="wall-file" accept="image/*" hidden></label>
          <label class="field" style="flex:1;min-width:180px;margin:0"><span>模糊 <b data-v="wallpaper_blur">${c.wallpaper_blur}</b> px</span>
            <input type="range" min="0" max="16" step="1" data-f="wallpaper_blur" value="${c.wallpaper_blur}"></label>
          <label class="field" style="flex:1;min-width:180px;margin:0"><span>遮罩 <b data-v="wallpaper_dim">${c.wallpaper_dim}</b></span>
            <input type="range" min="0" max="0.95" step="0.05" data-f="wallpaper_dim" value="${c.wallpaper_dim}"></label>
          <button class="btn sm danger" id="wall-del">去掉背景</button>
        </div>
        <div class="muted small" style="margin-top:8px">背景太花会看不清字，建议配上遮罩；默认 0.72 已经够遮。</div>
      </div>`;

    const push = async (patch) => {
      const fresh = await Theme.save(patch);
      Object.keys(patch).forEach(k => {
        const b = box.querySelector(`[data-v="${k}"]`);
        if (b) b.textContent = fresh[k];
      });
      this.syncHex(box, fresh);
    };
    box.querySelectorAll('[data-f]').forEach(inp => {
      const ev = inp.tagName === 'SELECT' ? 'change' : 'input';
      inp.addEventListener(ev, () => {
        let v = inp.value;
        if (['font_size', 'line_height', 'radius', 'wallpaper_blur', 'wallpaper_dim'].includes(inp.dataset.f)) v = parseFloat(v);
        const b = box.querySelector(`[data-v="${inp.dataset.f}"]`);
        if (b) b.textContent = v;
        Theme.apply({ [inp.dataset.f]: v });     // 先本地即时预览
        clearTimeout(inp._t);
        inp._t = setTimeout(() => push({ [inp.dataset.f]: v }), 350);
      });
    });
    box.querySelectorAll('input[type=color][data-c]').forEach(inp => {
      inp.addEventListener('input', () => {
        const k = inp.dataset.c;
        box.querySelector(`[data-c-hex="${k}"]`).value = inp.value;
        Theme.apply({ [k]: inp.value });
        clearTimeout(inp._t);
        inp._t = setTimeout(() => push({ [k]: inp.value }), 300);
      });
    });
    box.querySelectorAll('[data-c-hex]').forEach(inp => {
      inp.addEventListener('change', () => {
        const k = inp.dataset.cHex;
        if (!Theme.hex(inp.value)) return toast('颜色格式要 #RRGGBB', 'err');
        box.querySelector(`[data-c="${k}"]`).value = inp.value;
        Theme.apply({ [k]: inp.value });
        push({ [k]: inp.value });
      });
    });
    box.querySelectorAll('[data-quick]').forEach(b => {
      b.onclick = () => {
        box.querySelector('[data-c="accent"]').value = b.dataset.quick;
        box.querySelector('[data-c-hex="accent"]').value = b.dataset.quick;
        Theme.apply({ accent: b.dataset.quick });
        push({ accent: b.dataset.quick });
      };
    });
    const inpFont = box.querySelector('#font-file');
    box.querySelector('#font-import').onclick = () => inpFont.click();
    inpFont.onchange = async () => {
      const f = inpFont.files[0];
      if (!f) return;
      if (f.size > 24 * 1024 * 1024) return toast('字体超过 24MB，换个子集版', 'err');
      toast('导入中…');
      try {
        const row = await API.fonts.upload(f, '');
        await Theme.loadFonts();
        const cur = await API.get('/api/settings/appearance');
        await Theme.save({ font_family: `"${row.css_family}", "Microsoft YaHei UI", sans-serif` });
        toast(`已导入「${row.label}」并设为当前字体`);
        await Settings.render(box);
      } catch (e) {
        toast(e.message || '导入失败', 'err');
      }
    };
    box.querySelectorAll('[data-fontdel]').forEach(b => {
      b.onclick = async () => {
        const id = b.dataset.fontdel;
        const f = Theme.custom.find(x => x.id === id);
        const c2 = await API.get('/api/settings/appearance');
        if (f && String(c2.font_family || '').includes('qfont-' + id)) {
          await Theme.save({ font_family: '"Segoe UI", "Microsoft YaHei UI", system-ui, sans-serif' });
        }
        await API.fonts.remove(id);
        await Theme.loadFonts();
        toast('已删除');
        await Settings.render(box);
      };
    });
    box.querySelector('#look-reset').onclick = async () => {
      const def = { font_family: Theme.FONTS[0].css, font_size: 15, line_height: 1.7, radius: 12,
        accent: '#2563eb', text: '#1a1d23', bg: '#f5f6f8', card: '#ffffff', sidebar: '#171b26',
        wallpaper_blur: 0, wallpaper_dim: 0.72 };
      await Theme.save(def);
      await this.renderLook($('#set-body'));
      toast('已恢复默认外观');
    };
    box.querySelector('#wall-file').onchange = async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      try {
        const cfg = await API.req('POST', '/api/settings/wallpaper', fd);
        Theme.apply(cfg);
        toast('背景已换');
        await this.renderLook($('#set-body'));
      } catch (err) { toast(err.message, 'err'); }
    };
    box.querySelector('#wall-del').onclick = async () => {
      const cfg = await API.del('/api/settings/wallpaper');
      Theme.apply(cfg);
      await this.renderLook($('#set-body'));
    };
  },

  syncHex(box, c) {
    box.querySelectorAll('[data-c]').forEach(i => {
      if (c[i.dataset.c]) { i.value = c[i.dataset.c]; i.closest('.field').querySelector('[data-c-hex]').value = c[i.dataset.c]; }
    });
  },

  /* ---------------------------------------------------------- 数据 */
  async renderData(box) {
    const subjects = await API.subjects.list();
    box.innerHTML = `
      <div class="card">
        <h3 style="margin:0 0 4px">导出题包（发给别人）</h3>
        <div class="muted small">生成一个 <b>.qzpack</b> 文件，双击无效，交给对方在这个页面导入即可。题目里的图片一起打包。</div>
        <div class="grid2" style="margin-top:12px">
          <label class="field"><span>科目</span>
            <select id="ex-subject">${subjects.map(s => `<option value="${s.id}">${esc(s.name)}（${s.paper_count || 0} 卷）</option>`).join('')}</select></label>
          <label class="field"><span>试卷</span><select id="ex-paper"></select></label>
        </div>
        <button class="btn primary" id="ex-go" style="margin-top:6px">下载题包</button>
      </div>

      <div class="card" style="margin-top:14px">
        <h3 style="margin:0 0 4px">导入题包</h3>
        <div class="muted small">导入后题目会落到「科目」里；同名科目默认直接并入，勾上就是新建一个。</div>
        <div class="row" style="gap:10px;margin-top:12px;flex-wrap:wrap">
          <label class="btn file-btn">选 .qzpack<input type="file" id="im-file" accept=".qzpack,.zip" hidden></label>
          <label class="row" style="gap:6px;align-items:center"><input type="checkbox" id="im-new" style="width:auto">
            <span class="small">强制新建科目</span></label>
        </div>
        <div id="im-preview" class="muted small" style="margin-top:10px"></div>
      </div>

      <div class="card" style="margin-top:14px">
        <h3 style="margin:0 0 4px">整库备份</h3>
        <div class="muted small">把题目、图片、错题本全打成一个 zip（不含视频和书，那俩体积大）。换电脑时解压到 data 目录覆盖即可。</div>
        <a class="btn" href="/api/backup" style="margin-top:12px;display:inline-block">下载备份</a>
      </div>`;

    const fillPapers = async (sid) => {
      const list = await API.subjects.papers(sid);
      const sel = box.querySelector('#ex-paper');
      sel.innerHTML = list.map(p => `<option value="${p.id}">${esc(p.title)}（${p.question_count} 题）</option>`).join('')
        || '<option value="">这个科目还没试卷</option>';
      box.querySelector('#ex-go').disabled = !list.length;
    };
    const sel = box.querySelector('#ex-subject');
    if (subjects.length) await fillPapers(subjects[0].id);
    sel.onchange = () => fillPapers(+sel.value);
    box.querySelector('#ex-go').onclick = () => {
      const pid = box.querySelector('#ex-paper').value;
      if (!pid) return;
      location.href = `/api/papers/${pid}/pack`;
      toast('开始下载题包');
    };

    box.querySelector('#im-file').onchange = async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      const pv = box.querySelector('#im-preview');
      pv.textContent = '读取中…';
      try {
        const r = await API.packs.inspect(fd);
        const mm = r.manifest || {};
        pv.innerHTML = `<div class="pack-info">
          <b>${esc(mm.paper || f.name)}</b> · 科目「${esc(mm.subject || '未标注')}」<br>
          ${r.questions} 题 · ${r.media} 张图 · 导出时间 ${esc(mm.created_at || '未知')}</div>
          <button class="btn primary sm" id="im-go" style="margin-top:10px">确认导入</button>`;
        box.querySelector('#im-go').onclick = async () => {
          const fd2 = new FormData();
          fd2.append('file', f);
          fd2.append('as_new_subject', box.querySelector('#im-new').checked ? 'true' : 'false');
          try {
            const out = await API.packs.import(fd2);
            toast(`导入 ${out.questions} 题`);
            location.hash = `#/s/${out.subject_id}`;
          } catch (err) { toast(err.message, 'err'); }
        };
      } catch (err) {
        pv.innerHTML = `<span style="color:var(--red)">${esc(err.message)}</span>`;
      }
    };
  },

  renderAbout(box) {
    box.innerHTML = `
      <div class="card">
        <h3 style="margin:0 0 10px">题库刷题 · 本地版</h3>
        <div class="kv-table">
          <div><span>数据存放</span><code id="ab-db">读取中…</code></div>
          <div><span>题目</span><b id="ab-q">–</b></div>
          <div><span>解析引擎</span><span>python-docx + PyMuPDF（扫描件走 RapidOCR）</span></div>
          <div><span>公式</span><span>Word 公式经 pandoc 转 MathML，纯文本上下标自动还原</span></div>
        </div>
        <div class="muted small" style="margin-top:12px">
          双击窗口外的地方不会关；数据随时可整库备份。遇到解析歪了，去校对页直接改，比重新上传快。
        </div>
      </div>`;
    API.get('/api/health').then(h => {
      const dbEl = document.querySelector('#ab-db');
      if (dbEl) dbEl.textContent = h.db;
    }).catch(() => {});
    API.subjects.list().then(list => {
      const q = document.querySelector('#ab-q');
      if (q) q.textContent = `${list.reduce((a, s) => a + (s.question_count || 0), 0)} 题 / ${list.length} 科目`;
    }).catch(() => {});
  },
};
