/* 校对页：逐题检查/修正解析结果 */
const Review = {
  state: { paper: null, questions: [], idx: 0, dirty: new Set() },

  async render(pid) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const [paper, questions] = await Promise.all([API.papers.get(pid), API.papers.questions(pid)]);
    this.state = { paper, questions, idx: 0, dirty: new Set() };

    const noAns = questions.filter(q => !q.answer).length;
    main.innerHTML = `
      <div class="page-head">
        <div>
          <h1 class="page-title">${esc(paper.title)}</h1>
          <div class="page-sub">
            ${questions.length} 道题 · 总分 ${paper.total_score} ·
            ${noAns ? `<span style="color:var(--amber)">${noAns} 道缺答案</span>` : '<span style="color:var(--green)">答案齐全</span>'}
            ${paper.source_type === 'pdf-ocr' ? ' · 扫描件 OCR，请重点核对错字' : ''}
          </div>
        </div>
        <div class="row">
          <button class="btn" id="btn-jump">跳到缺答案</button>
          <button class="btn" id="btn-settings">评分设置</button>
          <button class="btn" id="btn-add">+ 加一题</button>
          <button class="btn primary" id="btn-done">完成校对</button>
        </div>
      </div>
      <div class="review-layout">
        <div class="card qlist" id="qlist"></div>
        <div class="card editor" id="editor"></div>
      </div>`;

    $('#btn-done').onclick = async () => {
      await this.saveAll();
      location.hash = `#/s/${paper.subject_id}`;
    };
    $('#btn-settings').onclick = () => Home.paperSettings(paper, () => Review.render(pid));
    $('#btn-add').onclick = async () => {
      const q = await API.papers.addQuestion(pid);
      this.state.questions.push(q);
      this.state.idx = this.state.questions.length - 1;
      this.renderList(); this.renderEditor();
    };
    $('#btn-jump').onclick = () => {
      const i = this.state.questions.findIndex(q => !q.answer);
      if (i < 0) return toast('答案都齐了');
      this.state.idx = i; this.renderList(); this.renderEditor();
    };

    window.addEventListener('beforeunload', this._beforeUnload = (e) => {
      if (Review.state.dirty.size) { e.preventDefault(); e.returnValue = ''; }
    });

    this.renderList();
    this.renderEditor();
  },

  renderList() {
    const box = $('#qlist');
    const { questions, idx } = this.state;
    box.innerHTML = questions.map((q, i) => `
      <div class="qlist-item ${i === idx ? 'active' : ''} ${q.answer ? '' : 'warn'}" data-i="${i}">
        <div class="num">${q.seq}</div>
        <div class="txt">${esc((q.stem || '').replace(/<[^>]+>/g, '').slice(0, 40) || '（空题干）')}</div>
        ${q.answer ? '' : '<span class="badge amber" style="font-size:10px">缺</span>'}
      </div>`).join('');
    $$('.qlist-item', box).forEach(el => {
      el.onclick = () => {
        this.state.idx = +el.dataset.i;
        this.renderList(); this.renderEditor();
      };
    });
    const act = box.querySelector('.active');
    if (act) act.scrollIntoView({ block: 'nearest' });
  },

  renderEditor() {
    const { questions, idx } = this.state;
    const box = $('#editor');
    if (!questions.length) {
      box.innerHTML = `<div class="empty">没有题目，点右上角「+ 加一题」手工建。</div>`;
      return;
    }
    const q = questions[idx];
    if (q.qtype === 'code') {
      q.extra = (q.extra && typeof q.extra === 'object') ? q.extra : {};
      if (!q.extra.lang) q.extra.lang = 'python';
      if (!Array.isArray(q.extra.tests)) q.extra.tests = [];
    }
    const isCode = q.qtype === 'code';
    box.innerHTML = `
      <div class="q-head">
        <span class="qnum">第 ${q.seq} 题</span>
        <select id="e-type" style="width:118px">
          ${TYPE_ORDER.map(t => `<option value="${t}" ${q.qtype === t ? 'selected' : ''}>${TYPE_LABEL[t]}</option>`).join('')}
        </select>
        <span class="small muted">分值</span>
        <input type="number" id="e-score" step="0.5" min="0" value="${q.score}" style="width:80px">
        <span class="spacer"></span>
        <span class="small" id="save-state" style="color:var(--ink-3)">已保存</span>
        <button class="btn sm danger" id="e-del">删除</button>
      </div>

      <div class="small muted" style="margin-bottom:6px">共用材料（阅读理解 / 材料题用，可留空；显示在这道题的题干上方）</div>
      <div class="rich-edit rich" id="e-material" contenteditable="true" data-ph="阅读材料 / 短文（可留空）">${q.material || ''}</div>

      <div class="small muted" style="margin-bottom:6px;margin-top:12px">题干</div>
      <div class="rich-edit rich" id="e-stem" contenteditable="true" data-ph="粘贴/编辑题干，公式与图片会保留">${q.stem || ''}</div>

      ${isCode ? `
      <div class="grid c2" style="margin-top:16px">
        <label class="field"><span>语言</span>
          <select id="e-lang">
            <option value="python" ${q.extra.lang === 'python' ? 'selected' : ''}>Python</option>
            <option value="javascript" ${q.extra.lang === 'javascript' ? 'selected' : ''}>JavaScript (Node)</option>
          </select>
        </label>
        <label class="field"><span>判分规则</span>
          <div class="small muted" style="padding-top:8px">给了测试用例就真跑真判；没有测试用例时，提交后自评或让 AI 对答案</div>
        </label>
      </div>
      <div class="small muted" style="margin:10px 0 6px">参考答案代码（可留空）</div>
      <textarea id="e-answer" class="code-ta" rows="6" placeholder="def solve(...):&#10;    ...">${esc(q.answer || '')}</textarea>
      <div class="small muted" style="margin:10px 0 6px">测试用例（每行：输入 ||| 期望输出；\n 表示换行，输入为空就只写期望输出）</div>
      <textarea id="e-tests" class="code-ta" rows="5" placeholder="1 2 ||| 3&#10;||| Hello">${esc(this.testsToText(q.extra.tests))}</textarea>
      ` : `
      <div style="margin:16px 0 8px" class="row">
        <div class="small muted">选项</div>
        <span class="spacer"></span>
        <button class="btn sm" id="e-addopt">+ 选项</button>
      </div>
      <div id="e-opts"></div>

      <div class="grid c2" style="margin-top:16px">
        <label class="field"><span>标准答案</span>
          <input type="text" id="e-answer" value="${esc(q.answer || '')}" placeholder="单选 B / 多选 ABD / 判断 对 / 填空 文字">
        </label>
        <label class="field"><span>提示</span>
          <div class="small muted" style="padding-top:8px">${q.qtype === 'blank' ? '多空答案用「；」隔开；同一个空可以有多种写法，用「|」隔开；数值（含分数、科学计数法）按容差比较' : '多选写连写字母，判断写「对/错」'}</div>
        </label>
      </div>`}

      <div class="small muted" style="margin-bottom:6px">解析</div>
      <div class="rich-edit rich" id="e-ana" contenteditable="true" data-ph="可留空">${q.analysis || ''}</div>

      <div class="row" style="margin-top:16px">
        <button class="btn sm" id="e-prev">← 上一题</button>
        <button class="btn sm" id="e-next">下一题 →</button>
        <span class="spacer"></span>
        <button class="btn sm" id="e-save">保存本题</button>
      </div>`;

    const optsBox = box.querySelector('#e-opts');
    const drawOpts = () => {
      if (!optsBox) return;
      optsBox.innerHTML = '';
      (q.options || []).forEach((o, i) => {
        const row = h(`<div class="opt-row">
          <input class="opt-key" data-k="${i}" value="${esc(o.key)}" maxlength="2">
          <div class="opt-body rich-edit rich" contenteditable="true" data-o="${i}">${o.text || ''}</div>
          <button class="btn sm ghost" data-del="${i}" title="删除选项">✕</button>
        </div>`);
        row.querySelector('[data-o]').addEventListener('input', e => {
          q.options[i].text = e.target.innerHTML; this.markDirty();
        });
        row.querySelector('[data-k]').addEventListener('input', e => {
          q.options[i].key = e.target.value.toUpperCase(); this.markDirty();
        });
        row.querySelector('[data-del]').onclick = () => {
          q.options.splice(i, 1); drawOpts(); this.markDirty();
        };
        optsBox.appendChild(row);
      });
      if (!q.options || !q.options.length) {
        optsBox.innerHTML = `<div class="small muted">没有选项（判断题/填空/简答可无选项）</div>`;
      }
    };
    drawOpts();

    box.querySelector('#e-type').onchange = e => { q.qtype = e.target.value; this.markDirty(); this.renderEditor(); };
    box.querySelector('#e-score').onchange = e => { q.score = parseFloat(e.target.value) || 0; this.markDirty(); };
    box.querySelector('#e-answer').oninput = e => { q.answer = e.target.value; this.markDirty(); };
    const langEl = box.querySelector('#e-lang');
    if (langEl) langEl.onchange = e => { q.extra.lang = e.target.value; this.markDirty(); };
    const testsEl = box.querySelector('#e-tests');
    if (testsEl) testsEl.oninput = e => { q.extra.tests = this.parseTests(e.target.value); this.markDirty(); };
    ['e-stem', 'e-ana', 'e-material'].forEach(id => {
      const el = box.querySelector('#' + id);
      el.addEventListener('input', () => {
        if (id === 'e-stem') q.stem = el.innerHTML;
        else if (id === 'e-material') q.material = el.innerHTML;
        else q.analysis = el.innerHTML;
        this.markDirty();
      });
      sanitizePaste(el);
    });
    const addOptBtn = box.querySelector('#e-addopt');
    if (addOptBtn) addOptBtn.onclick = () => {
      const keys = 'ABCDEFGH';
      q.options = q.options || [];
      q.options.push({ key: keys[q.options.length] || 'X', text: '' });
      drawOpts(); this.markDirty();
    };
    box.querySelector('#e-save').onclick = () => this.saveCurrent();
    box.querySelector('#e-del').onclick = async () => {
      if (!await confirmBox(`删除第 ${q.seq} 题？`, '删除')) return;
      await API.questions.remove(q.id);
      this.state.questions.splice(idx, 1);
      this.state.idx = Math.max(0, idx - 1);
      this.renderList(); this.renderEditor();
      toast('已删除');
    };
    box.querySelector('#e-prev').onclick = () => {
      if (idx > 0) { this.state.idx = idx - 1; this.renderList(); this.renderEditor(); }
    };
    box.querySelector('#e-next').onclick = () => {
      if (idx < this.state.questions.length - 1) { this.state.idx = idx + 1; this.renderList(); this.renderEditor(); }
    };
  },

  parseTests(text) {
    const out = [];
    const dec = s => s.replace(/\\n/g, '\n');
    for (const line of String(text || '').split('\n')) {
      const t = line.trim();
      if (!t) continue;
      const i = t.indexOf('|||');
      if (i >= 0) out.push({ stdin: dec(t.slice(0, i).trim()), expected: dec(t.slice(i + 3).trim()) });
      else out.push({ stdin: '', expected: dec(t) });
      if (out.length >= 50) break;
    }
    return out;
  },

  testsToText(tests) {
    const enc = s => String(s || '').replace(/\n/g, '\\n');
    return (tests || []).map(t => {
      const sin = enc(t.stdin), exp = enc(t.expected);
      return sin ? sin + ' ||| ' + exp : exp;
    }).join('\n');
  },

  markDirty() {
    this.state.dirty.add(this.state.questions[this.state.idx].id);
    const s = $('#save-state');
    if (s) { s.textContent = '未保存'; s.style.color = 'var(--amber)'; }
  },

  async saveCurrent() {
    const q = this.state.questions[this.state.idx];
    if (!q) return;
    const saved = await API.questions.update(q.id, {
      qtype: q.qtype, stem: q.stem, material: q.material || '', options: q.options, answer: q.answer,
      analysis: q.analysis, score: q.score, extra: q.extra || {},
    });
    Object.assign(q, saved);
    this.state.dirty.delete(q.id);
    const s = $('#save-state');
    if (s) { s.textContent = '已保存'; s.style.color = 'var(--green)'; }
  },

  async saveAll() {
    // 先保存当前编辑中的题
    const items = this.state.questions.filter(q => this.state.dirty.has(q.id));
    for (const q of items) {
      try {
        await API.questions.update(q.id, {
          qtype: q.qtype, stem: q.stem, material: q.material || '', options: q.options, answer: q.answer,
          analysis: q.analysis, score: q.score, extra: q.extra || {},
        });
      } catch (e) { console.warn(e); }
    }
    this.state.dirty.clear();
  },
};
