/* 错题本 / 收藏夹 */
const Misc = {
  async renderWrong(params) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const subjects = await API.subjects.list();
    const sid = params && params.get('subject') ? +params.get('subject') : null;
    const rows = await API.wrongbook(sid);

    main.innerHTML = `
      <div class="page-head">
        <div><h1 class="page-title">错题本</h1>
          <div class="page-sub">按最近做错排序 · 共 ${rows.length} 题</div></div>
        <div class="row">
          <select id="m-subject" style="min-width:160px">
            <option value="">全部科目</option>
            ${subjects.map(s => `<option value="${s.id}" ${s.id === sid ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}
          </select>
          <button class="btn primary" id="m-drill" ${rows.length ? '' : 'disabled'}>错题重刷</button>
        </div>
      </div>
      <div class="card card-pad" id="m-list"></div>`;

    $('#m-subject').onchange = (e) => {
      const v = e.target.value;
      location.hash = '#/wrong' + (v ? `?subject=${v}` : '');
    };
    $('#m-drill').onclick = async () => {
      try {
        const r = await API.practice.start({ mode: 'wrong', subject_id: sid || undefined, reveal: 'end', order: 'seq' });
        location.hash = `#/p/${r.session_id}`;
      } catch (e) { toast(e.message, 'err'); }
    };

    const box = $('#m-list');
    if (!rows.length) {
      box.innerHTML = `<div class="empty">还没有错题，继续加油</div>`;
      return;
    }
    rows.forEach(it => {
      const q = it.question || it;
      const el = h(`<div class="result-item">
        <div class="row" style="margin-bottom:8px">
          <span class="qnum">${q.seq || ''}</span> ${typeBadge(q.qtype, q.type_label)}
          <span class="small muted">${[it.subject_name, it.paper_title].filter(Boolean).map(esc).join(' · ')}</span>
          <span class="spacer"></span>
          <span class="small muted">错 ${it.wrong_times || it.wrong_count || 1} 次</span>
          <button class="btn sm" data-act="rm">移出</button>
        </div>
        ${q.material ? `<details class="material-box" open><summary class="material-tag">阅读材料</summary><div class="rich">${q.material}</div></details>` : ''}
        <div class="rich" style="margin-bottom:8px">${q.stem || ''}</div>
        <div class="rich" style="font-size:13px;color:var(--ink-3)">${(q.options || []).map(o => `<div>${esc(o.key)}. ${o.text}</div>`).join('')}</div>
        <div class="answer-line" style="margin-top:8px"><span class="lbl">答案</span><span class="answer-val">${esc(q.answer || '—')}</span></div>
        ${q.analysis ? `<div class="analysis rich" style="margin-top:6px">${q.analysis}</div>` : ''}
      </div>`);
      el.querySelector('[data-act="rm"]').onclick = async () => {
        await API.clearWrong(q.id);
        el.remove();
        toast('已移出错题本');
      };
      box.appendChild(el);
    });
  },

  async renderFav(params) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const subjects = await API.subjects.list();
    const sid = params && params.get('subject') ? +params.get('subject') : null;
    const rows = await API.favorites(sid);

    main.innerHTML = `
      <div class="page-head">
        <div><h1 class="page-title">收藏夹</h1>
          <div class="page-sub">共 ${rows.length} 题</div></div>
        <div class="row">
          <select id="m-subject" style="min-width:160px">
            <option value="">全部科目</option>
            ${subjects.map(s => `<option value="${s.id}" ${s.id === sid ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}
          </select>
          <button class="btn primary" id="m-drill" ${rows.length ? '' : 'disabled'}>刷收藏题</button>
        </div>
      </div>
      <div class="card card-pad" id="m-list"></div>`;

    $('#m-subject').onchange = (e) => {
      const v = e.target.value;
      location.hash = '#/fav' + (v ? `?subject=${v}` : '');
    };
    $('#m-drill').onclick = async () => {
      try {
        const r = await API.practice.start({ mode: 'fav', subject_id: sid || undefined, reveal: 'end', order: 'seq' });
        location.hash = `#/p/${r.session_id}`;
      } catch (e) { toast(e.message, 'err'); }
    };

    const box = $('#m-list');
    if (!rows.length) { box.innerHTML = `<div class="empty">还没有收藏</div>`; return; }
    rows.forEach(it => {
      const q = it.question || it;
      const el = h(`<div class="result-item">
        <div class="row" style="margin-bottom:8px">
          <span class="qnum">${q.seq || ''}</span> ${typeBadge(q.qtype, q.type_label)}
          <span class="small muted">${[it.subject_name, it.paper_title].filter(Boolean).map(esc).join(' · ')}</span>
          <span class="spacer"></span>
          <button class="btn sm" data-act="rm">取消收藏</button>
        </div>
        ${q.material ? `<details class="material-box" open><summary class="material-tag">阅读材料</summary><div class="rich">${q.material}</div></details>` : ''}
        <div class="rich" style="margin-bottom:8px">${q.stem || ''}</div>
        <div class="rich" style="font-size:13px;color:var(--ink-3)">${(q.options || []).map(o => `<div>${esc(o.key)}. ${o.text}</div>`).join('')}</div>
        <div class="answer-line" style="margin-top:8px"><span class="lbl">答案</span><span class="answer-val">${esc(q.answer || '—')}</span></div>
        ${q.analysis ? `<div class="analysis rich" style="margin-top:6px">${q.analysis}</div>` : ''}
      </div>`);
      el.querySelector('[data-act="rm"]').onclick = async () => {
        await API.unfav(q.id);
        el.remove();
        toast('已取消收藏');
      };
      box.appendChild(el);
    });
  },
};
