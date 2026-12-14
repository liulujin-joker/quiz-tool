/* AI：讲解弹窗、主观题批改、接口设置页 */

const AI = {
  /* ---------------- 流式讲解 ---------------- */
  async explain(q, opts = {}) {
    const m = modal({
      title: `AI 讲解 · 第 ${q.seq} 题`,
      wide: true,
      body: `
        <div class="ai-bar">
          <span class="small muted" id="ai-prov">正在连接…</span>
          <span class="spacer"></span>
          <button class="btn sm" id="ai-restart" style="display:none">重新生成</button>
          <button class="btn sm" id="ai-copy" style="display:none">复制</button>
          <button class="btn sm" id="ai-stop" style="display:none">停止</button>
        </div>
        <div class="ai-out md" id="ai-out"><span class="spin"></span> <span class="muted">正在请求…</span></div>`,
      footer: `<button class="btn" data-close>关闭</button>
        <button class="btn primary" id="ai-settings">接口设置</button>`,
    });
    const out = m.el.querySelector('#ai-out');
    const prov = m.el.querySelector('#ai-prov');
    const btnStop = m.el.querySelector('#ai-stop');
    const btnCopy = m.el.querySelector('#ai-copy');
    const btnAgain = m.el.querySelector('#ai-restart');
    m.el.querySelector('#ai-settings').onclick = () => { m.close(); location.hash = '#/ai'; };

    // 已经生成过就先显示缓存，点重新生成再请求
    let cached = '';
    try { cached = (await API.ai.notes(q.id)).note || ''; } catch (e) { /* 忽略 */ }
    if (cached && !opts.force) {
      out.innerHTML = mdLite(cached);
      prov.textContent = '上次生成的内容（点「重新生成」重跑）';
      btnAgain.style.display = '';
      btnCopy.style.display = '';
      btnAgain.onclick = () => { AI.explain(q, { force: true }); m.close(); };
      btnCopy.onclick = () => { navigator.clipboard.writeText(cached); toast('已复制'); };
      return;
    }

    let ctrl = new AbortController();
    btnStop.style.display = '';
    const run = async () => {
      out.innerHTML = '<span class="spin"></span> <span class="muted">正在请求…</span>';
      let text = '';
      try {
        const res = await fetch('/api/ai/explain', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question_id: q.id }),
          signal: ctrl.signal,
        });
        if (!res.ok) {
          let msg = 'HTTP ' + res.status;
          try { msg = (await res.json()).detail || msg; } catch (e) { /* ignore */ }
          throw new Error(msg);
        }
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = '';
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          const parts = buf.split('\n\n');
          buf = parts.pop();
          for (const p of parts) {
            const line = p.trim();
            if (!line.startsWith('data:')) continue;
            let j;
            try { j = JSON.parse(line.slice(5).trim()); } catch (e) { continue; }
            if (j.error) throw new Error(j.error);
            if (j.delta) {
              text += j.delta;
              out.innerHTML = mdLite(text);
              out.scrollTop = out.scrollHeight;
            }
            if (j.provider) prov.textContent = '由 ' + j.provider + ' 生成';
            if (j.done) {
              prov.textContent = '由 ' + (j.provider || 'AI') + ' 生成 · 已保存';
            }
          }
        }
        if (!text.trim()) out.innerHTML = '<span class="muted">没有收到内容，检查接口设置。</span>';
        btnCopy.style.display = '';
        btnCopy.onclick = () => { navigator.clipboard.writeText(text); toast('已复制'); };
        btnAgain.style.display = '';
        btnAgain.onclick = run;
      } catch (e) {
        if (e.name === 'AbortError') {
          out.innerHTML = mdLite(text) + '<div class="small muted" style="margin-top:8px">已停止</div>';
        } else {
          out.innerHTML = `<div class="ai-err">${esc(e.message)}</div>
            <div class="small muted" style="margin-top:8px">先确认「接口设置」里填了服务地址、模型名和 Key。</div>`;
        }
      } finally {
        btnStop.style.display = 'none';
      }
    };
    btnStop.onclick = () => { ctrl.abort(); };
    btnAgain.onclick = () => { ctrl = new AbortController(); run(); };
    run();
  },

  /* ---------------- 主观题批改 ---------------- */
  async grade(q, userAnswer, scoreEl) {
    if (!userAnswer || !userAnswer.trim()) return toast('先写答案再让 AI 批改', 'err');
    const m = modal({
      title: `AI 批改 · 第 ${q.seq} 题`,
      body: `<div class="small muted" style="margin-bottom:8px">参考答案</div>
        <div class="rich answer-box" style="margin:0 0 12px">${q.analysis ? q.analysis : esc(q.answer || '（无）')}</div>
        <div class="small muted" style="margin-bottom:8px">我的作答</div>
        <div class="rich answer-box" style="margin:0;white-space:pre-wrap">${esc(userAnswer)}</div>
        <div id="grade-out"></div>`,
      footer: `<button class="btn" data-close>关闭</button>`,
    });
    const out = m.el.querySelector('#grade-out');
    out.innerHTML = '<div class="small muted" style="margin-top:12px"><span class="spin"></span> AI 批改中…</div>';
    try {
      const r = await API.ai.grade(q.id, userAnswer);
      const pct = r.full ? Math.round((r.score / r.full) * 100) : 0;
      out.innerHTML = `
        <div class="grade-box">
          <div class="grade-score">${r.score}<small> / ${r.full} 分</small>
            <span class="badge ${pct >= 80 ? 'green' : pct >= 50 ? 'amber' : 'red'}">${pct}%</span>
          </div>
          <div class="small muted">${esc(r.provider || '')}</div>
          <div class="md" style="margin-top:10px">${mdLite(r.comment || '')}</div>
          <div class="row" style="margin-top:12px">
            <button class="btn sm primary" id="grade-apply">采纳这个分数</button>
          </div>
        </div>`;
      const btn = out.querySelector('#grade-apply');
      btn.onclick = async () => {
        try {
          await API.practice.answer(q.sid || q.session_id, { question_id: q.id, self_score: r.score });
          toast('已采纳');
          m.close();
          if (typeof Practice !== 'undefined' && Practice.PS) Practice.renderResult(Practice.PS.sid);
        } catch (e) { toast(e.message, 'err'); btn.disabled = true; }
      };
    } catch (e) {
      out.innerHTML = `<div class="ai-err" style="margin-top:12px">${esc(e.message)}</div>`;
    }
  },

  /* ---------------- 无答案题：做/对答案时让 AI 现场解 ---------------- */
  async solve(q, mount) {
    if (!mount) return;
    mount.innerHTML = `<div class="small muted" style="margin-top:8px"><span class="spin"></span> AI 正在解题…</div>`;
    try {
      const r = await API.ai.answer(q.id);
      const isCode = q.qtype === 'code';
      mount.innerHTML = `
        <div class="ai-ans" style="margin-top:10px">
          <div class="small muted">AI 现场答案 · ${esc(r.provider || 'AI')} / ${esc(r.model || '')}${r.cached ? ' · 已缓存' : ''} · 仅供参考</div>
          ${isCode
            ? `<pre class="code-block">${esc(r.answer || '')}</pre>`
            : `<div class="answer-line"><span class="lbl">AI 答案</span><span class="answer-val">${esc(r.answer || '')}</span></div>`}
          ${r.explain ? `<div class="rich analysis" style="margin-top:8px">${mdLite(r.explain)}</div>` : ''}
        </div>`;
    } catch (e) {
      mount.innerHTML = `<div class="ai-err" style="margin-top:8px">${esc(e.message)}</div>`;
    }
  },

  /* ---------------- 接口设置页 ---------------- */
  async renderSettings() {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const list = await API.ai.providers();
    const rows = list.map((p, i) => `
      <div class="prov-row ${p.is_default ? 'on' : ''}" data-id="${p.id}">
        <div class="prov-main">
          <div class="prov-name">${esc(p.name)}
            ${p.is_default ? '<span class="badge green">默认</span>' : ''}
            ${p.has_key ? '<span class="badge">已存 Key</span>' : '<span class="badge amber">无 Key</span>'}
          </div>
          <div class="small muted">${esc(p.model)} · ${esc(p.base_url)}</div>
        </div>
        <div class="row">
          <button class="btn sm" data-act="test">测试</button>
          <button class="btn sm" data-act="edit">编辑</button>
          ${p.is_default ? '' : '<button class="btn sm" data-act="def">设为默认</button>'}
          <button class="btn sm danger" data-act="del">删除</button>
        </div>
      </div>`).join('');

    main.innerHTML = `
      <div class="page-head">
        <div><h1 class="page-title">AI 接口</h1>
          <div class="page-sub">填任意 OpenAI 兼容接口；不填也能用本地题库，只是没有 AI 讲解和批改</div></div>
        <button class="btn primary" id="prov-add">＋ 添加服务</button>
      </div>
      <div class="card card-pad">
        ${rows || '<div class="muted" style="padding:10px 0">还没有配置任何 AI 服务。</div>'}
      </div>
      <div class="card card-pad" style="margin-top:16px">
        <h3 style="margin:0 0 10px;font-size:14px">常见填法</h3>
        <table class="tbl">
          <thead><tr><th>服务</th><th>服务地址</th><th>模型名示例</th></tr></thead>
          <tbody>
            <tr><td>DeepSeek</td><td><code>https://api.deepseek.com/v1</code></td><td>deepseek-chat</td></tr>
            <tr><td>OpenAI</td><td><code>https://api.openai.com/v1</code></td><td>gpt-4o-mini</td></tr>
            <tr><td>通义千问</td><td><code>https://dashscope.aliyuncs.com/compatible-mode/v1</code></td><td>qwen-plus</td></tr>
            <tr><td>Kimi</td><td><code>https://api.moonshot.cn/v1</code></td><td>moonshot-v1-8k</td></tr>
            <tr><td>智谱</td><td><code>https://open.bigmodel.cn/api/paas/v4</code></td><td>glm-4-flash</td></tr>
            <tr><td>本地 Ollama</td><td><code>http://127.0.0.1:11434/v1</code></td><td>qwen2.5:7b</td></tr>
          </tbody>
        </table>
        <div class="small muted" style="margin-top:10px">Key 只存本机 <code>data/quiz.db</code>，不会外传；只有你点「AI 讲解 / AI 批改」时才发请求。</div>
      </div>`;

    main.querySelector('#prov-add').onclick = () => AI.editProvider(null, () => AI.renderSettings());
    $$('.prov-row', main).forEach(row => {
      const id = +row.dataset.id;
      const p = list.find(x => x.id === id);
      row.querySelectorAll('[data-act]').forEach(b => {
        b.onclick = async () => {
          const act = b.dataset.act;
          if (act === 'edit') return AI.editProvider(p, () => AI.renderSettings());
          if (act === 'def') { await API.ai.updateProvider(id, { is_default: true }); return AI.renderSettings(); }
          if (act === 'del') {
            if (!await confirmBox('删除这个 AI 服务？')) return;
            await API.ai.removeProvider(id);
            return AI.renderSettings();
          }
          if (act === 'test') {
            b.disabled = true; b.textContent = '测试中…';
            try {
              const r = await API.ai.test(id);
              if (r.ok) toast(`连通：${r.reply || '可用'}${r.models_count ? ' · 模型 ' + r.models_count + ' 个' : ''}`, 'ok');
              else toast('失败：' + (r.error || '未知错误'), 'err');
            } catch (e) { toast(e.message, 'err'); }
            b.disabled = false; b.textContent = '测试';
          }
        };
      });
    });
  },

  editProvider(p, done) {
    const isNew = !p;
    const m = modal({
      title: isNew ? '添加 AI 服务' : '编辑 AI 服务',
      body: `
        <label class="field"><span>名称</span><input id="p-name" value="${esc(p ? p.name : '')}" placeholder="例如 DeepSeek"></label>
        <label class="field" style="margin-top:10px"><span>服务地址（OpenAI 兼容的 base_url，含 /v1）</span>
          <input id="p-base" value="${esc(p ? p.base_url : '')}" placeholder="https://api.deepseek.com/v1"></label>
        <label class="field" style="margin-top:10px"><span>模型名</span>
          <input id="p-model" value="${esc(p ? p.model : '')}" placeholder="deepseek-chat"></label>
        <label class="field" style="margin-top:10px"><span>API Key${p && p.has_key ? '（留空 = 不修改已存的 Key）' : ''}</span>
          <input id="p-key" type="password" placeholder="${p && p.has_key ? '已保存，如需更换再填' : 'sk-...'}"></label>
        <div class="row" style="margin-top:12px;gap:16px">
          <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="p-def" ${p && p.is_default ? 'checked' : ''}> 设为默认</label>
          <label style="display:flex;align-items:center;gap:6px">temperature
            <input id="p-temp" style="width:80px" value="${p ? p.temperature : 0.3}"></label>
        </div>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="p-ok">保存</button>`,
    });
    m.el.querySelector('#p-ok').onclick = async () => {
      const d = {
        name: m.el.querySelector('#p-name').value.trim(),
        base_url: m.el.querySelector('#p-base').value.trim(),
        model: m.el.querySelector('#p-model').value.trim(),
        api_key: m.el.querySelector('#p-key').value,
        is_default: m.el.querySelector('#p-def').checked,
        temperature: parseFloat(m.el.querySelector('#p-temp').value) || 0.3,
      };
      try {
        if (isNew) await API.ai.createProvider(d);
        else await API.ai.updateProvider(p.id, d);
        m.close(); toast('已保存'); done();
      } catch (e) { toast(e.message, 'err'); }
    };
  },
};
