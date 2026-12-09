/* 外观主题：配置落 CSS 变量、自定义字体注入、壁纸层 */
const Theme = {
  cfg: {},
  custom: [],   // 自定义字体（后端 /api/settings/fonts）

  FONTS: [
    { id: 'system', name: '系统默认', css: '"Segoe UI", "Microsoft YaHei UI", system-ui, sans-serif' },
    { id: 'yahei', name: '微软雅黑', css: '"Microsoft YaHei", "Segoe UI", sans-serif' },
    { id: 'deng', name: '等线 Deng', css: '"DengXian", "Microsoft YaHei", sans-serif' },
    { id: 'song', name: '宋体（纸质感）', css: '"SimSun", "Songti SC", serif' },
    { id: 'kai', name: '楷体', css: '"KaiTi", "STKaiti", serif' },
    { id: 'serif', name: '衬线 Serif', css: 'Georgia, "Times New Roman", "Songti SC", serif' },
    { id: 'mono', name: '等宽（代码感）', css: '"Cascadia Mono", Consolas, "Sarasa Mono SC", monospace' },
  ],

  async load() {
    try {
      this.cfg = await API.get('/api/settings/appearance');
    } catch (e) {
      this.cfg = {};
    }
    this.apply(this.cfg);
    await this.loadFonts();
    return this.cfg;
  },

  /* ---------------- 自定义字体 ---------------- */
  async loadFonts() {
    try {
      this.custom = await API.get('/api/settings/fonts');
    } catch (e) {
      this.custom = [];
    }
    this.injectFonts();
    return this.custom;
  },

  injectFonts() {
    let st = document.getElementById('qfont-style');
    if (!st) {
      st = document.createElement('style');
      st.id = 'qfont-style';
      document.head.appendChild(st);
    }
    st.textContent = this.custom.map(f => `@font-face{
  font-family:"${f.css_family}";
  src:url("${f.url}");
  font-display:swap;}`).join('\n');
  },

  // 全部可选字体：内置 + 自定义
  options() {
    return this.FONTS.concat(this.custom.map(f => ({
      id: 'custom:' + f.id,
      name: f.label + '（已导入）',
      css: `"${f.css_family}", "Microsoft YaHei UI", sans-serif`,
      custom: true,
      file: f,
    })));
  },

  findFont(css) {
    const all = this.options();
    const norm = s => String(s || '').replace(/\s+/g, '').replace(/["']/g, '').toLowerCase();
    return all.find(f => norm(f.css) === norm(css)) || all[0];
  },

  /* ---------------- 应用 ---------------- */
  apply(cfg) {
    const c = Object.assign({}, this.cfg, cfg || {});
    this.cfg = c;
    const r = document.documentElement.style;
    const set = (k, v) => { if (v !== undefined && v !== null && v !== '') r.setProperty(k, v); };
    set('--fs', (c.font_size || 15) + 'px');
    set('--lh', c.line_height || 1.7);
    set('--radius', (c.radius || 12) + 'px');
    set('--accent', c.accent);
    set('--accent-soft', Theme.mix(c.accent, '#ffffff', 0.9));
    set('--accent-deep', Theme.mix(c.accent, '#000000', 0.18));
    set('--ink', c.text);
    set('--bg', c.bg);
    set('--panel', c.card);
    set('--side', c.sidebar);
    if (c.font_family) r.setProperty('--font', c.font_family);
    this.wallpaper(c);
  },

  // 简单混色，给 accent 生成浅底/深色
  mix(a, b, t) {
    const pa = Theme.hex(a), pb = Theme.hex(b);
    if (!pa || !pb) return a || b;
    const m = pa.map((v, i) => Math.round(v * (1 - t) + pb[i] * t));
    return '#' + m.map(v => v.toString(16).padStart(2, '0')).join('');
  },

  hex(s) {
    if (!s) return null;
    let x = String(s).replace('#', '');
    if (x.length === 3) x = x.split('').map(ch => ch + ch).join('');
    if (!/^[0-9a-fA-F]{6}$/.test(x)) return null;
    return [0, 2, 4].map(i => parseInt(x.slice(i, i + 2), 16));
  },

  wallpaper(c) {
    let layer = document.getElementById('wallpaper');
    if (!layer) {
      layer = document.createElement('div');
      layer.id = 'wallpaper';
      document.body.insertBefore(layer, document.body.firstChild);
    }
    if (!c.wallpaper) {
      layer.style.display = 'none';
      document.body.classList.remove('has-wall');
      return;
    }
    layer.style.display = 'block';
    layer.style.backgroundImage = `url("${c.wallpaper}")`;
    layer.style.filter = `blur(${c.wallpaper_blur || 0}px)`;
    document.body.classList.add('has-wall');
    document.documentElement.style.setProperty('--wall-dim', c.wallpaper_dim ?? 0.72);
  },

  async save(patch) {
    const c = await API.post('/api/settings/appearance', patch);
    this.apply(c);
    return c;
  },
};
