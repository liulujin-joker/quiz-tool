/* 练习：配置 → 答题 → 结果 */
const Practice = {
  PS: null,

  /* ---------------- 配置页 ---------------- */
  async renderConfig(params) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const subjects = await API.subjects.list();
    if (!subjects.length) {
      main.innerHTML = `<div class="empty"><h3>先建一个科目</h3>
        <div><a href="#/">回到题库首页</a></div></div>`;
      return;
    }
    const q = params || new URLSearchParams(location.hash.split('?')[1] || '');
    const nodeParam = q.get('node') ? +q.get('node') : null;
    let nodeInfo = null;
    if (nodeParam) { try { nodeInfo = await API.study.node(nodeParam); } catch (e) { nodeInfo = null; } }
    const curSubject = (nodeInfo && nodeInfo.subject_id) || +(q.get('subject') || subjects[0].id);
    const curMode = q.get('mode') || 'paper';
    const curPaper = q.get('paper');

    const papersAll = {};
    await Promise.all(subjects.map(async s => { papersAll[s.id] = await API.subjects.papers(s.id); }));
    if (nodeInfo && nodeInfo.subject_id) papersAll[nodeInfo.subject_id] = nodeInfo.papers || [];

    main.innerHTML = `
      <div class="page-head">
        <div><h1 class="page-title">开始练习</h1>
          <div class="page-sub">选模式、范围和对答案方式</div></div>
      </div>
      <div class="card card-pad" style="max-width:780px">
        <div class="small muted" style="margin-bottom:8px">练习模式</div>
        <div class="row" id="mode-row" style="margin-bottom:20px">
          ${[['paper', '整套卷'], ['type', '按题型'], ['random', '随机抽题'], ['wrong', '错题重刷'], ['fav', '收藏夹'], ['exam', '模拟考（限时）']]
            .map(([k, l]) => `<button class="btn ${k === curMode ? 'on' : ''}" data-mode="${k}">${l}</button>`).join('')}
        </div>

        <div class="grid c2">
          <label class="field"><span>科目</span>
            <select id="c-subject">${subjects.map(s => `<option value="${s.id}" ${s.id === curSubject ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}</select>
          </label>
          <label class="field"><span>试卷</span>
            <select id="c-paper"></select>
          </label>
        </div>

        <div class="small muted" style="margin:6px 0 8px">题型（不选 = 全部）</div>
        <div class="row" id="type-row" style="margin-bottom:18px">
          ${TYPE_ORDER.map(t => `<button class="btn sm" data-type="${t}">${TYPE_LABEL[t]}</button>`).join('')}
        </div>

        <div class="grid c2">
          <label class="field"><span id="c-count-label">题量（0 = 全部；按「顺序」决定取哪几题）</span>
            <input type="number" id="c-count" min="0" value="0">
          </label>
          <label class="field"><span>顺序</span>
            <select id="c-order"><option value="seq">按原顺序</option><option value="random">乱序</option></select>
          </label>
          <label class="field"><span>对答案时机</span>
            <select id="c-reveal">
              <option value="immediate">每题答完立即看答案</option>
              <option value="end">全部做完再对答案</option>
            </select>
          </label>
          <label class="field"><span>限时（分钟，0 = 不限时）</span>
            <input type="number" id="c-minutes" min="0" value="0">
          </label>
        </div>

        <div class="row" style="margin-top:8px">
          <span class="small muted" id="c-hint"></span>
          <span class="spacer"></span>
          <button class="btn primary" id="c-start">开始 →</button>
        </div>
      </div>`;

    let mode = curMode;
    const typeSel = new Set();

    const refreshPapers = () => {
      const sid = +$('#c-subject').value;
      const list = papersAll[sid] || [];
      const sel = $('#c-paper');
      sel.innerHTML = `<option value="">${nodeInfo ? '（本范围全部题目）' : '（本科目全部题目）'}</option>` +
        list.map(p => `<option value="${p.id}">${esc(p.title)} · ${p.question_count} 题</option>`).join('');
      if (curPaper && list.some(p => p.id === +curPaper)) sel.value = curPaper;
      if (mode === 'paper' || mode === 'exam') {
        if (list.length) sel.value = list[0].id;
      }
      refreshHint();
    };

    const refreshHint = () => {
      const sid = +$('#c-subject').value;
      const pid = $('#c-paper').value;
      let n = 0;
      if (pid) {
        const p = (papersAll[sid] || []).find(x => x.id === +pid);
        n = p ? p.question_count : 0;
      } else if (nodeInfo) {
        n = nodeInfo.question_count || 0;
      } else {
        n = subjects.find(s => s.id === sid)?.question_count || 0;
      }
      $('#c-hint').textContent = `范围内共 ${n} 道题`;
    };

    $('#c-subject').onchange = refreshPapers;
    $('#c-paper').onchange = refreshHint;
    // 题量在所有模式都生效，输入框永远可改
    const syncCount = () => {
      const cnt = $('#c-count');
      if (!cnt) return;
      cnt.disabled = false;
      cnt.style.opacity = 1;
      const lab = $('#c-count-label');
      if (lab) lab.textContent = '题量（0 = 全部；按「顺序」决定取哪几题）';
    };

    $$('#mode-row .btn').forEach(b => {
      b.onclick = () => {
        mode = b.dataset.mode;
        $$('#mode-row .btn').forEach(x => x.classList.toggle('on', x === b));
        if (mode === 'paper' || mode === 'exam') {
          const list = papersAll[+$('#c-subject').value] || [];
          if (list.length && !$('#c-paper').value) $('#c-paper').value = list[0].id;
        }
        if (mode === 'exam') { $('#c-reveal').value = 'end'; $('#c-minutes').value = 120; }
        syncCount();
        refreshHint();
      };
    });
    $$('#type-row .btn').forEach(b => {
      b.onclick = () => {
        const t = b.dataset.type;
        if (typeSel.has(t)) { typeSel.delete(t); b.classList.remove('on'); }
        else { typeSel.add(t); b.classList.add('on'); }
      };
    });

    refreshPapers();
    syncCount();
    if (nodeInfo) {
      $('#c-subject').disabled = true;
      const sub = document.querySelector('.page-sub');
      if (sub) sub.textContent = `范围：${nodeInfo.node.title} · 选模式和对答案方式`;
    }

    $('#c-start').onclick = async () => {
      const cfg = {
        mode,
        subject_id: +$('#c-subject').value,
        paper_id: $('#c-paper').value ? +$('#c-paper').value : null,
        qtypes: [...typeSel],
        count: +$('#c-count').value || 0,
        order: $('#c-order').value,
        reveal: $('#c-reveal').value,
        minutes: +$('#c-minutes').value || 0,
      };
      if (nodeParam) cfg.node_id = nodeParam;
      if (mode === 'exam') cfg.reveal = 'end';
      try {
        const r = await API.practice.start(cfg);
        location.hash = `#/p/${r.session_id}`;
      } catch (e) { toast(e.message, 'err'); }
    };
  },

  /* ---------------- 答题页 ---------------- */
  async renderSession(sid) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const data = await API.practice.get(sid);
    if (data.session.status === 'done') { location.hash = `#/result/${sid}`; return; }
    if (!data.questions.length) {
      main.innerHTML = `<div class="empty"><h3>这套题没有题目</h3></div>`;
      return;
    }
    const sess = data.session;
    const cfg = data.config || {};
    const state = {};
    data.questions.forEach(q => { state[q.id] = { sel: [], text: '', locked: false, verdict: '', flagged: false }; });
    (data.attempts || []).forEach(a => {
      const st = state[a.question_id];
      if (!st) return;
      const v = a.user_answer || '';
      if (['single', 'multi', 'judge'].includes(a.question?.qtype || '')) { /* noop */ }
      st.text = v;
      if (/^[A-H]+$/.test(v)) st.sel = v.split('');
      st.flagged = !!a.flagged;
      const qq = data.questions.find(x => x.id === a.question_id) || {};
      const hasCodeTests = qq.qtype === 'code' && qq.extra && Array.isArray(qq.extra.tests) && qq.extra.tests.length > 0;
      st.needSelf = !(qq.answer || '').trim() && !hasCodeTests;
      if (cfg.reveal === 'end') st.locked = !!v;
      else if (v) {
        st.locked = true;
        if (a.self_grade) { st.selfGrade = a.self_grade; st.verdict = a.self_grade === 'right' ? 'right' : a.self_grade === 'half' ? 'half' : 'wrong'; }
        else if (!st.needSelf) {
          if (a.correct === 0.5) st.verdict = 'half';
          else st.verdict = a.correct === 1 ? 'right' : (a.correct === 0 ? 'wrong' : judgeLocal(qq, v));
        }
      }
    });

    this.PS = {
      sid, sess, cfg, questions: data.questions, idx: 0, state,
      reveal: cfg.reveal || 'immediate',
      startedAt: Date.parse(sess.started_at.replace(' ', 'T')) || Date.now(),
      minutes: cfg.minutes || 0,
      timer: null,
    };
    this.renderQuestion();
    this.startTimer();
  },

  startTimer() {
    const PS = this.PS;
    if (PS.timer) clearInterval(PS.timer);
    const tick = () => {
      const el = $('#qtimer');
      if (!el) return;
      if (PS.minutes) {
        const left = PS.minutes * 60000 - (Date.now() - PS.startedAt);
        if (left <= 0) { clearInterval(PS.timer); el.textContent = '00:00'; Practice.submit(true); return; }
        el.textContent = '⏳ ' + fmtDur(left);
        el.classList.toggle('warn', left < 60000);
      } else {
        el.textContent = '⏱ ' + fmtDur(Date.now() - PS.startedAt);
      }
    };
    PS.timer = setInterval(tick, 500);
    tick();
  },

  renderQuestion() {
    const PS = this.PS;
    const q = PS.questions[PS.idx];
    const st = PS.state[q.id];
    const main = $('#main');
    const done = PS.questions.filter(x => PS.state[x.id].locked || PS.state[x.id].text).length;

    main.innerHTML = `
      <div class="practice-wrap">
        <div class="pbar">
          <div class="small muted">${PS.sess.title || '练习'}</div>
          <div class="track"><i style="width:${(PS.idx + 1) / PS.questions.length * 100}%"></i></div>
          <div class="small muted">${PS.idx + 1} / ${PS.questions.length}</div>
          <div class="timer" id="qtimer"></div>
          <button class="btn sm" id="btn-submit">交卷</button>
        </div>
        <div class="card qcard" id="qcard"></div>
        <div class="navbar-q">
          <button class="btn" id="btn-prev" ${PS.idx === 0 ? 'disabled' : ''}>← 上一题</button>
          <button class="btn ${st.flagged ? 'on' : ''}" id="btn-flag">${st.flagged ? '★ 已标记' : '☆ 标记'}</button>
          <button class="btn" id="btn-fav">收藏本题</button>
          <span class="spacer"></span>
          <button class="btn primary" id="btn-next" ${PS.idx === PS.questions.length - 1 ? 'disabled' : ''}>下一题 →</button>
        </div>
        <div class="qdots" id="qdots"></div>
      </div>`;

    this.renderCard(q, st);
    this.renderDots();

    $('#btn-prev').onclick = () => this.go(-1);
    $('#btn-next').onclick = () => this.go(1);
    $('#btn-flag').onclick = () => {
      st.flagged = !st.flagged;
      this.save(q, st);
      this.renderQuestion();
    };
    $('#btn-fav').onclick = async () => {
      try { await API.fav(q.id); toast('已收藏'); } catch (e) { toast(e.message, 'err'); }
    };
    $('#btn-submit').onclick = () => this.submit(false);
  },

  renderCard(q, st) {
    const PS = this.PS;
    const card = $('#qcard');
    const showAns = PS.reveal === 'immediate' && st.locked;
    const multi = q.qtype === 'multi';
    card.innerHTML = `
      <div class="qmeta">
        <span class="qnum">${q.seq}</span>
        ${typeBadge(q.qtype, q.type_label)}
        <span>${q.score} 分</span>
        ${q.answer ? '' : '<span class="badge amber">无标准答案</span>'}
        <span class="spacer"></span>
        ${st.verdict ? `<span class="verdict ${st.verdict}">${st.verdict === 'right' ? '答对' : st.verdict === 'half' ? '部分正确' : '答错'}</span>` : ''}
      </div>
      ${q.material ? `<details class="material-box" open><summary class="material-tag">阅读材料</summary><div class="rich">${q.material}</div></details>` : ''}
      <div class="rich stem">${q.stem || '<i class="muted">（空题干）</i>'}</div>
      <div id="answer-area"></div>`;

    const area = card.querySelector('#answer-area');
    if (q.options && q.options.length) {
      const box = h(`<div class="opts"></div>`);
      q.options.forEach(o => {
        const sel = st.sel.includes(o.key);
        const cls = ['opt'];
        if (sel) cls.push('on');
        if (st.locked) cls.push('done');
        if (showAns && q.answer) {
          if (q.answer.includes(o.key)) cls.push('correct');
          else if (sel) cls.push('wrong');
        }
        const div = h(`<div class="${cls.join(' ')}"><div class="opt-key">${esc(o.key)}</div><div class="opt-body">${o.text}</div></div>`);
        if (!st.locked) div.onclick = () => this.pickOption(q, st, o.key);
        box.appendChild(div);
      });
      area.appendChild(box);
      if (multi && !st.locked) {
        const bar = h(`<div class="row" style="margin-top:12px"><span class="small muted">多选题：选完点确认</span><span class="spacer"></span>
          <button class="btn primary sm">确认答案</button></div>`);
        bar.querySelector('button').onclick = () => this.commit(q, st);
        area.appendChild(bar);
      }
    } else if (q.qtype === 'code') {
      const extra = q.extra || {};
      const tests = Array.isArray(extra.tests) ? extra.tests : [];
      const lang = extra.lang || 'python';
      const box = h(`<div class="code-wrap">
        <div class="row" style="margin-bottom:6px">
          <span class="badge">${lang === 'javascript' ? 'JavaScript (Node)' : 'Python'}</span>
          <span class="small muted">${tests.length ? `共 ${tests.length} 条测试用例，点「运行」看每条结果；提交时按测试用例真判` : '没有测试用例：可以自己写输入跑，交卷后自评或让 AI 对答案'}</span>
          <span class="spacer"></span>
          <button class="btn sm" id="btn-run">▶ 运行</button>
        </div>
        <textarea id="code-ta" class="code-ta" spellcheck="false" placeholder="在这里写代码">${esc(st.text || '')}</textarea>
        ${tests.length ? `<details class="code-tests" style="margin-top:8px"><summary class="small">测试用例</summary>
          <ol class="small">${tests.map(t => `<li><code>${esc(t.stdin || '')}</code> → <code>${esc(t.expected || '')}</code></li>`).join('')}</ol></details>`
          : `<div class="row" style="margin-top:8px"><span class="small muted">标准输入（可选）</span><input id="code-stdin" type="text" placeholder="运行用的输入" value="${esc(st.stdin || '')}"></div>`}
        <div id="code-out" class="code-out"></div>
      </div>`);
      const ta = box.querySelector('#code-ta');
      ta.value = st.text || '';
      ta.readOnly = st.locked;
      ta.oninput = () => { st.text = ta.value; };
      area.appendChild(box);
      const out = box.querySelector('#code-out');
      const runBtn = box.querySelector('#btn-run');
      runBtn.onclick = async () => {
        const stdinEl = box.querySelector('#code-stdin');
        if (stdinEl) st.stdin = stdinEl.value;
        runBtn.disabled = true;
        out.innerHTML = `<div class="small muted"><span class="spin"></span> 运行中…</div>`;
        try {
          const r = tests.length
            ? await API.code.run({ code: ta.value, lang, question_id: q.id })
            : await API.code.run({ code: ta.value, lang, stdin: st.stdin || '' });
          this.renderCodeOut(out, r, tests.length > 0);
        } catch (e) {
          out.innerHTML = `<div class="ai-err">${esc(e.message)}</div>`;
        } finally {
          runBtn.disabled = false;
        }
      };
      if (st.codeResult) this.renderCodeOut(out, st.codeResult, true);
      if (!st.locked) {
        const bar = h(`<div class="row" style="margin-top:10px"><span class="spacer"></span><button class="btn primary sm">提交答案</button></div>`);
        bar.querySelector('button').onclick = () => {
          const stdinEl = box.querySelector('#code-stdin');
          if (stdinEl) st.stdin = stdinEl.value;
          this.commit(q, st);
        };
        area.appendChild(bar);
      }
    } else if (q.qtype === 'judge') {
      const box = h(`<div class="opts"></div>`);
      ['对', '错'].forEach(k => {
        const sel = st.text === k;
        const cls = ['opt'];
        if (sel) cls.push('on');
        if (st.locked) cls.push('done');
        if (showAns && q.answer) {
          if (q.answer === k) cls.push('correct');
          else if (sel) cls.push('wrong');
        }
        const div = h(`<div class="${cls.join(' ')}"><div class="opt-key">${k}</div><div class="opt-body">${k === '对' ? '正确' : '错误'}</div></div>`);
        if (!st.locked) div.onclick = () => { st.text = k; st.sel = [k]; this.commit(q, st); };
        box.appendChild(div);
      });
      area.appendChild(box);
    } else if (q.qtype === 'blank' && q.extra && (q.extra.blank_n || 0) > 1) {
      const n = q.extra.blank_n;
      const vals = (st.text || '').split(/[；;]/);
      while (vals.length < n) vals.push('');
      const box = h(`<div class="blank-list"></div>`);
      for (let i = 0; i < n; i++) {
        const row = document.createElement('div');
        row.className = 'blank-row';
        row.innerHTML = `<span class="blank-no">第 ${i + 1} 空</span>`;
        const inp = document.createElement('input');
        inp.className = 'blank-inp';
        inp.type = 'text';
        inp.placeholder = `填写第 ${i + 1} 空`;
        inp.value = (vals[i] || '').trim();
        inp.disabled = st.locked;
        inp.oninput = () => {
          vals[i] = inp.value;
          st.text = vals.map(v => (v || '').trim()).join('；');
        };
        row.appendChild(inp);
        box.appendChild(row);
      }
      area.appendChild(box);
      if (!st.locked) {
        const bar = h(`<div class="row" style="margin-top:10px"><span class="spacer"></span><button class="btn primary sm">确认答案</button></div>`);
        bar.querySelector('button').onclick = () => this.commit(q, st);
        area.appendChild(bar);
      }
    } else {
      const isLong = ['short', 'term', 'calc', 'case', 'other'].includes(q.qtype);
      const box = h(`<div style="margin-top:4px">
        <textarea id="ta" placeholder="${isLong ? '写要点，提交后自评' : '填写答案'}" style="min-height:${isLong ? 120 : 60}px"></textarea>
      </div>`);
      const ta = box.querySelector('textarea');
      ta.value = st.text || '';
      ta.disabled = st.locked;
      ta.oninput = () => { st.text = ta.value; };
      area.appendChild(box);
      if (!st.locked) {
        const bar = h(`<div class="row" style="margin-top:10px"><span class="spacer"></span><button class="btn primary sm">确认答案</button></div>`);
        bar.querySelector('button').onclick = () => this.commit(q, st);
        area.appendChild(bar);
      }
    }

    const noAns = !(q.answer || '').trim();
    if (noAns && st.locked && st.needSelf) {
      area.appendChild(h(`<div class="answer-box">
        <div class="small muted">这道题文档里没有标准答案，按你的判断自评，会计入错题本</div>
        <div class="row" style="margin-top:8px" id="self-grade">
          <button class="btn sm" data-g="right">答对了</button>
          <button class="btn sm" data-g="half">半对</button>
          <button class="btn sm" data-g="wrong">答错了</button>
        </div></div>`));
      $$('#self-grade .btn', area).forEach(b => b.onclick = async () => {
        b.disabled = true;
        try {
          await API.practice.self(PS.sid, { question_id: q.id, grade: b.dataset.g });
          st.selfGrade = b.dataset.g;
          st.verdict = b.dataset.g === 'right' ? 'right' : b.dataset.g === 'half' ? 'half' : 'wrong';
          toast('已记录', 'ok');
          this.renderQuestion();
        } catch (e) { b.disabled = false; toast('保存失败：' + e.message, 'err'); }
      });
    }
    if (showAns) {
      if (noAns) {
        const aiBox = h(`<div class="answer-box">
          <div class="row">
            <button class="btn sm primary">✦ 让 AI 现场给答案</button>
            <span class="small muted">没有标准答案：做完这题再按需让 AI 解，只存在这道题的笔记里，不改题库</span>
          </div>
          <div id="ai-ans-mount"></div>
          ${q.analysis ? `<div class="analysis rich" style="margin-top:8px">${q.analysis}</div>` : ''}
        </div>`);
        aiBox.querySelector('button').onclick = async (ev) => {
          const btn = ev.currentTarget; btn.disabled = true;
          await AI.solve(q, aiBox.querySelector('#ai-ans-mount'));
          btn.disabled = false;
        };
        area.appendChild(aiBox);
      } else {
        const ans = h(`<div class="answer-box">
          <div class="answer-line"><span class="lbl">答案</span>${q.qtype === 'code'
            ? `<pre class="code-block">${esc(q.answer)}</pre>`
            : `<span class="answer-val">${esc(q.answer)}</span>`}</div>
          ${q.analysis ? `<div class="analysis rich"><div class="small muted" style="margin-bottom:4px">解析</div>${q.analysis}</div>` : ''}
        </div>`);
        area.appendChild(ans);
      }
    }

    // AI 入口：随时可点，用来讲解这道题
    const aiRow = h(`<div class="row" style="margin-top:14px">
      <button class="btn sm">✦ AI 讲解</button>
      <span class="small muted">用自己的接口，需联网；结果会存进这道题的解析里</span></div>`);
    aiRow.querySelector('button').onclick = () => AI.explain(q);
    card.appendChild(aiRow);
  },

  renderCodeOut(out, r, hasTests) {
    if (hasTests) {
      const rows = (r.results || []).map((t, i) => `
        <div class="test-row ${t.passed ? 'pass' : 'fail'}">
          <div class="small"><b>用例 ${i + 1}</b> <span class="badge ${t.passed ? 'green' : 'red'}">${t.passed ? '通过' : '未通过'}</span>
            <span class="muted">${t.timed_out ? '超时' : '退出码 ' + t.exit_code} · ${t.elapsed_ms} ms</span></div>
          ${t.stdin ? `<div class="small muted">输入</div><pre>${esc(t.stdin)}</pre>` : ''}
          <div class="small muted">期望输出</div><pre>${esc(t.expected)}</pre>
          <div class="small muted">实际输出</div><pre>${esc(t.stdout || '（空）')}</pre>
          ${t.stderr ? `<div class="small muted">stderr</div><pre class="err">${esc(t.stderr)}</pre>` : ''}
        </div>`).join('');
      out.innerHTML = `<div style="margin-top:8px"><span class="badge ${r.all_passed ? 'green' : 'red'}">${r.passed || 0} / ${r.total || 0} 通过</span></div>${rows}`;
    } else {
      out.innerHTML = `
        <div class="small muted" style="margin-top:8px">退出码 ${r.exit_code}${r.timed_out ? ' · 超时' : ''} · ${r.elapsed_ms} ms${r.ok ? '' : ' · 未成功'}</div>
        <div class="small muted">输出</div><pre>${esc(r.stdout || '（空）')}</pre>
        ${r.stderr ? `<div class="small muted">stderr</div><pre class="err">${esc(r.stderr)}</pre>` : ''}`;
    }
  },

  renderDots() {
    const PS = this.PS;
    const box = $('#qdots');
    if (!box) return;
    box.innerHTML = PS.questions.map((q, i) => {
      const st = PS.state[q.id];
      const cls = ['qdot'];
      if (i === PS.idx) cls.push('cur');
      if (st.flagged) cls.push('flag');
      else if (st.locked || st.text) cls.push('done');
      return `<button class="${cls.join(' ')}" data-i="${i}">${i + 1}</button>`;
    }).join('');
    $$('.qdot', box).forEach(b => b.onclick = () => {
      PS.idx = +b.dataset.i;
      this.renderQuestion();
    });
  },

  pickOption(q, st, key) {
    if (q.qtype === 'multi') {
      if (st.sel.includes(key)) st.sel = st.sel.filter(k => k !== key);
      else st.sel.push(key);
      st.sel.sort();
      this.renderCard(q, st);
    } else {
      st.sel = [key];
      this.commit(q, st);
    }
  },

  async commit(q, st) {
    if (st.locked) return;
    let user = '';
    if (q.options && q.options.length) user = st.sel.join('');
    else if (q.qtype === 'judge') user = st.text;
    else user = (st.text || '').trim();
    if (!user) return toast('还没作答', 'err');
    st.text = user === '对' || user === '错' ? user : (st.text || user);
    const resp = await this.save(q, st);
    if (this.PS.reveal === 'immediate') {
      st.locked = true;
      st.needSelf = !!(resp && resp.need_self);
      if (st.needSelf) st.verdict = '';
      else if (resp && resp.correct === 0.5) st.verdict = 'half';
      else if (resp && resp.correct === 1) st.verdict = 'right';
      else if (resp && resp.correct === 0) st.verdict = 'wrong';
      else st.verdict = judgeLocal(q, user);
      if (resp && resp.code_result) st.codeResult = resp.code_result;
    }
    this.renderQuestion();
    if (this.PS.reveal === 'immediate') {
      setTimeout(() => {
        const card = $('#qcard');
        if (card) card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }, 60);
    }
  },

  async save(q, st) {
    let user = '';
    if (q.options && q.options.length) user = st.sel.join('');
    else user = st.text || '';
    try {
      return await API.practice.answer(this.PS.sid, {
        question_id: q.id, user_answer: user, spent_ms: 0, flagged: st.flagged ? 1 : 0,
      });
    } catch (e) { console.warn(e); return null; }
  },

  go(d) {
    const PS = this.PS;
    const ni = PS.idx + d;
    if (ni < 0 || ni >= PS.questions.length) return;
    PS.idx = ni;
    this.renderQuestion();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  },

  async submit(auto) {
    const PS = this.PS;
    // 保存当前题的输入
    const q = PS.questions[PS.idx];
    const st = PS.state[q.id];
    if (!st.locked && st.text) await this.save(q, st);

    if (!auto) {
      const answered = PS.questions.filter(x => {
        const s = PS.state[x.id];
        return s.locked || s.text || s.sel.length;
      }).length;
      const ok = await confirmBox(
        `已作答 ${answered} / ${PS.questions.length} 题，确定交卷？`, '交卷');
      if (!ok) return;
    }
    clearInterval(PS.timer);
    try {
      const res = await API.practice.submit(PS.sid, {});
      location.hash = `#/result/${PS.sid}`;
    } catch (e) { toast(e.message, 'err'); }
  },

  /* ---------------- 结果页 ---------------- */
  async renderResult(sid) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const data = await API.practice.result(sid);
    const sess = data.session;
    const paperScore = 0;
    const items = data.items;
    const graded = items.filter(it => ['right', 'wrong', 'half'].includes(it.attempt?.correct === 1 ? 'right' : (it.attempt?.correct === 0 ? 'wrong' : '')));
    const isCodeTest = q => q.qtype === 'code' && q.extra && Array.isArray(q.extra.tests) && q.extra.tests.length > 0;
    const isObjQ = q => (['single', 'multi', 'judge', 'blank'].includes(q.qtype) && !!(q.answer || '').trim()) || isCodeTest(q);
    const objItems = items.filter(it => isObjQ(it.question));
    const objRight = objItems.filter(it => it.attempt?.correct === 1).length;

    main.innerHTML = `
      <div class="page-head">
        <div><h1 class="page-title">练习结果</h1>
          <div class="page-sub">${esc(sess.title)} · ${sess.total} 题 · ${esc(fmtTime(sess.finished_at))}</div></div>
        <div class="row">
          <button class="btn" id="btn-again">再来一次</button>
          <button class="btn" id="btn-home">返回题库</button>
        </div>
      </div>
      <div class="card score-hero">
        <div>
          <div class="score-num">${fmtScore(sess.score)}<small>/ ${fmtScore(sess.max_score)} 分</small></div>
          <div class="small muted" style="margin-top:6px">客观题正确率 ${objItems.length ? Math.round(objRight / objItems.length * 100) : 0}%${sess.self_total ? ` · 自评题 ${sess.self_done}/${sess.self_total}` : ''}</div>
        </div>
        <div class="row" style="gap:34px">
          <div class="stat"><b style="color:var(--green)">${objRight}</b><span>答对</span></div>
          <div class="stat"><b style="color:var(--red)">${objItems.length - objRight}</b><span>答错</span></div>
          <div class="stat"><b>${items.length - objItems.length}</b><span>${sess.self_total ? '待自评' : '主观题'}</span></div>
        </div>
      </div>
      <div class="row" style="margin:18px 0 10px">
        <button class="btn sm on" data-filter="all">全部</button>
        <button class="btn sm" data-filter="wrong">只看错题</button>
        <button class="btn sm" data-filter="unanswered">未作答</button>
        <span class="spacer"></span>
        <span class="small muted">主观题请自行对照参考答案打分</span>
      </div>
      <div class="card card-pad" id="result-list"></div>`;

    const draw = (filter) => {
      const box = $('#result-list');
      box.innerHTML = '';
      let shown = 0;
      items.forEach((it, i) => {
        const q = it.question, a = it.attempt || {};
        const cv = a.correct;
        const verdict = cv === 1 ? 'right' : (cv === 0.5 ? 'half' : (cv === 0 ? 'wrong' : 'pending'));
        const isSubj = !isObjQ(q);
        if (filter === 'wrong' && verdict !== 'wrong' && verdict !== 'half') return;
        if (filter === 'unanswered' && a.user_answer) return;
        shown++;
        const div = h(`<div class="result-item">
          <div class="row" style="margin-bottom:8px">
            <span class="qnum">${q.seq}</span> ${typeBadge(q.qtype, q.type_label)}
            <span class="verdict ${verdict}">
              ${verdict === 'right' ? '答对' : verdict === 'half' ? '部分正确' : verdict === 'wrong' ? '答错' : '待自评'}</span>
            <span class="spacer"></span>
            ${q.qtype === 'code'
              ? `<pre class="code-block" style="max-width:340px;margin:0">${esc(a.user_answer || '（未答）')}</pre>`
              : `<span class="small muted">你答：${esc(a.user_answer || '（未答）')}</span>`}
          </div>
          ${q.material ? `<details class="material-box" open><summary class="material-tag">阅读材料</summary><div class="rich">${q.material}</div></details>` : ''}
          <div class="rich" style="margin-bottom:10px">${q.stem}</div>
          <div class="rich" style="font-size:13px;color:var(--ink-3)">${(q.options || []).map(o => `<div>${esc(o.key)}. ${o.text}</div>`).join('')}</div>
          <div class="answer-line" style="margin-top:10px"><span class="lbl">答案</span>
            ${q.qtype === 'code'
              ? `<pre class="code-block">${esc(q.answer || '—')}</pre>`
              : `<span class="answer-val">${esc(q.answer || '—')}</span>`}</div>
          ${q.analysis ? `<div class="analysis rich" style="margin-top:8px">${q.analysis}</div>` : ''}
          <div class="row" style="margin-top:10px" data-selfgrade="${q.id}"></div>
        </div>`);
        const sg = div.querySelector('[data-selfgrade]');
        if (!(q.answer || '').trim()) {
          const aiBtn2 = document.createElement('button');
          aiBtn2.className = 'btn sm';
          aiBtn2.textContent = '✦ AI 现场给答案';
          const mount = document.createElement('div');
          aiBtn2.onclick = async () => { aiBtn2.disabled = true; await AI.solve(q, mount); aiBtn2.disabled = false; };
          sg.appendChild(aiBtn2);
          div.querySelector('.answer-line')?.after(mount);
        }
        const aiBtn = document.createElement('button');
        aiBtn.className = 'btn sm';
        aiBtn.innerHTML = '✦ AI 讲解';
        aiBtn.onclick = () => AI.explain(q);
        sg.appendChild(aiBtn);
        if (isSubj) {
          const aiGrade = document.createElement('button');
          aiGrade.className = 'btn sm';
          aiGrade.textContent = '✦ AI 批改';
          aiGrade.onclick = () => AI.grade(Object.assign({ sid }, q), a.user_answer || '');
          sg.appendChild(aiGrade);
        }
        if (isSubj) {
          sg.appendChild(Object.assign(document.createElement('span'), { className: 'small muted', textContent: '自评：' }));
          [['right', '对'], ['half', '半对'], ['wrong', '错']].forEach(([g, l]) => {
            const b = document.createElement('button');
            b.className = 'btn sm' + (a.self_grade === g ? ' on' : '');
            b.textContent = l;
            b.onclick = async () => {
              await API.practice.submit(sid, { self_grades: [{ question_id: q.id, grade: g }] });
              Practice.renderResult(sid);
            };
            sg.appendChild(b);
          });
        }
        box.appendChild(div);
      });
      if (!shown) box.innerHTML = `<div class="empty">没有符合条件的题</div>`;
    };
    draw('all');
    $$('[data-filter]').forEach(b => b.onclick = () => {
      $$('[data-filter]').forEach(x => x.classList.toggle('on', x === b));
      draw(b.dataset.filter);
    });

    $('#btn-home').onclick = () => location.hash = '#/';
    $('#btn-again').onclick = () => {
      const cfg = JSON.parse(sess.config || '{}');
      cfg.order = 'random';
      API.practice.start(cfg).then(r => location.hash = `#/p/${r.session_id}`)
        .catch(e => toast(e.message, 'err'));
    };
  },
};

/* ---------------- 工具 ---------------- */
function fmtDur(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const hh = Math.floor(s / 3600), mm = Math.floor(s % 3600 / 60), ss = s % 60;
  const pad = n => String(n).padStart(2, '0');
  return (hh ? pad(hh) + ':' : '') + pad(mm) + ':' + pad(ss);
}

function fmtScore(n) {
  const v = Number(n || 0);
  return Number.isInteger(v) ? String(v) : v.toFixed(1);
}

function normAns(v, qt) {
  let s = String(v || '').replace(/\s/g, '').replace(/．/g, '.').toUpperCase();
  if (qt === 'single' || qt === 'multi') {
    return [...new Set(s.match(/[A-H]/g) || [])].sort().join('');
  }
  if (qt === 'judge') {
    const m = { '对': '对', '正确': '对', '√': '对', '✓': '对', 'T': '对', '是': '对', 'TRUE': '对',
      '错': '错', '错误': '错', '×': '错', '✗': '错', 'F': '错', '否': '错', 'FALSE': '错' };
    return m[s] || s;
  }
  return s.trim();
}

function cmpKey(s) {
  return String(s || '').replace(/[\s\u3000]/g, '')
    .replace(/，/g, ',').replace(/：/g, ':').replace(/．/g, '.').replace(/。/g, '')
    .replace(/（/g, '(').replace(/）/g, ')').replace(/＝/g, '=').replace(/／/g, '/')
    .toLowerCase();
}

function judgeLocal(q, user) {
  const u = normAns(user, q.qtype);
  const a = normAns(q.answer, q.qtype);
  if (!u) return '';
  if (q.qtype === 'multi') {
    if (u === a) return 'right';
    const us = new Set(u.split('')), as_ = new Set(a.split(''));
    if ([...us].every(x => as_.has(x))) return 'half';
    return 'wrong';
  }
  if (q.qtype === 'judge' || q.qtype === 'single') return u === a ? 'right' : 'wrong';
  if (q.qtype === 'blank') return cmpKey(u) && cmpKey(u) === cmpKey(a) ? 'right' : 'wrong';
  return '';
}
