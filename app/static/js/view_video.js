/* 科目视频：B 站在线播放 / 可选下载 */

const Video = {
  async render(sid) {
    const main = $('#main');
    main.innerHTML = `<div class="empty"><span class="spin"></span></div>`;
    const [subjects, list] = await Promise.all([API.subjects.list(), API.videos.list(sid)]);
    const sub = subjects.find(s => s.id === sid);
    if (!sub) { main.innerHTML = `<div class="empty"><h3>科目不存在</h3><a href="#/">回首页</a></div>`; return; }

    const cards = list.map(v => `
      <div class="vid-card" data-id="${v.id}">
        <div class="vid-head">
          <div class="vid-title">${esc(v.title)}</div>
          <span class="badge">${esc(v.bvid)}${+v.page > 1 ? ' P' + v.page : ''}</span>
        </div>
        ${v.note ? `<div class="small muted" style="margin:4px 0 6px">${esc(v.note)}</div>` : ''}
        <div class="row" style="margin-top:8px">
          <button class="btn sm primary" data-act="play">播放</button>
          ${v.exists ? `<button class="btn sm" data-act="local">本地播放</button>` : `<button class="btn sm" data-act="dl">下载</button>`}
          <span class="spacer"></span>
          <button class="btn sm" data-act="bili">B 站打开</button>
          <button class="btn sm danger" data-act="del">删除</button>
        </div>
        <div class="dl-bar" style="display:none"><div class="dl-fill"></div></div>
        <div class="dl-msg small muted"></div>
      </div>`).join('');

    main.innerHTML = `
      <div class="page-head">
        <div>
          <div class="small muted"><a href="#/s/${sid}">← ${esc(sub.name)}</a></div>
          <h1 class="page-title">视频</h1>
          <div class="page-sub">${list.length} 个视频 · 默认嵌 B 站播放器，也可以下到本机离线看</div>
        </div>
        <button class="btn primary" id="vid-add">＋ 添加视频</button>
      </div>
      <div class="card card-pad" id="vid-list">
        ${cards || `<div class="muted" style="padding:8px 0">这个科目还没有视频。点右上角「添加视频」，粘 B 站链接或 BV 号。</div>`}
      </div>
      <div class="card card-pad" style="margin-top:16px">
        <div class="small muted">
          在线播放走 B 站播放器（需要联网）；点「下载」会用 yt-dlp 存到 <code>data/videos/</code>，下完可离线播放。
          下载 B 站视频请自行确认版权与账号权限，部分视频需要登录 Cookie。
        </div>
      </div>`;

    main.querySelector('#vid-add').onclick = () => Video.addDialog(sid, () => Video.render(sid));

    $$('.vid-card', main).forEach(card => {
      const id = +card.dataset.id;
      const v = list.find(x => x.id === id);
      card.querySelectorAll('[data-act]').forEach(b => {
        b.onclick = async () => {
          const act = b.dataset.act;
          if (act === 'play') return Video.player(v);
          if (act === 'bili') return window.open(`https://www.bilibili.com/video/${v.bvid}${+v.page > 1 ? '?p=' + v.page : ''}`, '_blank');
          if (act === 'local') return Video.player(v, true);
          if (act === 'del') {
            if (!await confirmBox('删除这个视频？本地文件也会删掉。')) return;
            await API.videos.remove(id);
            return Video.render(sid);
          }
          if (act === 'dl') {
            b.disabled = true; b.textContent = '下载中…';
            const bar = card.querySelector('.dl-bar');
            const fill = card.querySelector('.dl-fill');
            const msg = card.querySelector('.dl-msg');
            bar.style.display = 'block';
            try {
              const { job_id } = await API.videos.download(id);
              const tick = async () => {
                const j = await API.videos.job(job_id);
                fill.style.width = (j.pct || 0) + '%';
                msg.textContent = j.msg || '';
                if (j.status === 'running') return setTimeout(tick, 800);
                if (j.status === 'done') { toast('下载完成'); return Video.render(sid); }
                b.disabled = false; b.textContent = '下载';
                toast('下载失败：' + (j.msg || ''), 'err');
              };
              tick();
            } catch (e) {
              b.disabled = false; b.textContent = '下载';
              toast(e.message, 'err');
            }
          }
        };
      });
    });
  },

  player(v, local) {
    const m = modal({
      title: v.title,
      wide: true,
      body: local || v.exists
        ? `<video src="/api/videos/file/${v.id}" controls style="width:100%;max-height:64vh;background:#000;border-radius:8px"></video>`
        : `<div class="vid-embed"><iframe src="${v.embed}" allowfullscreen scrolling="no" frameborder="0"></iframe></div>`,
      footer: local || v.exists
        ? `<button class="btn" data-close>关闭</button><button class="btn" id="vp-online">在线播放</button>`
        : `<button class="btn" data-close>关闭</button><button class="btn" id="vp-bili">去 B 站看</button>`,
    });
    const on = m.el.querySelector('#vp-bili');
    if (on) on.onclick = () => window.open(`https://www.bilibili.com/video/${v.bvid}`, '_blank');
    const ol = m.el.querySelector('#vp-online');
    if (ol) ol.onclick = () => { m.close(); Video.player({ ...v, exists: false }); };
  },

  async addDialog(sid, done) {
    const m = modal({
      title: '添加视频',
      body: `
        <label class="field"><span>B 站链接或 BV 号</span>
          <input id="v-url" placeholder="https://www.bilibili.com/video/BV1xx411c7mD"></label>
        <div class="row" style="gap:12px;margin-top:10px">
          <label class="field" style="flex:1"><span>分 P（默认 1）</span><input id="v-page" value="1"></label>
          <label class="field" style="flex:2"><span>标题（留空自动抓）</span><input id="v-title" placeholder="例如 第 3 章 极限"></label>
        </div>
        <label class="field" style="margin-top:10px"><span>备注（可选）</span><input id="v-note" placeholder="看到第几分钟"></label>`,
      footer: `<button class="btn" data-close>取消</button><button class="btn primary" id="v-ok">添加</button>`,
    });
    m.el.querySelector('#v-url').focus();
    m.el.querySelector('#v-ok').onclick = async () => {
      const url = m.el.querySelector('#v-url').value.trim();
      if (!url) return toast('粘个链接', 'err');
      const btn = m.el.querySelector('#v-ok');
      btn.disabled = true; btn.textContent = '识别中…';
      try {
        await API.videos.add({
          subject_id: sid,
          url,
          page: parseInt(m.el.querySelector('#v-page').value) || 1,
          title: m.el.querySelector('#v-title').value.trim(),
          note: m.el.querySelector('#v-note').value.trim(),
        });
        m.close(); toast('已添加'); done();
      } catch (e) {
        toast(e.message, 'err');
        btn.disabled = false; btn.textContent = '添加';
      }
    };
  },
};
