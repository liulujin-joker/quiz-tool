/* 通用 UI 工具 */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function h(html) {
  const t = document.createElement('template');
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}

function toast(msg, type = 'ok') {
  const el = document.createElement('div');
  el.className = 'toast' + (type === 'err' ? ' err' : '');
  el.textContent = msg;
  $('#toast-wrap').appendChild(el);
  setTimeout(() => {
    el.style.transition = 'opacity .25s, transform .25s';
    el.style.opacity = '0';
    el.style.transform = 'translateY(-6px)';
    setTimeout(() => el.remove(), 260);
  }, type === 'err' ? 4200 : 2200);
}

function modal({ title = '', body = '', footer = '', width = 520, wide = false, onClose = null }) {
  const mask = document.createElement('div');
  mask.className = 'modal-mask';
  mask.innerHTML = `
    <div class="modal${wide ? ' modal-wide' : ''}" style="max-width:${wide ? 860 : width}px">
      <div class="modal-head">${esc(title)}</div>
      <div class="modal-body"></div>
      <div class="modal-foot">${footer}</div>
    </div>`;
  const bodyEl = mask.querySelector('.modal-body');
  if (typeof body === 'string') bodyEl.innerHTML = body;
  else bodyEl.appendChild(body);
  document.body.appendChild(mask);
  const close = () => { mask.remove(); if (onClose) onClose(); };
  mask.addEventListener('click', e => { if (e.target === mask) close(); });
  mask.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', close));
  return { el: mask, body: bodyEl, close };
}

function confirmBox(msg, okText = '确定') {
  return new Promise(resolve => {
    const m = modal({
      title: '确认',
      body: `<div style="color:var(--ink-2)">${esc(msg)}</div>`,
      footer: `<button class="btn" data-no>取消</button><button class="btn primary" data-yes>${esc(okText)}</button>`,
    });
    m.el.querySelector('[data-yes]').onclick = () => { m.close(); resolve(true); };
    m.el.querySelector('[data-no]').onclick = () => { m.close(); resolve(false); };
  });
}

const TYPE_LABEL = {
  single: '单选题', multi: '多选题', judge: '判断题', blank: '填空题',
  term: '名词解释', short: '简答题', calc: '计算题', code: '编程题', case: '案例分析',
  match: '连线题', other: '其他',
};
const TYPE_ORDER = ['single', 'multi', 'judge', 'blank', 'term', 'short', 'calc', 'code', 'case', 'match', 'other'];

function typeBadge(qtype, label) {
  return `<span class="badge blue">${esc(label || TYPE_LABEL[qtype] || qtype)}</span>`;
}

function fmtTime(s) {
  if (!s) return '—';
  return s.length > 16 ? s.slice(5, 16) : s;
}

function debounce(fn, ms = 400) {
  let t = null;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

/* 图片点击放大 */
document.addEventListener('click', e => {
  const img = e.target.closest('.rich img, .zoomable');
  if (!img) return;
  const mask = document.createElement('div');
  mask.className = 'modal-mask';
  mask.style.background = 'rgba(10,14,22,.82)';
  mask.innerHTML = `<img src="${img.getAttribute('src')}" style="max-width:92vw;max-height:92vh;border-radius:8px;background:#fff">`;
  mask.addEventListener('click', () => mask.remove());
  document.body.appendChild(mask);
});

/* 清理粘贴进来的富文本：只留基础标签 */
function sanitizePaste(el) {
  el.addEventListener('paste', e => {
    e.preventDefault();
    const text = (e.clipboardData || window.clipboardData).getData('text/plain');
    document.execCommand('insertText', false, text);
  });
}

/* ---------------- 轻量 Markdown + LaTeX（AI 输出用） ---------------- */

const GREEK = {
  alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', varepsilon: 'ε',
  zeta: 'ζ', eta: 'η', theta: 'θ', lambda: 'λ', mu: 'μ', nu: 'ν', xi: 'ξ',
  pi: 'π', rho: 'ρ', sigma: 'σ', tau: 'τ', phi: 'φ', varphi: 'φ', chi: 'χ',
  psi: 'ψ', omega: 'ω', Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ',
  Xi: 'Ξ', Pi: 'Π', Sigma: 'Σ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω',
};

const SYMBOLS = {
  times: '×', div: '÷', cdot: '·', pm: '±', mp: '∓', leq: '≤', le: '≤',
  geq: '≥', ge: '≥', neq: '≠', ne: '≠', approx: '≈', equiv: '≡', infty: '∞',
  sum: '∑', prod: '∏', int: '∫', to: '→', rightarrow: '→', leftarrow: '←',
  Rightarrow: '⇒', Leftrightarrow: '⇔', in: '∈', notin: '∉', subset: '⊂',
  cup: '∪', cap: '∩', emptyset: '∅', forall: '∀', exists: '∃', angle: '∠',
  perp: '⊥', parallel: '∥', triangle: '△', circ: '°', degree: '°',
  sin: 'sin', cos: 'cos', tan: 'tan', log: 'log', ln: 'ln', lim: 'lim',
  max: 'max', min: 'min', det: 'det',
};

/* 把常见 LaTeX 片段转成 HTML（不追求完整排版，只求可读） */
function mathLite(src) {
  let s = src;
  // \frac{a}{b}
  for (let i = 0; i < 4 && s.indexOf('\\frac') >= 0; i++) {
    s = s.replace(/\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}/g,
      (m, a, b) => `<span class="frac"><span class="num">${a}</span><span class="den">${b}</span></span>`);
  }
  // \sqrt{x} / \sqrt[n]{x}
  s = s.replace(/\\sqrt\[([^\]]*)\]\{([^{}]*)\}/g, '√<sup>$1</sup>($2)')
       .replace(/\\sqrt\{([^{}]*)\}/g, '√($1)');
  // \text{x} \mathrm{x} \mathbf{x}
  s = s.replace(/\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}/g, '$1');
  // \left \right
  s = s.replace(/\\left|\\right/g, '').replace(/\\[,;:! ]/g, ' ');
  // 上下标
  s = s.replace(/\^\{([^{}]*)\}/g, '<sup>$1</sup>').replace(/\^(\w)/g, '<sup>$1</sup>');
  s = s.replace(/_\{([^{}]*)\}/g, '<sub>$1</sub>').replace(/_(\w)/g, '<sub>$1</sub>');
  // 希腊字母与符号
  s = s.replace(/\\([A-Za-z]+)/g, (m, w) => GREEK[w] || SYMBOLS[w] || w);
  // \begin{cases} 之类整段环境去掉标记
  s = s.replace(/\\begin\{[a-z*]+\}|\\end\{[a-z*]+\}/g, '');
  s = s.replace(/\\\\/g, '<br>').replace(/&/g, '&amp;').replace(/\\/g, '');
  return s;
}

/* 极简 markdown：代码块 / 标题 / 加粗 / 行内代码 / 列表 / 段落 / 公式 */
function mdLite(src) {
  if (!src) return '';
  let s = String(src).replace(/\r\n/g, '\n');
  const blocks = [];
  // 先摘出代码块
  s = s.replace(/```[a-zA-Z0-9]*\n([\s\S]*?)```/g, (m, code) => {
    blocks.push(`<pre class="code">${esc(code)}</pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  // 独立公式块 $$...$$ 与 \[...\]
  s = s.replace(/\$\$([\s\S]*?)\$\$/g, (m, f) => {
    blocks.push(`<div class="math-block">${mathLite(f.trim())}</div>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  s = s.replace(/\\\[([\s\S]*?)\\\]/g, (m, f) => {
    blocks.push(`<div class="math-block">${mathLite(f.trim())}</div>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  const inline = (t) => {
    let x = esc(t);
    // $...$ 与 \(...\)
    x = x.replace(/\$([^$\n]{1,200})\$/g, (m, f) => `<span class="math">${mathLite(f)}</span>`);
    x = x.replace(/\\\(([^)\n]{1,200})\\\)/g, (m, f) => `<span class="math">${mathLite(f)}</span>`);
    x = x.replace(/`([^`\n]{1,120})`/g, '<code>$1</code>');
    x = x.replace(/\*\*([^*\n]{1,80})\*\*/g, '<b>$1</b>');
    x = x.replace(/(?<![*\w])\*([^*\n]{1,80})\*(?!\*)/g, '<i>$1</i>');
    return x;
  };
  const lines = s.split('\n');
  let out = [], list = [];
  const flushList = () => {
    if (!list.length) return;
    out.push(`<ul>${list.map(t => `<li>${inline(t)}</li>`).join('')}</ul>`);
    list = [];
  };
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, '');
    if (!line.trim()) { flushList(); continue; }
    if (/^\u0000\d+\u0000$/.test(line.trim())) { flushList(); out.push(line.trim()); continue; }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) { flushList(); out.push(`<h4>${inline(h[2])}</h4>`); continue; }
    const li = line.match(/^\s*(?:[-*+]|\d+[.)])\s+(.*)$/);
    if (li) { list.push(li[1]); continue; }
    flushList();
    out.push(`<p>${inline(line)}</p>`);
  }
  flushList();
  let html = out.join('');
  html = html.replace(/\u0000(\d+)\u0000/g, (m, i) => blocks[+i] || '');
  return html;
}
