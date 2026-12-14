/* 后端接口封装 */
const API = {
  async req(method, url, body, opts = {}) {
    const init = { method, headers: {} };
    if (body instanceof FormData) {
      init.body = body;
    } else if (body !== undefined && body !== null) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    const res = await fetch(url, init);
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
      } catch (e) { /* ignore */ }
      throw new Error(msg);
    }
    if (opts.raw) return res;
    return res.json();
  },
  get(url) { return this.req('GET', url); },
  post(url, body) { return this.req('POST', url, body); },
  patch(url, body) { return this.req('PATCH', url, body); },
  del(url) { return this.req('DELETE', url); },

  subjects: {
    list: () => API.get('/api/subjects'),
    create: (name, note) => API.post('/api/subjects', { name, note }),
    update: (id, data) => API.patch(`/api/subjects/${id}`, data),
    remove: (id) => API.del(`/api/subjects/${id}`),
    papers: (id) => API.get(`/api/subjects/${id}/papers`),
    stats: (id) => API.get(`/api/subjects/${id}/stats`),
  },
  papers: {
    get: (id) => API.get(`/api/papers/${id}`),
    update: (id, data) => API.patch(`/api/papers/${id}`, data),
    remove: (id) => API.del(`/api/papers/${id}`),
    questions: (id) => API.get(`/api/papers/${id}/questions`),
    addQuestion: (id) => API.post(`/api/papers/${id}/questions`),
  },
  questions: {
    update: (id, data) => API.patch(`/api/questions/${id}`, data),
    remove: (id) => API.del(`/api/questions/${id}`),
  },
  upload: (form) => API.req('POST', '/api/upload', form),
  job: (id) => API.get(`/api/jobs/${id}`),
  practice: {
    start: (cfg) => API.post('/api/practice/start', cfg),
    get: (id) => API.get(`/api/practice/${id}`),
    answer: (id, data) => API.post(`/api/practice/${id}/answer`, data),
    self: (id, data) => API.post(`/api/practice/${id}/self`, data),
    submit: (id, data) => API.post(`/api/practice/${id}/submit`, data || {}),
    result: (id) => API.get(`/api/practice/${id}/result`),
  },
  wrongbook: (sid) => API.get(`/api/wrongbook${sid ? '?subject_id=' + sid : ''}`),
  clearWrong: (qid) => API.del(`/api/wrongbook/${qid}`),
  favorites: (sid) => API.get(`/api/favorites${sid ? '?subject_id=' + sid : ''}`),
  fav: (qid) => API.post(`/api/favorites/${qid}`),
  unfav: (qid) => API.del(`/api/favorites/${qid}`),

  ai: {
    presets: () => API.get('/api/ai/presets'),
    preset: (d) => API.post('/api/ai/providers/preset', d),
    models: (id) => API.get('/api/ai/providers/' + id + '/models'),
    providers: () => API.get('/api/ai/providers'),
    createProvider: (d) => API.post('/api/ai/providers', d),
    updateProvider: (id, d) => API.patch(`/api/ai/providers/${id}`, d),
    removeProvider: (id) => API.del(`/api/ai/providers/${id}`),
    test: (id) => API.post('/api/ai/test', { provider_id: id || null }),
    notes: (qid, kind) => API.get(`/api/ai/notes/${qid}?kind=${kind || 'explain'}`),
    grade: (qid, answer) => API.post('/api/ai/grade', { question_id: qid, user_answer: answer }),
    answer: (qid, force) => API.post('/api/ai/answer', { question_id: qid, force: !!force }),
  },

  code: {
    run: (payload) => API.post('/api/code/run', payload),
  },

  fonts: {
    list: () => API.get('/api/settings/fonts'),
    remove: (id) => API.del('/api/settings/fonts/' + id),
    upload: (file, label) => {
      const fd = new FormData();
      fd.append('file', file);
      if (label) fd.append('label', label);
      return API.req('POST', '/api/settings/fonts', fd);
    },
  },

  videos: {
    list: (sid) => API.get(`/api/videos?subject_id=${sid}`),
    add: (d) => API.post('/api/videos', d),
    update: (id, d) => API.patch(`/api/videos/${id}`, d),
    remove: (id) => API.del(`/api/videos/${id}`),
    download: (id) => API.post(`/api/videos/${id}/download`, {}),
    job: (jid) => API.get(`/api/videos/jobs/${jid}`),
  },

  books: {
    list: (sid) => API.get(`/api/books${sid ? '?subject_id=' + sid : ''}`),
    upload: (form) => API.req('POST', '/api/books/upload', form),
    update: (id, d) => API.patch(`/api/books/${id}`, d),
    remove: (id) => API.del(`/api/books/${id}`),
    manifest: (id) => API.get(`/api/books/${id}/manifest`),
    chapter: (id, i) => API.get(`/api/books/${id}/chapter/${i}`),
    gutSearch: (q) => API.get(`/api/books/gutenberg/search?q=${encodeURIComponent(q)}`),
    gutGet: (gid) => API.post(`/api/books/gutenberg/${gid}`, {}),
    zlibStatus: () => API.get('/api/books/zlib/status'),
    zlibConfig: (d) => API.post('/api/books/zlib/config', d),
    zlibSearch: (q) => API.post('/api/books/zlib/search', { q }),
  },

  packs: {
    exportUrl: (pid) => `/api/papers/${pid}/pack`,
    import: (form) => API.req('POST', '/api/packs/import', form),
    inspect: (form) => API.req('POST', '/api/packs/inspect', form),
    backupUrl: () => '/api/backup',
  },
};
