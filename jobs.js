/* Job discovery shares authentication and the existing community workspace. */
(() => {
  const view = document.querySelector('#jobsView');
  const list = document.querySelector('#jobList');
  const detail = document.querySelector('#jobDetail');
  const dialog = document.querySelector('#jobDialog');
  const detailHome = detail.parentElement;
  const shell = document.querySelector('.site-shell');
  const toastHome = toast.parentElement;
  const search = document.querySelector('#jobSearch');
  const stages = { none: '未投递', applied: '已投递', interview: '面试中', offer: '已获 Offer', rejected: '已结束' };
  let jobs = [], personal = [], sources = [], selected = null, category = '', stage = 'all';
  const kinds = {intern:'实习', campus:'应届校招', experienced:'社招', other:'其他类型'};
  const pageSize = 24;
  let offset = 0, nextOffset = null, total = 0, searchTimer, generation = 0, linked = null;
  const pager = document.querySelector('#jobPager');
  const params = new URLSearchParams(location.search);
  const requestedView = params.get('view');
  const firstView = params.has('job') ? 'discover' : params.has('ask') ? 'community' : params.has('demo') ? 'request' :
    (['home','request','demo-results','community','discover','talks','saved','matches'].includes(requestedView) ? requestedView : 'home');
  let requestedMatch = false;
  let destination = firstView, pendingAction = null, loaded = false, busy = false;
  let returnFocusId = null, scrollLock = null;
  let pendingExperience = null;
  const experienceDrafts = new Map();
  let sharedJob = new URLSearchParams(location.search).get('job');
  let sharedOpened = false;
  const esc = escapeHtml;
  const icon = name => `<i data-lucide="${name}" aria-hidden="true"></i>`;
  const icons = () => window.lucide?.createIcons();
  const date = value => value && !Number.isNaN(Date.parse(value)) ? new Date(value).toLocaleDateString('zh-CN', {month:'numeric',day:'numeric'}) : '待确认';
  const mark = j => `<span class="company-mark mark-${esc(j.source)}" aria-hidden="true">${esc(j.company.charAt(0))}</span>`;
  const state = id => personal.find(j => j.id === id) || {saved: false, stage:'none'};
  function region(location) {
    if (/中国大陆|上海|北京|深圳|广州|杭州|武汉|南京|成都|西安|苏州|天津|重庆|长沙|合肥|珠海|东莞|厦门|shanghai|beijing|shenzhen|hangzhou|mainland/i.test(location)) return 'china';
    if (/singapore|japan|tokyo|india|bengaluru|bangalore|hong kong|taiwan|korea|singapore|asia|亚洲/i.test(location)) return 'asia';
    if (/london|berlin|paris|dublin|amsterdam|europe|united kingdom|uk\b|germany|france|poland|lisbon|warsaw|zurich/i.test(location)) return 'europe';
    if (/united states|usa|u\.s\.|san francisco|new york|seattle|california|canada|toronto|brazil|austin|boston|san jose|mountain view|washington|denver|atlanta|sunnyvale|bellevue|palo alto|mexico|chicago/i.test(location)) return 'americas';
    return 'other';
  }
  function filtered() {
    if (destination !== 'saved') return jobs; // The server searches across the entire public catalog.
    const kind = document.querySelector('#jobKind').value;
    const text = search.value.trim().toLowerCase();
    const location = document.querySelector('#jobLocation').value;
    const remote = document.querySelector('#remoteOnly').checked;
    return (destination === 'saved' ? personal.filter(j => j.saved || j.stage !== 'none') : jobs).filter(j =>
      (!text || `${j.title} ${j.company} ${j.location} ${j.category}`.toLowerCase().includes(text)) &&
      (!category || j.category === category) && (!kind || j.kind === kind) && (!location || (j.region || region(j.location)) === location) && (!remote || j.remote) &&
      (destination !== 'saved' || stage === 'all' || (stage === 'saved' ? j.saved : j.stage === stage))
    ).sort((a,b) => {
      const sort = document.querySelector('#jobSort').value;
      if (sort === 'domestic') {
        const rank = j => (region(j.location)==='china' ? 0 : 10) + (['AI / 数据','产品 / 设计','技术 / 工程'].includes(j.category) ? 0 : 1);
        if (rank(a)!==rank(b)) return rank(a)-rank(b);
      }
      return b.updated_at.localeCompare(a.updated_at);
    });
  }
  function updateNav() {
    document.querySelectorAll('.workspace-nav [data-destination]').forEach(button => {
      const section = ['request','demo-results'].includes(destination) ? 'home' : destination === 'matches' ? 'community' : destination === 'saved' ? 'discover' : destination;
      const active = button.dataset.destination === section;
      button.classList.toggle('is-active', active);
      if (active) button.setAttribute('aria-current','page'); else button.removeAttribute('aria-current');
    });
    document.querySelector('#trackerLink').classList.toggle('is-hidden', destination === 'saved');
    document.querySelector('#backDiscover').classList.toggle('is-hidden', destination !== 'saved');
    for (const id of ['#manageTopic','#myNextMatch']) document.querySelector(id).classList.toggle('is-hidden', !me?.user);
    const count = personal.filter(j => j.saved || j.stage !== 'none').length;
    document.querySelector('#savedCount').textContent = count;
    document.querySelector('#savedCount').classList.toggle('is-hidden', !count);
    document.querySelector('#jobLogin').classList.toggle('is-hidden', Boolean(me?.user));
    avatarButton.classList.toggle('is-hidden', !me?.user);
    if (me?.user) avatarButton.textContent = (me.user.name || me.user.email).charAt(0).toUpperCase();
  }
  function render() {
    const activePurpose = dialog.open ? detail.querySelector('[data-purpose][aria-pressed="true"]')?.dataset.purpose : null;
    const focusId = dialog.open ? document.activeElement?.id : null;
    const detailScroll = dialog.open ? detail.querySelector('.detail-scroll')?.scrollTop : 0;
    const expanded = dialog.open && detail.querySelector('details')?.open;
    updateNav();
    const rows = filtered();
    const tracking = destination === 'saved';
    document.querySelector('#jobSources').classList.toggle('is-hidden', tracking);
    view.dataset.mode = destination;
    document.querySelector('#jobsTitle').textContent = tracking ? '收藏与进展' : '发现实习';
    document.querySelector('#jobsSubtitle').textContent = tracking ? '收藏与投递进展' : '从字节公开岗位出发，匹配能聊项目的人，或找人一起准备。';
    document.querySelector('#trackerFilters').classList.toggle('is-hidden', !tracking);
    document.querySelectorAll('[data-stage]').forEach(button => {
      const key = button.dataset.stage;
      const count = personal.filter(j=>key==='all' ? j.saved || j.stage!=='none' : key==='saved' ? j.saved : j.stage===key).length;
      const label = key==='all' ? '全部' : key==='saved' ? '已收藏' : stages[key];
      button.textContent = me?.user ? `${label} ${count}` : label;
      button.setAttribute('aria-pressed', String(stage===key));
    });
    document.querySelector('#jobResultCount').textContent = tracking ? (me?.user ? rows.length + ' 个已记录的岗位' : '收藏与投递进展') : '共 ' + total.toLocaleString('zh-CN') + ' 个公开岗位';
    pager.hidden = tracking || total <= pageSize;
    document.querySelector('#jobPrev').disabled = offset === 0;
    document.querySelector('#jobNext').disabled = nextOffset === null;
    document.querySelector('#jobRange').textContent = rows.length ? (offset + 1) + '–' + (offset + rows.length) : '';
    list.setAttribute('aria-busy','false');
    const externalSelection = !tracking && linked && selected === linked.id;
    if (!rows.length && !externalSelection) {
      closeDetail();
      list.innerHTML = `<div class="jobs-empty">${icon(tracking ? 'bookmark' : 'search')}<h2>${tracking ? '收藏的岗位会放在这里' : '暂时没有符合条件的岗位'}</h2><p>${tracking ? '在岗位详情点收藏，就能在这里记录投递进展。' : !sources.some(s => s.count) ? '字节官网岗位正在同步，可稍后再来。' : '试试其他关键词、招聘类型或地区。'}</p><button id="jobsEmptyAction">浏览全部机会</button></div>`;
      document.querySelector('#jobsEmptyAction').onclick = reset;
      selected = null;
      detail.innerHTML = `<div class="detail-placeholder">${icon('briefcase-business')}<h2>给下一步，留一点可能</h2><p>选中一个岗位，在这里查看完整信息。</p></div>`;
      icons(); return;
    }
    if (!externalSelection && !rows.some(j => j.id === selected)) selected = rows[0].id;
    list.innerHTML = rows.map(j => {
      const action = state(j.id);
      return `<article class="job-card ${tracking && j.id === selected ? 'is-selected' : ''}"><button class="job-open" data-job-id="${esc(j.id)}" aria-label="查看 ${esc(j.company)} ${esc(j.title)}" ${tracking ? `aria-pressed="${j.id === selected}"` : 'aria-haspopup="dialog" aria-controls="jobDialog"'}><div class="company-line">${mark(j)}<span>${esc(j.company)}</span>${(j.region || region(j.location))==='china'?'<span class="domestic-label">国内</span>':''}</div><h2>${esc(j.title)}</h2><div class="job-card-meta">${icon('map-pin')}<span>${esc(j.location.replace('中国大陆 · ',''))}</span></div>${j.experience_count ? `<span class="experience-availability">同公司同方向 · ${Number(j.experience_count)} 条经历</span>` : ''}<div class="job-card-bottom"><span class="job-tag">${esc(kinds[j.kind] || '其他类型')} · ${esc(j.category)}</span><span>${!j.active ? '原站已下架' : j.recent === 0 ? '待官网核对' : action.stage !== 'none' ? stages[action.stage] : `${date(j.updated_at || j.checked_at)} ${j.updated_at ? '发布 / 更新' : '核对'}`}</span></div></button><button class="icon-command job-save" data-save-id="${esc(j.id)}" aria-label="${action.saved ? '取消收藏' : '收藏'} ${esc(j.title)}" title="${action.saved ? '取消收藏' : '收藏岗位'}" aria-pressed="${Boolean(action.saved)}">${icon('bookmark')}</button></article>`;
    }).join('');
    list.querySelectorAll('[data-job-id]').forEach(button => button.onclick = () => {
      selected = button.dataset.jobId;
      render();
      returnFocusId = selected;
      if (destination === 'discover' || matchMedia('(max-width:720px)').matches) openDetail();
      else focusCard();
    });
    list.querySelectorAll('[data-save-id]').forEach(button => button.onclick = () => action(button.dataset.saveId, {saved:!state(button.dataset.saveId).saved}));
    renderDetail(externalSelection ? linked : rows.find(j => j.id === selected)); icons();
    if (activePurpose && dialog.open) detail.querySelector('[data-purpose="' + activePurpose + '"]')?.click();
    if (expanded && detail.querySelector('details')) detail.querySelector('details').open = true;
    if (detailScroll) detail.querySelector('.detail-scroll').scrollTop = detailScroll;
    if (focusId) document.getElementById(focusId)?.focus({preventScroll:true});
  }
  function renderDetail(j) {
    const s = state(j.id);
    const paragraphs = j.description.split(/\n\n+/).filter(Boolean);
    const paragraphHtml = rows => rows.map(p=>`<p>${esc(p)}</p>`).join('');
    detail.innerHTML = `<button id="jobDetailClose" class="detail-close">${icon('chevron-left')}返回岗位列表</button><div class="detail-scroll"><div class="detail-topline"><div class="detail-company">${mark(j)}${esc(j.company)}</div><span class="job-tag">${!j.active ? '原站已下架' : j.recent === 0 ? '待官网核对' : '官网公开岗位'}</span></div><h2 id="jobDetailTitle">${esc(j.title)}</h2><div class="detail-facts"><span>${icon('map-pin')}${esc(j.location)}</span><span>${icon('briefcase-business')}${esc(kinds[j.kind] || '其他类型')}</span>${j.remote ? `<span>${icon('laptop')}远程</span>` : ''}</div><section id="jobExperiences" class="job-experiences" aria-label="实际工作经历" data-job-id="${esc(j.id)}"><p class="experience-muted">正在读取工作经历…</p></section><div class="description-heading"><h3>企业 JD</h3><span>来自招聘官网</span></div><div class="job-description">${paragraphHtml(paragraphs.slice(0,5)) || '<p>完整职位要求请查看原站。</p>'}${paragraphs.length>5 ? `<details><summary>展开完整岗位介绍</summary>${paragraphHtml(paragraphs.slice(5))}</details>` : ''}</div><div class="detail-source">来源：${esc(j.company)} 招聘页 · ${date(j.checked_at)} 读取<br />薪资、资格及截止日期以企业原站为准。</div></div><div class="detail-actions">${j.active ? `<a class="apply-link" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">${j.recent === 0 ? '去官网核对' : '原站申请'}${icon('arrow-up-right')}</a>` : '<span class="job-tag">该岗位已结束招聘</span>'}<button id="detailSave" class="icon-command" aria-label="${s.saved ? '取消收藏' : '收藏岗位'}" title="${s.saved ? '取消收藏' : '收藏岗位'}" aria-pressed="${Boolean(s.saved)}">${icon(s.saved ? 'bookmark-check' : 'bookmark')}</button><button id="detailShare" class="icon-command" aria-label="复制岗位链接" title="复制岗位链接">${icon('share-2')}</button><label class="stage-select"><select id="applicationStage" aria-label="投递进展">${Object.entries(stages).map(([key,label])=>`<option value="${key}" ${s.stage===key?'selected':''}>${label}</option>`).join('')}</select></label></div>`;
    if (j.source === 'bytedance') window.PingoPartners.jobPanel(detail, j, closeDetail, openDetail, region => loadExperiences(j, 'interview', region));
    detail.classList.add('has-content');
    detail.querySelector('.detail-close').onclick = closeDetail;
    document.querySelector('#detailSave').onclick = () => action(j.id,{saved:!s.saved});
    document.querySelector('#applicationStage').onchange = event => action(j.id,{stage:event.target.value});
    document.querySelector('#detailShare').onclick = async () => {
      const link = new URL('/', location.origin); link.searchParams.set('job',j.id);
      try { await navigator.clipboard.writeText(`${j.company} · ${j.title}\n一起看看这个岗位：${link}`); showToast('岗位分享链接已复制'); }
      catch { showToast('复制失败，请从原站复制链接'); }
    };
    if (dialog.open || destination === 'saved' && !matchMedia('(max-width:720px)').matches) loadExperiences(j);
  }
  async function loadExperiences(j, kind = 'work', region = detail.querySelector('#jobExperiences')) {
    const interview = kind === 'interview';
    const suffix = interview ? '?kind=interview' : '';
    const draftKey = kind + '/' + j.id;
    const reload = () => {
      const current = detail.querySelector(interview ? '.interview-notes' : '#jobExperiences');
      return loadExperiences(j, kind, current);
    };
    if (!j || !region || region.dataset.jobId !== j.id) return;
    try {
      const [publicData, ownData] = await Promise.all([
        api('/api/jobs/' + encodeURIComponent(j.id) + '/experiences' + suffix),
        me?.user ? api('/api/jobs/' + encodeURIComponent(j.id) + '/experiences/mine' + suffix) : Promise.resolve({experiences: []})
      ]);
      if (!region.isConnected) return;
      const own = ownData.experiences;
      const statuses = {pending: '待审核', published: '已公开', rejected: '未通过 / 已下架'};
      const entries = publicData.experiences.concat(own.filter(e => e.status !== 'published'));
      region.innerHTML = '<div class="experience-heading"><h3>' + (interview ? '这个岗位的面经' : '实际工作经历') + '</h3><span>' + publicData.experiences.length + ' 条公开经历</span></div>' +
        '<p class="experience-muted">' + (interview ? '来自面过这个岗位的人。轮次和问题可能随团队、时间变化。' : '同公司 · 同方向的本人自述，未核验任职。不代表当前团队或这份 JD 的实际情况。') + '</p>' +
        (entries.length ? entries.map(e => {
          const mine = own.find(row => row.id === e.id);
          return '<article class="experience-entry"><div class="experience-meta"><strong>' + esc(e.role_title) + '</strong><span>' + e.year + ' 年 · ' + (mine ? statuses[mine.status] : '本人自述') + '</span></div>' +
            '<p class="experience-body">' + esc(e.body) + '</p>' +
            (mine ? '<button class="experience-withdraw text-button" data-experience-id="' + e.id + '">撤回这条经历</button>' :
              '<details class="experience-report"><summary>举报</summary><form data-report-id="' + e.id + '"><select aria-label="举报原因"><option>包含隐私或机密</option><option>疑似虚假经历</option><option>攻击或广告</option><option>其他问题</option></select><button type="submit">提交举报</button></form></details>') + '</article>';
        }).join('') : '<p class="experience-empty">' + (interview ? '这个岗位还没有已公开的面经。面过的话，欢迎留下你最想提前知道的一件事。' : '还没有这类工作的经历分享。当前只能参考企业 JD，不将招聘描述当作实际工作结论。') + '</p>') +
        '<details class="experience-editor"><summary>' + (interview ? '我面过，写一条面经' : '我做过，写一条') + '</summary><form class="experience-form" id="' + (interview ? 'interviewForm' : 'experienceForm') + '">' +
        '<div class="experience-fields"><label>当时的岗位<input name="role_title" maxlength="100" value="' + esc(j.title.slice(0,100)) + '"></label>' +
        '<label>经历年份<select name="year" aria-label="经历年份">' + Array.from({length: new Date().getFullYear() - 1999}, (_,i) => new Date().getFullYear() - i).map(y => '<option>' + y + '</option>').join('') + '</select></label></div>' +
        '<label>' + (interview ? '哪一轮，你被问到了什么？' : '实际上做了什么') + '<textarea name="body" rows="3" minlength="20" maxlength="1600" required placeholder="' + (interview ? '可以聊聊项目被追问的细节、你的准备和复盘。请勿分享保密题目。' : '比如，日常主要做什么？入职前最该问清哪件事？') + '"></textarea></label>' +
        '<label class="experience-consent"><input name="confirmed" type="checkbox" required>这是本人经历，不含他人隐私、客户资料或未公开业务信息</label>' +
        '<p class="experience-muted">公开时不显示姓名和邮箱；具体经历仍可能让熟人识别你。内容审核不等于任职核验，提交后可撤回。</p>' +
        '<button class="experience-submit" type="submit">' + icon('send') + '提交审核</button></form></details>' +
        '<p class="experience-feedback" role="status"></p>';
      const editor = region.querySelector('.experience-editor');
      const form = region.querySelector('.experience-form');
      const draft = experienceDrafts.get(draftKey);
      if (draft) {
        for (const [key, value] of Object.entries(draft)) {
          if (form.elements[key]) {
            if (key === 'confirmed') form.elements[key].checked = value;
            else form.elements[key].value = value;
          }
        }
        editor.open = Boolean(draft.open);
      }
      const captureDraft = () => experienceDrafts.set(draftKey, {
        role_title: form.elements.role_title.value, year: form.elements.year.value,
        body: form.elements.body.value, confirmed: form.elements.confirmed.checked, open: editor.open
      });
      form.addEventListener('input', captureDraft);
      editor.addEventListener('toggle', () => { if (editor.isConnected) captureDraft(); });
      form.onsubmit = event => {
        event.preventDefault();
        captureDraft();
        const payload = {kind, role_title:form.elements.role_title.value, year:Number(form.elements.year.value),
          body:form.elements.body.value, confirmed:form.elements.confirmed.checked};
        performJobWrite('验证邮箱后提交这段经历，审核通过后匿名展示。', async () => {
          const button = form.querySelector('button[type=submit]');
          button.disabled = true;
          try {
            await api('/api/jobs/' + encodeURIComponent(j.id) + '/experiences', {method:'POST',body:JSON.stringify(payload)});
            experienceDrafts.delete(draftKey);
            await reload();
            showToast('已提交审核，暂未公开');
          } catch (error) { region.querySelector('.experience-feedback').textContent = error.message; }
          finally { button.disabled = false; }
        });
      };
      region.querySelectorAll('.experience-withdraw').forEach(button => button.onclick = async () => {
        if (!window.confirm('撤回后将从公开页面删除，确定撤回？')) return;
        button.disabled = true;
        try {
          await api('/api/job-experiences/' + button.dataset.experienceId, {method:'DELETE'});
          await reload();
          showToast('经历已撤回');
        } catch (error) { region.querySelector('.experience-feedback').textContent = error.message; button.disabled = false; }
      });
      region.querySelectorAll('[data-report-id]').forEach(form => form.onsubmit = event => {
        event.preventDefault();
        const reason = form.querySelector('select').value;
        performJobWrite('验证邮箱后提交这条举报。', async () => {
          const button = form.querySelector('button');
          button.disabled = true;
          try {
            await api('/api/job-experiences/' + form.dataset.reportId + '/report', {method:'POST',body:JSON.stringify({reason})});
            form.closest('details').open = false;
            region.querySelector('.experience-feedback').textContent = '举报已提交，待人工复核。';
          } catch (error) { region.querySelector('.experience-feedback').textContent = error.message; }
          finally { button.disabled = false; }
        });
      });
      icons();
    } catch (error) {
      if (!region.isConnected) return;
      region.innerHTML = '<p class="experience-muted">' + (interview ? '面经' : '工作经历') + '暂时无法读取。</p><button class="text-button">重新读取</button>';
      region.querySelector('button').onclick = reload;
    }
  }
  function focusCard() {
    const card = [...list.querySelectorAll('[data-job-id]')].find(button => button.dataset.jobId === returnFocusId);
    (card || document.querySelector('#jobResultCount')).focus({preventScroll:true});
  }
  function openDetail() {
    if (dialog.open) return;
    scrollLock = {body: document.body.style.overflow, shell: shell.style.overflow, x: scrollX, y: scrollY, top: shell.scrollTop};
    dialog.append(detail);
    // Native modal dialogs cover ordinary page layers, including the shared toast.
    dialog.append(toast);
    dialog.showModal();
    document.body.style.overflow = 'hidden';
    shell.style.overflow = 'hidden';
    detail.querySelector('.detail-close').focus({preventScroll:true});
    loadExperiences(jobs.find(j => j.id === selected) || personal.find(j => j.id === selected) || linked);
  }
  function closeDetail() {
    if (!dialog.open) return;
    dialog.close();
    detailHome.append(detail);
    toastHome.append(toast);
    document.body.style.overflow = scrollLock.body;
    shell.style.overflow = scrollLock.shell;
    shell.scrollTop = scrollLock.top;
    window.scrollTo(scrollLock.x, scrollLock.y);
    scrollLock = null;
    focusCard();
  }
  dialog.addEventListener('cancel', event => { event.preventDefault(); closeDetail(); });
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) closeDetail();
  });
  function hide() { view.classList.add('is-hidden'); closeDetail(); }
  function login(hint) {
    // The native login dialog sits over the job detail so closing it preserves the open form and scroll.
    showLogin(hint);
  }
  function performJobWrite(hint, write) {
    if (me?.user) return write();
    pendingExperience = write;
    login(hint);
  }
  function loginCancelled() {
    pendingAction = null;
    pendingExperience = null;
  }
  async function loadPersonal() {
    personal = me?.user ? (await api('/api/jobs/mine')).jobs : [];
  }
  async function action(id, patch) {
    if (!me?.user) {
      pendingAction = {id,patch};
      login(patch.stage !== undefined ? '验证邮箱后保存这个岗位的投递进展。' : '验证邮箱后把这个岗位放进“收藏与进展”。');
      return;
    }
    if (busy) return;
    busy = true;
    try {
      await api(`/api/jobs/${encodeURIComponent(id)}/action`, {method:'PATCH',body:JSON.stringify(patch)});
      await loadPersonal(); render();
      showToast(patch.stage !== undefined ? '投递进展已更新' : patch.saved ? '岗位已收藏' : '已取消收藏');
    } catch (error) { showToast(error.message); render(); }
    finally { busy=false; }
  }
  function reset() {
    search.value=''; category=''; stage='all'; document.querySelector('#jobLocation').value=''; document.querySelector('#remoteOnly').checked=false;
    document.querySelectorAll('[data-category]').forEach(b=>{b.classList.toggle('is-active',b.dataset.category==='');b.setAttribute('aria-pressed',String(b.dataset.category===''));});
    document.querySelector('#jobKind').value='';
    offset=0; loaded=false;
    navigate('discover');
  }
  async function refresh() {
    const version = ++generation;
    const qs = new URLSearchParams({limit:pageSize, offset, q:search.value.trim(), category,
      region:document.querySelector('#jobLocation').value, kind:document.querySelector('#jobKind').value,
      remote:document.querySelector('#remoteOnly').checked, sort:document.querySelector('#jobSort').value});
    list.setAttribute('aria-busy','true');
    document.querySelector('#jobPrev').disabled = document.querySelector('#jobNext').disabled = true;
    try {
      const data = await api('/api/jobs?' + qs);
      if (version !== generation || destination !== 'discover') return;
      if (offset && !data.jobs.length) { offset=0; return refresh(); }
      jobs=data.jobs; sources=data.sources; total=data.total; nextOffset=data.next_offset; loaded=true;
      document.querySelector('#sourceStatus').textContent = sources.some(s => s.count) ? '字节招聘官网' : '等待岗位同步';
      render();
    } catch (error) {
      if (version !== generation || destination !== 'discover') return;
      loaded = false; pager.hidden = true; list.setAttribute('aria-busy','false');
      document.querySelector('#jobResultCount').textContent = '岗位暂时无法读取';
      list.innerHTML='<div class="jobs-empty"><p>' + esc(error.message) + '</p><button id="retryJobs">重新加载</button></div>';
      document.querySelector('#retryJobs').onclick=refresh;
    }
  }
  function filterChanged(delay=0) {
    clearTimeout(searchTimer);
    if (destination === 'saved') { render(); return; }
    ++generation; offset=0; loaded=false; linked=null;
    searchTimer=setTimeout(refresh, delay);
  }
  async function changePage(next) {
    if (next == null) return;
    offset=next; linked=null; selected=null;
    await refresh();
    if (destination === 'discover') document.querySelector('#jobResultCount').focus();
  }
  document.querySelector('#jobPrev').onclick=()=>changePage(Math.max(0, offset-pageSize));
  document.querySelector('#jobNext').onclick=()=>changePage(nextOffset);
  async function navigate(next, runMatch = false) {
    window.PingoProduct?.hide();
    const restoring = window.PingoProduct?.restoringHistory();
    if (restoring) {
      const restored = new URLSearchParams(location.search);
      sharedJob = restored.get('job'); sharedOpened = false;
      window.PingoTalk.restoreSharedQuestion(restored.get('ask'));
    }
    if (next !== 'matches') requestedMatch = false;
    else if (runMatch) requestedMatch = true;
    const changing = next !== destination;
    if (changing) {
      clearTimeout(searchTimer); ++generation; offset=0; loaded=false; linked=null;
    }
    if (!restoring && (changing || next === 'community' && !new URLSearchParams(location.search).has('ask'))) {
      const url = new URL(location.href);
      url.searchParams.delete('job');
      url.searchParams.delete('ask');
      url.searchParams.delete('people');
      url.searchParams.delete('demo');
      if (next === 'home') url.searchParams.delete('view');
      else url.searchParams.set('view', next);
      if (url.href !== location.href) {
        if (changing) history.pushState(null, '', url);
        else history.replaceState(null, '', url);
      }
    }
    const preserveView = next === destination && !view.classList.contains('is-hidden');
    if (next !== destination && next !== 'community') {
      document.querySelector('.site-shell').scrollTop=0;
      search.value=''; category=''; stage='all'; document.querySelector('#jobKind').value='';
      document.querySelector('#jobLocation').value=''; document.querySelector('#remoteOnly').checked=false;
      document.querySelectorAll('[data-category]').forEach(b=>{b.classList.toggle('is-active',b.dataset.category==='');b.setAttribute('aria-pressed',String(b.dataset.category===''));});
      document.querySelectorAll('[data-stage]').forEach(b=>b.classList.toggle('is-active',b.dataset.stage==='all'));
    }
    destination=next; updateNav();
    if (['home','request','demo-results'].includes(next)) {
      hideAllViews();
      window.PingoProduct.show(next);
      return;
    }
    if (next === 'community' || next === 'talks' || next === 'matches') {
      hideAllViews();
      document.querySelector('.site-shell').scrollTop = 0;
      if (next === 'community') {
        communityGuest.classList.remove('is-hidden');
        await window.PingoTalk.home();
      } else if (next === 'talks') {
        document.querySelector('#talksView').classList.remove('is-hidden');
        await window.PingoTalk.inbox();
      } else if (window.PingoMatchPreview.has()) {
        requestedMatch = false; await window.PingoMatchPreview.open();
      } else if (!me?.user?.profile_complete) {
        showProfile();
      } else {
        showResults();
        setResultsView('matches');
        try {
          await loadMatches();
          if (destination === 'matches' && requestedMatch) {
            requestedMatch = false;
            if (!matches.length && pool.count >= 2 && !me.pool_pass?.paused) await confirmEarlyMatch();
          }
        } catch (error) { showToast(error.message); }
      }
      return;
    }
    if (!preserveView) { hideAllViews(); view.classList.remove('is-hidden'); }
    updateNav();
    if (next === 'saved' || loaded) render(); else await refresh();
    if (sharedJob && !sharedOpened && next === 'discover' && destination === next) {
      sharedOpened = true;
      try {
        const item = jobs.find(j => j.id === sharedJob) || await api('/api/jobs/' + encodeURIComponent(sharedJob));
        if (destination !== next) return;
        linked=item; selected=item.id; returnFocusId=item.id;
        render(); openDetail();
        const intent = new URLSearchParams(location.search).get('people');
        if (['prepare','consult'].includes(intent)) detail.querySelector('[data-purpose="' + intent + '"]')?.click();
      } catch (error) { showToast(error.message); }
    }
  }
  async function authChanged() {
    try { await loadPersonal(); } catch (error) { showToast(error.message); }
    updateNav();
    if (pendingAction) {
      const pending = pendingAction; pendingAction = null;
      await action(pending.id, pending.patch);
    } else if (pendingExperience) {
      const write = pendingExperience; pendingExperience = null;
      await write();
    } else if (!window.PingoTalk.hasPending()) {
      await navigate(destination);
    }
    await window.PingoTalk.afterLogin();
  }
  document.querySelectorAll('[data-destination]').forEach(b=>b.addEventListener('click',()=>{
    if (b.dataset.destination === 'community') window.PingoTalk.clearSearch();
    navigate(b.dataset.destination);
  }));
  document.querySelector('#jobLogin').onclick = () => login('验证邮箱后查看你的搭子邀请和私聊。');
  document.querySelector('#myNextMatch').onclick = () => window.PingoTalk.recommendations();
  document.querySelector('#joinCommunity').onclick = () => window.PingoTalk.recommendations();
  document.querySelector('#bottomCommunity').onclick = () => {
    window.PingoTalk.clearSearch();
    navigate('community');
  };
  document.querySelector('#jobSources').onclick=()=>{
    openSheet('<h2 id="sheetTitle">岗位来源</h2><p>仅收录字节跳动官网对外开放的自招岗位，已排除第三方派遣和劳务顾问。同一职位按官网 ID 去重，各入口数量可能重叠。</p>' +
      sources.map(s => '<div class="source-row"><a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">' + esc(s.name) + '</a><small>' +
        (s.checked_at ? (s.complete ? '已读完' : s.error?.startsWith('翻页期间') ? '已到末页，期间有变动' : '部分收录') + ' · 本轮读取 ' + s.count + (s.reported_total == null ? '' : ' / 官网 ' + s.reported_total) + ' 个 · 收录 ' + s.listed_count + ' 个<br>' + date(s.checked_at) + ' 核对' : '等待首次同步') +
        '</small></div>').join('') + '<p>官网招聘随时变化，申请条件和开放状态以原站为准。</p>');
  };
  search.addEventListener('input',()=>filterChanged(180));
  ['jobLocation','jobKind','remoteOnly','jobSort'].forEach(id=>document.querySelector('#'+id).addEventListener('change',()=>filterChanged()));
  document.querySelectorAll('[data-category]').forEach(b=>b.onclick=()=>{
    category=b.dataset.category;
    document.querySelectorAll('[data-category]').forEach(el=>{el.classList.toggle('is-active',el===b);el.setAttribute('aria-pressed',String(el===b));});filterChanged();
  });
  document.querySelectorAll('[data-stage]').forEach(b=>b.onclick=()=>{stage=b.dataset.stage;document.querySelectorAll('[data-stage]').forEach(el=>el.classList.toggle('is-active',el===b));render();});
  window.PingoJobs = {navigate, hide, authChanged, loginCancelled, firstView, community: () => ['community','matches'].includes(destination),
    signedOut: () => {
      window.PingoMatchPreview.clear();
      personal = []; pendingAction = null; pendingExperience = null;
      experienceDrafts.clear(); window.PingoTalk.reset(); navigate('community');
    }};
  icons();
})();
