/* 首页：科目列表 / 科目详情 / 上传解析 */
const Home = {
  async render() {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const subjects = await API.subjects.list();
    main.innerHTML = `
      <div class="page-head">
        <div>
          <h1 class="page-title">我的题库</h1>
          <div class="page-sub">按科目管理试卷，上传 Word / PDF 自动拆题</div>
        </div>
        <button class="btn primary" id="new-subj">+ 新建科目</button>
      </div>
      <div class="grid c3" id="subj-grid"></div>`;

    const grid = $('#subj-grid');
    if (!subjects.length) {
      grid.outerHTML = `<div class="card empty">
        <h3>还没有科目</h3>
        <div>先建一个科目，比如「高中数学」，再往里上传试卷。</div>
        <div style="margin-top:16px"><button class="btn primary" onclick="document.getElementById('new-subj').click()">新建科目</button></div>
      </div>`;
    }
    subjects.forEach(s => {
      const card = h(`<div class="card subj-card">
        <div class="row"><h3>${esc(s.name)}</h3><span class="spacer"></span>
          <button class="btn ghost sm" data-act="del" title="删除科目">✕</button></div>
        <div class="subj-meta"><span>${s.paper_count} 份试卷</span><span>${s.question_count} 道题</span></div>
        <div class="row" style="margin-top:6px">
          <button class="btn sm" data-act="open">进入</button>
          <button class="btn sm" data-act="practice">随机练习</button>
        </div>
      </div>`);
      card.querySelector('[data-act=open]').onclick = () => location.hash = `#/s/${s.id}`;
      card.querySelector('[data-act=practice]').onclick = () => {
        location.hash = `#/p?subject=${s.id}&mode=random&count=20`;
      };
      card.querySelector('[data-act=del]').onclick = async (e) => {
        e.stopPropagation();
        if (!await confirmBox(`删除科目「${s.name}」及其全部试卷、题目、练习记录？`, '删除')) return;
        await API.subjects.remove(s.id);
        toast('已删除');
        Home.render();
      };
      grid.appendChild(card);
    });

    $('#new-subj').onclick = () => {
      const m = modal({
        title: '新建科目',
        body: `<label class="field"><span>科目名称</span><input type="text" id="sn" placeholder="例如：高中数学 / 计算机网络 / 执业医师"></label>
               <label class="field"><span>备注（可选）</span><input type="text" id="snote" placeholder="例如：2026 高考一轮"></label>`,
        footer: `<button class="btn" data-close>取消</button><button class="btn primary" data-ok>创建</button>`,
      });
      m.el.querySelector('#sn').focus();
      const ok = async () => {
        const name = m.el.querySelector('#sn').value.trim();
        if (!name) return toast('写个名字', 'err');
        try {
          const s = await API.subjects.create(name, m.el.querySelector('#snote').value.trim());
          m.close();
          toast('已创建');
          location.hash = `#/s/${s.id}`;
          Home.render();
        } catch (e) { toast(e.message, 'err'); }
      };
      m.el.querySelector('[data-ok]').onclick = ok;
      m.el.querySelector('#sn').addEventListener('keydown', e => { if (e.key === 'Enter') ok(); });
    };
  },

  async renderSubject(sid) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const [subjects, papers, stats] = await Promise.all([
      API.subjects.list(), API.subjects.papers(sid), API.subjects.stats(sid),
    ]);
    const subj = subjects.find(s => s.id === sid) || { name: '科目' };
    const acc = stats.answered ? Math.round(stats.correct / stats.answered * 100) : 0;

    main.innerHTML = `
      <div class="page-head">
        <div>
          <h1 class="page-title">${esc(subj.name)}</h1>
          <div class="page-sub">
            ${papers.length} 份试卷 · ${stats.question_count} 道题
            ${stats.answered ? ` · 累计作答 ${stats.answered} 次，正确率 ${acc}%` : ''}
          </div>
        </div>
        <div class="row">
          <button class="btn" id="btn-video">视频</button>
          <button class="btn" id="btn-wrong">错题本</button>
          <button class="btn primary" id="btn-upload">+ 上传试卷</button>
        </div>
      </div>
      <div class="card" id="paper-box"></div>`;

    $('#btn-wrong').onclick = () => { location.hash = `#/wrong?subject=${sid}`; };
    $('#btn-video').onclick = () => { location.hash = `#/s/${sid}/videos`; };
    $('#btn-upload').onclick = () => Home.uploadDialog(sid, subj.name);

    const box = $('#paper-box');
    if (!papers.length) {
      box.innerHTML = `<div class="empty"><h3>这个科目还没有试卷</h3>
        <div>支持 .docx / 文字版 PDF / 扫描版 PDF（自动 OCR）</div></div>`;
      return;
    }
    box.innerHTML = `<table class="tbl">
      <thead><tr><th>试卷</th><th style="width:70px">题数</th><th style="width:80px">总分</th>
      <th style="width:96px">来源</th><th style="width:110px">时间</th><th style="width:300px"></th></tr></thead>
      <tbody></tbody></table>`;
    const tbody = box.querySelector('tbody');
    papers.forEach(p => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><div style="font-weight:600">${esc(p.title)}</div>
            <div class="small muted">${p.score_enabled ? '计分模式' : '练习模式'} · ${p.source_type || '—'}</div></td>
        <td>${p.question_count}</td>
        <td>${p.score_enabled ? p.total_score : '—'}</td>
        <td><span class="badge">${esc(p.source_type || '—')}</span></td>
        <td class="small muted">${esc(fmtTime(p.created_at))}</td>
        <td><div class="row" style="justify-content:flex-end;gap:6px"></div></td>`;
      const acts = tr.querySelector('.row');
      const mk = (label, cls, fn) => {
        const b = document.createElement('button');
        b.className = 'btn sm ' + (cls || '');
        b.textContent = label;
        b.onclick = fn;
        acts.appendChild(b);
      };
      mk('校对', '', () => location.hash = `#/r/${p.id}`);
      mk('练习', '', () => location.hash = `#/p?paper=${p.id}&mode=paper`);
      mk('模拟考', '', () => location.hash = `#/p?paper=${p.id}&mode=exam`);
      mk('设置', '', () => Home.paperSettings(p, () => Home.renderSubject(sid)));
      mk('删除', 'danger', async () => {
        if (!await confirmBox(`删除试卷「${p.title}」及其中 ${p.question_count} 道题？`, '删除')) return;
        await API.papers.remove(p.id);
        toast('已删除');
        Home.renderSubject(sid);
      });
      tbody.appendChild(tr);
    });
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

  uploadDialog(sid, subjectName) {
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
      title: `上传到「${subjectName}」`,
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
