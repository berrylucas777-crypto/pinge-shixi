/* Public topics, one-to-one invitations and each participant's private follow-up. */
(() => {
  const $ = selector => document.querySelector(selector);
  const esc = escapeHtml;
  const icon = name => '<i data-lucide="' + name + '" aria-hidden="true"></i>';
  const icons = () => window.lucide?.createIcons();
  const request = (path, method, data) => api('/api/talk/' + path, {method, body: data === undefined ? undefined : JSON.stringify(data)});
  const go = (place, explicit = false) => window.PingoJobs.navigate(place, explicit);
  const input = $('#talkQuestion');
  const stateNames = {pending:'待回复', chatting:'站内聊天', closed:'对话已结束', accepted:'已同意约聊', written:'已文字回复', declined:'这次不方便', historical:'以前的联系'};
  let q = '', job = null, pending = null, generation = 0, accountRevision = 0;
  let buddies = [], contactRequests = [], entries = [], saved = [], signals = [], ownTopic = '', visiblePeople = [];
  let sharedKey = new URLSearchParams(location.search).get('ask');
  let inboxFilter = 'all', suggested = [], lastInboxPaint = '', inboxVersion = null, mineSequence = 0;

  function withAccount(hint, next, onCancel, surveyConsent) {
    if (me?.user) return next();
    pending = {next, onCancel};
    showLogin(hint, surveyConsent);
  }

  async function run(button, operation) {
    if (button?.disabled) return;
    if (button) button.disabled = true;
    try { return await operation(); }
    catch (error) {
      const status = !infoSheet.classList.contains('is-hidden') && $('#talkFormError');
      if (status) status.textContent = error.message; else showToast(error.message);
    } finally { if (button?.isConnected) button.disabled = false; }
  }

  function reset() {
    accountRevision++; suggested = []; lastInboxPaint = ''; inboxVersion = null; window.PingoPartners?.reset();
    pending = null; buddies = []; contactRequests = []; entries = []; saved = []; signals = []; ownTopic = ''; inboxFilter = 'all'; visiblePeople = [];
    $('#incomingCount').classList.add('is-hidden');
    $('#talkInbox').replaceChildren(); syncPublisher(); clearSearch();
  }

  function clearSearch() {
    if (sharedKey) {
      const url = new URL(location.href);
      if (url.searchParams.has('ask')) {
        url.searchParams.delete('ask');
        url.searchParams.set('view', 'community');
        history.replaceState(null, '', url);
      }
    }
    liveOnly = false; q = ''; job = null; input.value = ''; sharedKey = null; generation++;
    $('#sharedQuestion').replaceChildren(); $('#questionJob').replaceChildren();
    document.querySelectorAll('.plaza-resources details[open]').forEach(box => { box.open = false; });
  }

  async function loadMine() {
    if (!me?.user) return;
    const revision = accountRevision, seq = ++mineSequence;
    const [data, contactData, peopleData] = await Promise.all([api('/api/talk/mine'), request('contact-requests'), request('people')]);
    if (revision !== accountRevision || seq !== mineSequence) return;
    buddies = peopleData.people;
    contactRequests = contactData.requests;
    syncInterestButtons();
    entries = data.exchanges; saved = data.questions; signals = data.job_intents || []; ownTopic = data.topic; syncPublisher();
    const count = entries.reduce((sum,e) => sum + e.unread + Number(e.incoming && e.status === 'pending'), 0);
    const badge = $('#incomingCount');
    badge.textContent = count;
    badge.setAttribute('aria-label', count + ' 条新邀请或未读消息');
    badge.classList.toggle('is-hidden', !count);
  }

  function jobText(j) { return j ? j.company + ' · ' + j.title : ''; }

  function jobLink(j) {
    return j ? '<a class="talk-job-link" target="_blank" rel="noopener" href="/?job=' + encodeURIComponent(j.id) + '">' + esc(jobText(j)) + '</a>' : '';
  }

  function currentQuestion() { return input.value.trim() || q; }

  function restoreSharedQuestion(key) {
    generation++; sharedKey = key; q = ''; job = null; input.value = '';
    $('#sharedQuestion').replaceChildren(); $('#questionJob').replaceChildren();
  }

  const grid = $('#topicResults'), more = $('#plazaMore');
  const readingBoxes = [$('#jobSpotlight'), $('#notesSection')];
  let before = null, loadingPage = false, autoPage = true;
  let readingCache = new Map();
  const resize = window.ResizeObserver && new ResizeObserver(entries => sizeCards(entries.map(e => e.target)));

  function sizeCards(cards) {
    const gap = parseFloat(getComputedStyle(grid).columnGap);
    for (const card of cards) {
      if (card.offsetHeight) card.style.gridRowEnd = 'span ' + Math.ceil((card.offsetHeight + gap) / 2);
    }
  }
  function chips(tags) {
    return tags.length ? '<span class="plaza-tags">' + tags.map(t => '<span>' + esc(t) + '</span>').join('') + '</span>' : '';
  }
  function headline(p) { return p.topic || p.experience || p.tags.join('、'); }
  function plazaQuestion(p) {
    const typed = currentQuestion();
    if (typed && (typed.length > 16 || /[？?]|怎么|如何|哪|什么|是否|可以|能否|有没有/.test(typed))) return typed;
    if (!typed && me?.user?.looking_for) return me.user.looking_for;
    const tag = typed || p.tags[0];
    return tag ? '想请教你和“' + tag + '”有关的经历。你当时亲手做了哪一部分？' : '想请教你提到的这段经历。你当时亲手做了哪一部分？';
  }
  function byline(p) {
    return '<span class="plaza-byline">' + icon('circle-user-round') + '<span>' + esc(p.name) + '</span></span>';
  }
  let featured = null, archiveRows = [], archiveShown = 0, liveOnly = false;
  function relationship(kind,id) {
    return buddies.find(p => (p.kind === kind && p.target_id === Number(id)) ||
      (kind === 'archive' && p.archive_id === Number(id)));
  }
  function interestButton(kind,id,name,compact=false) {
    const selected=Boolean(relationship(kind,id)?.interested);
    return '<button type="button" class="interest-button' + (compact ? ' is-compact' : '') +
      '" data-interest-kind="' + kind + '" data-interest-id="' + Number(id) + '" data-interest-name="' + esc(name) +
      '" aria-pressed="' + selected + '" aria-label="' + (selected ? '取消对' : '标记') + esc(name) + (selected ? '的感兴趣标记' : '为感兴趣') + '">' +
      icon(selected ? 'bookmark-check' : 'bookmark') + '<span>' + (selected ? '已感兴趣' : '感兴趣') + '</span></button>';
  }
  function syncInterestButtons() {
    document.querySelectorAll('[data-interest-kind]').forEach(button => {
      const selected=Boolean(relationship(button.dataset.interestKind,button.dataset.interestId)?.interested);
      button.setAttribute('aria-pressed',String(selected));
      button.setAttribute('aria-label',(selected ? '取消对' : '标记') + button.dataset.interestName + (selected ? '的感兴趣标记' : '为感兴趣'));
      button.innerHTML=icon(selected ? 'bookmark-check' : 'bookmark') + '<span>' + (selected ? '已感兴趣' : '感兴趣') + '</span>';
    });
    icons();
  }
  document.addEventListener('click', event => {
    const button=event.target.closest('[data-interest-kind]');
    if (!button) return;
    event.preventDefault();event.stopPropagation();
    const kind=button.dataset.interestKind,id=Number(button.dataset.interestId);
    const desired=!relationship(kind,id)?.interested;
    const hadDetail=!infoSheet.classList.contains('is-hidden');
    const restore=() => {
      if (!hadDetail) return;
      const card=grid.querySelector(kind === 'archive' ? '[data-archive="' + id + '"]' : '[data-person="' + id + '"]');
      if (card) {card.click();return;}
      const person=relationship(kind,id);
      if (person?.profile) showArchivePerson(person.profile);
      else if (person?.kind==='member' && person.can_message) showPerson({...person,id:person.target_id});
    };
    withAccount('验证邮箱后，将这位搭子保存在“我的搭子”，以后可以继续联系。', () => run(button,async () => {
      await request('people/' + kind + '/' + id + '/interest','PUT',{interested:desired});
      await loadMine();
      if (!$('#talksView').classList.contains('is-hidden')) drawInbox();
      showToast(desired ? '已加入我的搭子' : '已取消感兴趣，已有对话和推荐仍保留');
    }),restore);
  });
  function detailInterest(kind,id,name) {
    $('#sheetTitle')?.insertAdjacentHTML('afterend',interestButton(kind,id,name));
    icons();
  }
  function addPersonTile(card,kind,id,name,own=false) {
    const tile=document.createElement('article');
    tile.className='plaza-tile';tile.dataset.personRank=card.dataset.personRank || '0';
    tile.append(card);
    if (!own) tile.insertAdjacentHTML('beforeend',interestButton(kind,id,name,true));
    grid.append(tile);
    if (resize) {grid.classList.add('is-flowing');sizeCards([tile]);resize.observe(tile);}
  }
  function identityCard(name, positions, fallback) {
    const first = positions?.[0], company = first?.company || '经历待补充';
    const initials = Array.from(name || '搭子').slice(0,2).join('');
    return '<span class="person-header"><span class="person-avatar" aria-hidden="true">' + esc(initials) +
      '</span><span class="person-name">' + esc(name) + '</span></span>' +
      '<strong class="person-company">' + esc(company) + '</strong>' +
      '<span class="person-role">' + esc(first ? [first.department, first.role].filter(Boolean).join(' · ') || '项目经历' : fallback || '尚未公开公司与岗位') + '</span>' +
      (positions?.length > 1 ? '<span class="person-previous">也做过 ' + esc(positions.slice(1).map(p => p.company + (p.role ? ' ' + p.role : '')).join('、')) + '</span>' : '');
  }
  function positionDetails(positions) {
    return (positions || []).map(p => '<section class="person-position"><h3>' + esc(p.company) + '</h3><p class="person-detail-role">' +
      esc([p.department,p.role].filter(Boolean).join(' · ')) + '</p>' + (p.body ? '<p>' + esc(p.body) + '</p>' : '') + '</section>').join('');
  }
  function rankCards() {
    const cards = [...grid.children];
    cards.sort((a,b) => Number(b.dataset.personRank || 0) - Number(a.dataset.personRank || 0));
    cards.forEach(c => grid.append(c));
  }
  const contactStatus = row => ({pending:'等待后台获取',provided:'已获取联系方式',unavailable:'暂未取得联系方式',cancelled:'已撤回'})[row.status];
  function showContactRequest(row) {
    openSheet('<div class="plaza-detail"><span class="match-kicker">联系进度</span><h2 id="sheetTitle">' + esc(row.name) +
      '</h2>' + positionDetails(row.positions) + '<p class="contact-progress" role="status">' + esc(contactStatus(row)) + '</p>' +
      (row.status === 'pending' ? '<p>申请已进入后台，等待人工获取。取得本人同意后会在这里提供联系方式。</p>' : '') +
      (row.contact ? '<section class="person-contact-result"><h3>' + esc(row.channel) + '</h3><p id="contactValue">' + esc(row.contact) +
        '</p><button type="button" class="talk-link" id="copyPersonContact">复制联系方式</button></section>' : '') +
      (row.reply ? '<h3>后台回复</h3><p>' + esc(row.reply) + '</p>' : '') +
      '<button type="button" id="refreshPersonContact" class="match-start">刷新进度</button>' +
      (row.status === 'pending' ? '<button type="button" id="cancelPersonContact" class="talk-link">撤回申请</button>' : '') + '</div>');
    const copy = $('#copyPersonContact');
    if (copy) copy.onclick = async () => { try {await navigator.clipboard.writeText(row.contact);showToast('已复制');} catch {showToast('请长按号码复制');} };
    $('#refreshPersonContact').onclick = e => run(e.currentTarget, async () => {
      await loadMine(); const current = contactRequests.find(r => r.id === row.id); if (current) showContactRequest(current);
    });
    const cancel = $('#cancelPersonContact');
    if (cancel) cancel.onclick = e => run(e.currentTarget, async () => {
      await request('contact-requests/' + row.id,'DELETE'); await loadMine();
      showContactRequest(contactRequests.find(r => r.id === row.id));
    });
  }
  function requestPersonContact(p, back) {
    const submit = async () => {
      const data = await request('archive/' + p.id + '/contact-request','POST',{
        message:'我对' + p.name + (p.positions?.[0]?.company ? '在' + p.positions[0].company : '') +
          '的经历感兴趣，希望获得本人同意后交流业务经验，线上聊或喝咖啡都可以。'});
      closeSheet(); await go('talks'); showContactRequest(data.request);
    };
    withAccount('验证邮箱后，为你向后台申请这位本人的联系方式。', submit, back);
  }
  function showArchivePerson(p) {
        openSheet('<div class="plaza-detail person-profile"><div class="person-profile-head"><span class="person-avatar" aria-hidden="true">' +
          esc(Array.from(p.name).slice(0,2).join('')) + '</span><div><span class="match-kicker">社群成员 · 经历自述</span><h2 id="sheetTitle">' +
          esc(p.name) + '</h2></div></div>' + positionDetails(p.positions) +
          (p.city ? '<p class="person-city">' + icon('map-pin') + esc(p.city) + '</p>' : '') +
          (p.highlights?.length ? '<section class="person-experience"><h3>这段经历能聊什么</h3><div class="person-experience-list">' +
            p.highlights.map(h => '<p>' + icon('check') + '<span>' + esc(h) + '</span></p>').join('') + '</div></section>' :
            p.offer ? '<h3>经历介绍</h3><p>' + esc(p.offer) + '</p>' : '') +
          (p.seek ? '<section class="person-exchange"><h3>TA 也想认识</h3><p>' + esc(p.seek) + '方向的人，欢迎交换各自做过的事。</p></section>' : '') +
          '<div class="person-contact-action"><p><strong>暂无联系方式</strong><span>可以发给后台人工获取，进度保存在“我的搭子”。</span></p>' +
          '<button id="archiveContact" class="match-start">请后台帮我获取</button></div>' +
          '<button type="button" class="talk-link" id="archiveFlag">纠错或申请撤下</button></div>');
        detailInterest('archive',p.id,p.name);
        $('#archiveContact').onclick = e => run(e.currentTarget, () => requestPersonContact(p, () => showArchivePerson(p)));
        $('#archiveFlag').onclick = () => {
          openSheet('<h2 id="sheetTitle">复核这张群友卡</h2><p>' + esc(p.offer || p.seek) + '</p><form id="archiveFlagForm">' +
            '<label>原因<select name="reason"><option>资料有误</option><option>希望撤下这张卡</option><option>包含隐私</option></select></label>' +
            '<label>说明（选填）<textarea name="note" rows="2" maxlength="300"></textarea></label>' +
            '<button class="match-start">提交给管理员</button></form>');
          const form = $('#archiveFlagForm');
          form.onsubmit = e => {
            e.preventDefault();
            const body = {reason:form.elements.reason.value, note:form.elements.note.value};
            const send = async () => {
              await request('archive/' + p.id + '/flag','POST',body);
              closeSheet(); showToast('已提交复核申请');
            };
            withAccount('验证邮箱后提交，申请内容仅管理员可见。', () => run(form.querySelector('button'),send), () => showArchivePerson(p));
          };
        };

  }
  function appendArchive(n, focus = false) {
    const start = archiveShown, batch = archiveRows.slice(start, start + n);
    for (const p of batch) {
      const card = document.createElement('button');
      card.type = 'button'; card.className = 'plaza-card plaza-archive'; card.dataset.archive = p.id;
      card.dataset.personRank = p.named_company ? 3 : p.positions?.some(position => position.company !== "公司未公开" && !position.company.includes("初创")) ? 2 : p.offer ? 1 : 0;
      card.setAttribute('aria-haspopup','dialog');
      card.innerHTML = '<span class="plaza-card-copy">' + identityCard(p.name, p.positions, p.offer ? '项目经历待补充' : '正在探索职业方向') +
        (p.offer ? '<span class="person-excerpt">' + esc(p.offer) + '</span>' : '') +
        '</span><span class="plaza-card-foot"><span class="plaza-byline">社群成员</span><span>查看经历</span></span>';
      card.onclick = () => showArchivePerson(p);
      addPersonTile(card,'archive',p.id,p.name);
      if (focus && archiveShown === start) card.focus({preventScroll:true});
      archiveShown++;
    }
    rankCards(); icons(); $('#archivePager').hidden = archiveShown >= archiveRows.length;
  }
  $('#archiveMore').onclick = () => appendArchive(8,true);
  function appendFeature(item) {
    if (!item) return;
    const card = document.createElement('button');
    card.type = 'button'; card.className = 'plaza-card plaza-project'; card.dataset.personRank = 4; card.setAttribute('aria-haspopup','dialog');
    card.innerHTML = '<span class="plaza-card-copy">' + identityCard(item.name,item.positions) +
      '<span class="person-excerpt">好友推荐、社交增长与群聊 AI</span>' + chips(item.tags.slice(0,3)) +
      '</span><span class="plaza-card-foot"><span class="plaza-byline">本人分享</span><span>认识一下</span></span>';
    card.onclick = () => {
      openSheet('<div class="plaza-detail"><span class="match-kicker">本人分享 · 任职经历自述</span><h2 id="sheetTitle">' +
        esc(item.name) + '</h2>' + positionDetails(item.positions) + chips(item.tags) +
        '<details class="person-other-projects"><summary>其他项目经历</summary>' + item.projects.filter(p => p.title !== 'Soul 群聊 AI 助手').map(p =>
          '<section class="project-note"><h3>' + esc(p.title) + '</h3><p>' + esc(p.body) + '</p></section>').join('') + '</details>' +
        (item.recipient_id ? '<button class="match-start" id="featuredAsk">私信约聊</button><p class="sheet-note">先打个招呼，再一起商量线上聊或喝咖啡。</p>' :
        '<p class="sheet-note">' + (item.own ? '这是你开放给大家阅读的个人经历。' : '暂无联系方式，可以发给后台人工获取。') +
          '</p>' + (item.own ? '' : '<button type="button" id="featuredContact" class="match-start">请后台帮我获取</button>')) + '</div>');
      if (!item.own) detailInterest(item.recipient_id ? 'member' : 'archive',item.recipient_id || 0,item.name);
      const contact = $('#featuredContact');
      if (contact) contact.onclick = () => requestPersonContact({id:0,name:item.name,positions:item.positions}, () => card.click());
      const ask = $('#featuredAsk');
      if (ask) ask.onclick = () => askPerson(item.recipient_id, item.name, '抖音社交产品与 Soul 群聊 AI 经历', '你好，看到你在抖音和 Soul 做过社交产品，我对这段经历很感兴趣。方便找个时间线上聊聊或约杯咖啡吗？', null, 'consult', null, true);
    };
    addPersonTile(card,item.recipient_id ? 'member' : 'archive',item.recipient_id || 0,item.name,item.own); icons();
  }
  function discussionTopics(topics) {
    const box = $('#communityTopics'), zone = $('#discussionChips');
    box.hidden = !topics?.length;
    box.open = false; zone.replaceChildren();
    for (const t of topics || []) {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'filter-chip';
      button.textContent = t.label + ' · ' + t.count; button.onclick = () => { searchFor(t.label); input.focus(); };
      zone.append(button);
    }
  }
  function appendPeople(people) {
    for (const p of people) {
      const card=document.createElement('button');
      card.type='button';card.className='plaza-card';card.dataset.person=p.id;
      card.dataset.personRank=p.positions?.length ? 3 : 1;card.setAttribute('aria-haspopup','dialog');
      const relevant=p.experience || p.topic;
      card.innerHTML='<span class="plaza-card-copy">' + identityCard(p.name,p.positions,p.tags.slice(0,2).join(' / ') || '经验交流') +
        (relevant ? '<span class="person-excerpt">' + esc(relevant) + '</span>' : '') + chips(p.tags.slice(0,2)) +
        '</span><span class="plaza-card-foot"><span class="plaza-byline">开放交流</span><span>认识一下</span></span>';
      addPersonTile(card,'member',p.id,p.name);
    }
    rankCards();icons();
  }
  function showPerson(p) {
    const scope = p.scope === 'public' ? '本人公开的话题' : '本人向站内成员开放';
    openSheet('<div class="plaza-detail"><span class="match-kicker">' + icon('message-circle') + scope + '</span>' +
      '<h2 id="sheetTitle">' + esc(p.name) + '</h2>' + positionDetails(p.positions) +
      (p.topic ? '<h3>我愿意聊</h3><p>' + esc(p.topic) + '</p>' : '') +
      (p.experience && p.experience !== p.topic ? '<h3>我做过的项目</h3><p>' + esc(p.experience) + '</p>' : '') +
      (p.tags.length ? '<h3>相关标签</h3>' + chips(p.tags) : '') +
      '<button type="button" id="plazaAsk" class="match-start">' + esc(contactLabel(p.id,'私信约聊')) + icon('message-circle') + '</button>' +
      '<button type="button" id="plazaReport" class="talk-link">举报这张卡</button></div>');
    icons();
    detailInterest('member',p.id,p.name);
    $('#plazaAsk').onclick = event => run(event.currentTarget, () =>
      askPerson(p.id, p.name, headline(p), currentQuestion() || '你好，看到你' + (p.positions?.length ? '在' + p.positions[0].company + '的经历' : '分享的经历') + '，我很感兴趣。方便找个时间线上聊聊或约杯咖啡吗？', job, 'consult', null, true));
    $('#plazaReport').onclick = () => withAccount('验证邮箱后可以举报这张经验卡。', () => openReport(p.id, p.name), () => showPerson(p));
  }

  function drawQuestionTools() {
    $('#questionTools').innerHTML = q ? '<div class="question-tools">' +
      '<button class="talk-link" data-command="keep">保存问题</button><button class="talk-link" data-command="share">请朋友回答</button>' +
      (!me?.user ? '<button class="talk-link" id="findMembers" data-command="members">查看向成员开放的经历</button>' : '') +
      '<button class="talk-link" data-command="clear">清除搜索</button></div>' : '';
  }
  function emptyHint() {
    if (liveOnly) return '这里仅列出已开放交流的成员。也可以用标签匹配，看看有没有人做过类似项目。';
    if (q) return '试试更短的词，比如“用户访谈”或“SQL”。';
    return ownTopic ? '你的经验卡已经公开，其他人可以在广场找到你。' : '做过一段项目？写一句你愿意聊的经历，就可以让别人找到你。';
  }
  function syncPublisher() {
    $('#offerLabel').textContent = ownTopic ? '管理我的经验卡' : '分享我的经验';
    if ($('#plazaEmptyHint')) $('#plazaEmptyHint').textContent = emptyHint();
  }
  function emptyFeed() {
    const title = q ? '暂时没有找到聊这个话题的人' : me?.user ? '暂时还没有其他搭子的经验卡' : '还没有人公开经验卡';
    return '<div class="plaza-empty">' + icon('messages-square') + '<div><strong>' + title + '</strong><p id="plazaEmptyHint">' + emptyHint() + '</p>' +
      (liveOnly ? '<button type="button" class="talk-link" data-command="match-now">去匹配搭子</button>' : '') +
      (!q && !me?.user ? '<button class="talk-link" id="findMembers" data-command="members">查看向成员开放的经历</button>' : '') + '</div></div>';
  }
  async function loadPage(append = false, manual = false) {
    if (loadingPage || (append && before == null)) return;
    const seq = generation;
    loadingPage = true;
    const feedback = $('#browseFeedback');
    if (!append) feedback.textContent = '正在读取经验卡…';
    grid.setAttribute('aria-busy','true'); more.disabled = true; more.textContent = '正在读取…';
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (job) params.set('job_id', job.id);
    if (append) params.set('before', before);
    try {
      const data = await request('plaza?' + params);
      if (seq !== generation) return;
      const seen = new Set(visiblePeople.map(p => p.id));
      if (!append) featured = liveOnly ? null : data.featured || null;
      const added = data.people.filter(p => !seen.has(p.id) && p.id !== featured?.recipient_id);
      visiblePeople.push(...added); appendPeople(added);
      if (!append) {
        appendFeature(featured);
        archiveRows = liveOnly ? [] : data.archive || []; archiveShown = 0; appendArchive(4);
        discussionTopics(data.discussion_topics);
      }
      before = data.next_before;
      feedback.innerHTML = visiblePeople.length || featured || archiveShown ? '<span class="sr-only">已显示 ' + (visiblePeople.length + Number(Boolean(featured)) + archiveShown) + ' 张经验卡</span>' : emptyFeed();
      if (manual && added.length) grid.querySelector('[data-person="' + Number(added[0].id) + '"]').focus();
    } catch {
      if (seq !== generation) return;
      if (append) { autoPage = false; feedback.textContent = '下一页暂时没有加载出来，已浏览的卡片还在。'; }
      else feedback.innerHTML = '经验卡暂时没有加载出来。 <button class="talk-link" data-command="reload">重新加载</button>';
    } finally {
      if (seq === generation) {
        loadingPage = false; grid.setAttribute('aria-busy','false');
        more.disabled = false; more.textContent = '查看更多搭子'; $('#plazaPager').hidden = before == null;
      }
    }
  }
  more.onclick = () => loadPage(true, true);
  // Append one page on scroll. Keep the rest user-initiated so the tools below stay reachable.
  if (window.IntersectionObserver) new IntersectionObserver(entries => {
    if (entries.some(e => e.isIntersecting) && autoPage && !loadingPage && before != null && !$('#communityGuest').classList.contains('is-hidden')) {
      autoPage = false; loadPage(true);
    }
  }).observe($('#plazaPager'));

  function readingData(term) {
    if (!readingCache.has(term)) {
      const cache = readingCache;
      cache.set(term, request('reading?' + new URLSearchParams(term ? {q:term} : {}))
        .catch(error => { cache.delete(term); throw error; }));
    }
    return readingCache.get(term);
  }
  async function loadReading(box) {
    if (!box.open || box.dataset.loaded) return;
    const id = generation, isNotes = box.id === 'notesSection';
    const target = isNotes ? $('#publicNotes') : $('#spotlightJobs');
    box.dataset.loaded = 'loading'; target.textContent = '正在读取…';
    try {
      const {notes,jobs} = await readingData(isNotes ? q : '');
      if (id !== generation) return;
      if (isNotes) target.innerHTML = notes.map(n =>
        '<details class="public-note"><summary><span><small>' + esc(n.company) + ' · ' + n.year + ' 年</small><strong>' +
        esc(n.role_title) + '</strong><span class="note-preview">' + esc(n.body.slice(0,68)) + (n.body.length > 68 ? '…' : '') +
        '</span></span>' + icon('chevron-down') + '</summary><div class="note-body"><p>' + esc(n.body) +
        '</p><small>匿名本人自述 · 任职未经核验</small><button class="talk-link" data-report-note="' + Number(n.id) + '">举报这条经历</button></div></details>').join('') ||
        (q ? '没有找到相关的岗位自述。' : '暂时没有已公开的岗位自述。');
      else target.innerHTML = jobs.map(j => '<a class="spotlight-job" href="/?job=' + encodeURIComponent(j.id) + '"><span><small>' +
        esc(j.company) + ' · ' + esc(({intern:'实习',campus:'应届校招',experienced:'社招'})[j.kind] || '其他') + ' · ' + esc(j.category) + '</small><strong>' +
        esc(j.title) + '</strong></span>' + icon('chevron-right') + '</a>').join('') || '暂时没有可展示的公开岗位。';
      box.dataset.loaded = 'ready'; icons();
    } catch {
      if (id !== generation) return;
      delete box.dataset.loaded;
      target.innerHTML = '暂时未能读取。 <button class="talk-link" data-command="reading">重试</button>';
    }
  }
  readingBoxes.forEach(box => box.addEventListener('toggle', () => loadReading(box)));

  async function home() {
    generation++; before = null; autoPage = true; loadingPage = false; readingCache = new Map();
    resize?.disconnect(); featured = null; archiveRows = []; archiveShown = 0; $('#archivePager').hidden = true; discussionTopics([]); visiblePeople = []; grid.replaceChildren(); $('#plazaPager').hidden = true;
    $('#matchPrompt').textContent = me?.user?.profile_complete ? matchIntentSummary(me.user) : '看看 TA 在哪实习、做过什么，感兴趣就约聊。';
    $('#questionJob').innerHTML = jobLink(job);
    $('#topicTitle').textContent = q ? '找到这些搭子' : '认识做过这些业务的人';
    if (sharedKey) renderShared(sharedKey); else $('#sharedQuestion').replaceChildren();
    drawQuestionTools();
    readingBoxes.forEach(box => { delete box.dataset.loaded; loadReading(box); });
    await loadPage();
  }
  function searchFor(value, onlyLive = false) {
    liveOnly = onlyLive;
    q = value.trim(); input.value = q;
    home();
  }

  function connection(id) {
    return entries.find(e => e.peer_id === id && ['chatting','accepted'].includes(e.status)) ||
      entries.find(e => e.peer_id === id && e.status === 'pending');
  }
  function contactLabel(id, first = '发起一对一交流') {
    const e = connection(id);
    return !e ? first : e.status !== 'pending' ? '继续聊天' : e.incoming ? '回应邀请' : '查看已发邀请';
  }
  function startMatch(match) {
    const p = match.person;
    if (match.direction !== 'offer') {
      const topic = (match.shared_tags || []).slice(0, 3).join('、');
      const opener = me?.user?.looking_for || (topic ? '想请教你做过的' + topic + '项目。' : '想请教你做过的项目。') + '你当时主要负责哪一部分？';
      return askPerson(p.id, p.name, match.can_share, opener);
    }
    const draft = '看到你想了解“' + match.wants.slice(0,130) + '”。我做过相关项目，可以聊聊我的做法。';
    return askPerson(p.id, p.name, match.wants, draft, null, 'offer');
  }
  async function askPerson(id, name, topic, draft, sourceJob = null, purpose = 'consult', back = null, coffee = false) {
    if (me?.user) {
      try { await loadMine(); } catch (error) { showToast(error.message); return; }
      const e = connection(id);
      if (e) {
        closeSheet(); await go('talks');
        await window.PingoPartners.open(e, sourceJob && e.status !== 'pending' && (e.job?.id !== sourceJob.id || e.purpose !== purpose) ? draft : '');
        return;
      }
    }
    const value = draft ?? (me?.user?.looking_for || '');
    openSheet('<h2 id="sheetTitle">' + (purpose === 'prepare' ? '约' + esc(name) + '一起准备' : purpose === 'offer' ? '向' + esc(name) + '分享经验' : coffee ? '和' + esc(name) + '约聊' : '向' + esc(name) + '请教') + '</h2>' +
      (topic ? '<p class="talk-context">交流依据 · ' + esc(topic) + '</p>' : '') +
      (sourceJob ? '<p>' + esc(jobText(sourceJob)) + '</p>' : '') +
      '<form id="composeInvite"><label for="inviteQuestion">' + (purpose === 'prepare' ? '你想一起准备什么？' : purpose === 'offer' ? '你愿意聊哪段经验？' : coffee ? '先打个招呼' : '你最想问什么？') + '</label><textarea id="inviteQuestion" rows="2" minlength="2" maxlength="600" required placeholder="想问问你，当时是怎么做的？">' + esc(value) +
      '</textarea><p class="sheet-note">对方可以同意站内聊天、仅回复一次或婉拒。邮箱不会公开。</p><p id="talkFormError" role="alert"></p><button class="primary-button">' + (purpose === 'prepare' ? '发送一起准备邀请' : purpose === 'offer' ? '发送分享邀请' : coffee ? '发送约聊邀请' : '发送请教邀请') + ' ' + icon('arrow-right') + '</button></form>' +
      (back ? '<button type="button" id="backToJob" class="talk-link">返回岗位里的搭子</button>' : ''));
    if (back) $('#backToJob').onclick = () => { closeSheet(); back(); };
    icons();
    $('#composeInvite').onsubmit = event => {
      event.preventDefault();
      const question = $('#inviteQuestion').value.trim();
      const payload = {recipient_id:id, question, job_id:sourceJob?.id || null, purpose, allow_email:false};
      const reopen = () => askPerson(id, name, topic, question, sourceJob, purpose, back, coffee);
      const send = async () => {
        try {
          await request('invites', 'POST', payload);
          closeSheet(); await go('talks'); showToast('邀请已放入对方的站内收件箱');
        } catch (error) {
          if (infoSheet.classList.contains('is-hidden')) reopen();
          $('#talkFormError').textContent = error.message;
        }
      };
      run(event.submitter, () => withAccount(purpose === 'consult' ? '验证邮箱后发出这个问题，并在“我的搭子”接收回复。' : '验证邮箱后发送邀请，在“我的搭子”接收回复。', send, reopen));
    };
  }

  function recommendations() {
    return go('matches', true);
  }

  async function editTopic(draft = null, replacing = false) {
    if (me?.user) await loadMine();
    const wasGuest = !me?.user;
    const profileDraft = me?.user?.experience || (me?.user?.tags?.length ? '可以聊' + me.user.tags.join('、') : '');
    const initial = draft ?? (ownTopic || profileDraft.slice(0,120));
    openSheet('<h2 id="sheetTitle">我愿意分享</h2><form id="topicEditor"><label for="offerText">你在哪家公司、哪个业务做过什么？</label>' +
      '<textarea rows="2" id="offerText" minlength="2" maxlength="120" required placeholder="例如，在百度做过产品运营，参与用户反馈整理和需求排期。">' + esc(initial) +
      '</textarea><p class="sheet-note">' + (replacing ? '这个账号已有公开话题，保存后会替换原话题。' : '游客只会看到这句话、相关标签和化名。你可以随时收起公开话题，成员可见的资料沿用原设置。') +
      '</p><p id="talkFormError" role="alert"></p><button class="primary-button">' +
      (ownTopic ? '保存公开话题' : '公开话题并接收提问') + '</button></form>' +
      (ownTopic ? '<button id="stopTopic" class="talk-link">收起话题</button>' : ''));
    const persist = async (publish, text) => {
      if (publish && wasGuest) {
        await loadMine();
        if (ownTopic && ownTopic !== text) { await editTopic(text, true); return; }
      }
      await request('topic','PUT',{topic:text,publish});
      ownTopic = publish ? text : ''; syncPublisher(); closeSheet();
      if (!$('#talksView').classList.contains('is-hidden')) await inbox();
      else if (!$('#communityGuest').classList.contains('is-hidden')) await home();
      else await go('community');
      showToast(publish ? '经验卡已发布到搭子广场' : '公开经验卡已收起');
    };
    $('#topicEditor').onsubmit = event => {
      event.preventDefault();
      const text = $('#offerText').value.trim();
      run(event.submitter, () => withAccount('验证邮箱后公开这个话题，并在站内接收问题。', () => persist(true, text), () => editTopic(text)));
    };
    if ($('#stopTopic')) $('#stopTopic').onclick = event => run(event.currentTarget, () => persist(false, ''));
  }

  function shareDialog(key) {
    const link = new URL('/', location.origin);
    link.searchParams.set('ask', key);
    openSheet('<h2 id="sheetTitle">请朋友回答</h2><p>持有链接的人能看到这个问题和相关岗位，回答会回到你的“我的搭子”。删除保存的问题后，链接失效。</p>' +
      '<label for="shareUrl">问题链接</label><input id="shareUrl" readonly value="' + esc(link.href) + '"><button id="copyQuestionLink" class="primary-button">复制问题链接</button>');
    $('#copyQuestionLink').onclick = async () => {
      try { await navigator.clipboard.writeText(link.href); showToast('问题链接已复制'); }
      catch { $('#shareUrl').focus(); $('#shareUrl').select(); showToast('可复制已选中的链接'); }
    };
  }

  async function saveQuestion(text, source, share) {
    if (!text || text.trim().length < 2) { input.focus(); showToast('先写下想问的问题'); return; }
    await withAccount(share ? '登录后生成问题链接，朋友可以直接回答。' : '登录后把问题保存到“我的搭子”。', async () => {
      const record = await request('questions','POST',{question:text,job_id:source?.id || null});
      if (share) shareDialog((await request('questions/' + record.id + '/share','POST')).key);
      else { await go('talks'); showToast('问题已保存'); }
    });
  }

  async function renderShared(key) {
    const container = $('#sharedQuestion');
    try {
      const data = await api('/api/talk/shared/' + encodeURIComponent(key));
      if (key !== sharedKey) return;
      container.innerHTML = '<article class="shared-card"><small>朋友想请教</small><h2>' + esc(data.question) + '</h2><p>' + esc(jobText(data.job)) +
        '</p><button class="talk-primary" id="answerFriend">回答这个问题</button></article>';
      $('#answerFriend').onclick = () => writtenReply(data.question, answer =>
        request('shared/' + encodeURIComponent(key) + '/answer','POST',{answer}));
    } catch (error) { if (key === sharedKey) container.textContent = error.message; }
  }

  function writtenReply(question, send, draft = '') {
    openSheet('<h2 id="sheetTitle">文字回复</h2><p>' + esc(question) + '</p><form id="replyForm"><label for="writtenAnswer">你的经验</label>' +
      '<textarea rows="3" id="writtenAnswer" required minlength="2" maxlength="1600">' + esc(draft) + '</textarea><p class="sheet-note">只有你和提问者可见。</p><p id="talkFormError" role="alert"></p><button class="primary-button">发送回复</button></form>');
    $('#replyForm').onsubmit = event => {
      event.preventDefault();
      const answer = $('#writtenAnswer').value.trim();
      const finish = async () => { await send(answer); closeSheet(); await go('talks'); };
      run(event.submitter, () => withAccount('验证邮箱后，把这段回复发给提问者。', finish, () => writtenReply(question, send, answer)));
    };
  }

  function statusText(e) {
    if (e.completed) return '我已聊过';
    if (e.status === 'historical') return e.mail_state === 'sent' ? '以前的联系 · 邮件已发送' : '以前的联系 · 邮件未发出';
    return stateNames[e.status];
  }

  function noteDialog(e) {
    openSheet('<h2 id="sheetTitle">聊后的下一步</h2><p>' + esc(e.question) +
      '</p><form id="noteForm"><label for="nextStep">记给自己</label><textarea id="nextStep" rows="2" maxlength="500" placeholder="比如，把留存分析整理成需求优先级案例。">' +
      esc(e.next_step) + '</textarea><label class="remember-row"><input type="checkbox" id="talkDone" ' + (e.completed ? 'checked' : '') +
      '>我已经聊过了</label><p class="sheet-note">这份记录只有你自己可见。</p><p id="talkFormError" role="alert"></p><button class="primary-button">保存记录</button></form>');
    $('#noteForm').onsubmit = event => {
      event.preventDefault();
      run(event.submitter, async () => {
        await request('invites/' + e.id + '/note','PUT',{next_step:$('#nextStep').value.trim(),completed:$('#talkDone').checked});
        closeSheet(); await inbox(); showToast('记录已保存');
      });
    };
  }

  function buddyThread(p) {
    return entries.find(e => (p.exchange_ids || []).includes(e.id) && (e.unread || e.incoming && e.status==='pending')) ||
      entries.find(e => e.id===p.exchange_id);
  }
  function openBuddy(p) {
    if (!p) return;
    const thread=buddyThread(p);
    if (thread) return run(null,()=>window.PingoPartners.open(thread));
    const contact=contactRequests.find(r=>r.id===p.request_id);
    if (contact) return showContactRequest(contact);
    const match=suggested.find(m=>p.kind==='member' && m.person.id===p.target_id);
    if (match && p.available) return startMatch(match);
    if (!p.available) {
      openSheet('<h2 id="sheetTitle">' + esc(p.name) + '</h2><p>对方已收起资料，暂时不能发起新的邀请。已有记录仍保留在你的列表中。</p>');
      detailInterest(p.kind,p.target_id,p.name);return;
    }
    if (p.kind==='member' && p.can_message) {
      const draft='你好，看到你' + (p.positions?.[0]?.company ? '在' + p.positions[0].company + '的经历' : '分享的经历') +
        '，我很感兴趣。方便找个时间线上聊聊或约杯咖啡吗？';
      return askPerson(p.target_id,p.name,p.experience || p.topic,draft,null,'consult',null,true);
    }
    if (p.profile) return showArchivePerson(p.profile);
    openSheet('<div class="plaza-detail"><h2 id="sheetTitle">' + esc(p.name) + '</h2>' + positionDetails(p.positions) +
      '<p>' + esc(p.experience) + '</p><p class="sheet-note">暂无联系方式，可以发给后台人工获取。</p>' +
      '<button id="buddyContact" class="match-start">请后台帮我获取</button></div>');
    detailInterest(p.kind,p.target_id,p.name);
    $('#buddyContact').onclick=()=>requestPersonContact({id:p.archive_id ?? p.target_id,name:p.name,positions:p.positions},()=>openBuddy(p));
  }

  function drawInbox() {
    const previous = $('#talkInbox').contains(document.activeElement) ? document.activeElement?.dataset : null;
    const chips = [['all','全部'],['interest','感兴趣'],['recommended','系统推荐'],['new','待回应与未读'],['chat','聊天中']].map(([key,label]) =>
      '<button class="filter-chip" aria-pressed="' + (key === inboxFilter) + '" data-inbox-filter="' + key + '">' + label + '</button>').join('');
    const drafts = saved.map(s => '<article class="saved-question" data-draft="' + s.id + '"><h3>' + esc(s.question) + '</h3>' +
      (s.job ? '<p>' + jobLink(s.job) + '</p>' : '') +
      '<div class="question-tools"><button class="talk-link" data-action="search">继续找人</button><button class="talk-link" data-action="share">请朋友回答</button><button class="talk-link" data-action="remove">删除问题</button></div></article>').join('');
    const empty = me?.user ? entries.length ? '这个分类暂时没有消息。' : '还没有邀请。找到想聊的人后，在推荐卡上发出第一个问题。' : '登录后可以查看自己的邀请和对话。也可以先按经历找人。';
    const labels={interest:'我感兴趣',recommendation:'系统推荐',chat:'已发起交流',contact:'人工联系'};
    const people=buddies.filter(p => inboxFilter === 'all' ||
      (inboxFilter === 'interest' ? p.interested : inboxFilter === 'recommended' ? p.sources.includes('recommendation') :
       inboxFilter === 'chat' ? entries.some(e => (p.exchange_ids || []).includes(e.id) && ['chatting','accepted'].includes(e.status)) :
       entries.some(e => (p.exchange_ids || []).includes(e.id) && (e.unread || e.incoming && e.status==='pending'))));
    const cells=people.map(p => {
      const thread=buddyThread(p),contact=contactRequests.find(r => r.id===p.request_id);
      let cell;
      if (thread) {
        cell=window.PingoPartners.cell(thread,statusText(thread)).replace('<button ', '<button data-buddy-key="' + esc(p.key) + '" ')
          .replace('</strong>','</strong><small class="buddy-origin">' + p.sources.map(s=>labels[s]).join(' · ') + '</small>');
      } else {
        const match=suggested.find(m=>m.person.id===p.target_id && p.kind==='member');
        const status=contact ? contactStatus(contact) : !p.available ? '资料已收起' : p.sources.includes('recommendation') ? '已推荐，尚未联系' : '已收藏，尚未联系';
        cell='<button type="button" class="partner-row" data-buddy-key="' + esc(p.key) + '"' +
          (contact ? ' data-person-contact="' + contact.id + '"' : match ? ' data-suggest="' + p.target_id + '"' : '') +
          '><span class="peer-mark">' + icon('user-round') + '</span><span class="peer-copy"><strong>' + esc(p.name) +
          '</strong><span class="peer-preview">' + esc(p.positions.map(v=>[v.company,v.department,v.role].filter(Boolean).join(' ')).join('、') || p.experience || p.tags.join('、')) +
          '</span><small>' + esc(p.sources.map(s=>labels[s]).join(' · ') + ' · ' + status) + '</small></span>' + icon('chevron-right') + '</button>';
      }
      const older=(p.exchange_ids || []).filter(id=>id!==thread?.id).map(id=>entries.find(e=>e.id===id)).filter(Boolean);
      const history=older.length ? '<details class="older-threads"><summary>之前的交流（' + older.length + '）</summary>' +
        older.map(e=>window.PingoPartners.cell(e,statusText(e))).join('') + '</details>' : '';
      return '<article class="buddy-list-item">' + cell + interestButton(p.kind,p.target_id,p.name,true) + history + '</article>';
    }).join('');
    const html = (buddies.length ? '<div class="inbox-filters">' + chips + '</div>' : '') +
      (cells ? '<section class="suggested-partners buddy-people" aria-label="我的搭子列表">' + cells + '</section>' :
       '<div class="partners-empty"><strong>' + (buddies.length ? '这个分类暂时没有搭子' : '感兴趣的人，都留在这里') +
        '</strong><p>' + (buddies.length ? '可以切换分类查看其他人。' : empty) + '</p><button type="button" id="firstAsk" class="talk-link">去匹配搭子 →</button></div>') +
      (signals.length ? '<details class="saved-questions"><summary>我开放的岗位匹配意向（' + signals.length + '）</summary>' +
        signals.map(s => '<a class="signal-link" href="/?' + esc(new URLSearchParams({job:s.job_id, people:s.purpose}).toString()) +
          '"><small>' + (s.purpose === 'prepare' ? '一起准备' : '我愿分享') + '</small><span>' + esc(s.title) +
          '</span>' + icon('chevron-right') + '</a>').join('') + '</details>' : '') +
      (drafts ? '<details class="saved-questions"><summary>我保存的问题（' + saved.length + '）</summary>' + drafts + '</details>' : '');
    if (html === lastInboxPaint && $('#talkInbox').childElementCount) return;
    lastInboxPaint = html;
    $('#talkInbox').innerHTML = html; icons();
    if (previous?.thread) $('#talkInbox [data-thread="' + previous.thread + '"]')?.focus({preventScroll:true});
    if (previous?.inboxFilter) $('#talkInbox [data-inbox-filter="' + previous.inboxFilter + '"]')?.focus({preventScroll:true});
  }

  async function inbox() {
    if (!me?.user) { drawInbox(); return; }
    const rev = accountRevision;
    try {
      const data = me.user.profile_complete ? await api('/api/matches') : {matches:[]};
      await loadMine();
      if (!me?.user || rev !== accountRevision) return;
      suggested = data.matches; drawInbox();
    } catch (error) { lastInboxPaint = ''; $('#talkInbox').innerHTML = '<p class="talk-empty">' + esc(error.message) + ' <button class="talk-link" id="retryInbox">重新加载</button></p>'; }
  }

  let checking = false;
  async function refreshActivity() {
    if (document.hidden || !me?.user || checking || $('#chatDialog').open) return;
    checking = true;
    try {
      const rev = accountRevision, v = JSON.stringify(await api('/api/talk/activity'));
      if (rev === accountRevision && v !== inboxVersion) {
        await loadMine(); inboxVersion = v;
        if (!$('#talksView').classList.contains('is-hidden')) drawInbox();
      }
    } catch (_) { /* The next visible poll retries. */ } finally { checking = false; }
  }
  setInterval(refreshActivity, 9000);
  window.addEventListener('focus', refreshActivity);
  document.addEventListener('visibilitychange', refreshActivity);

  $('#talkInbox').onclick = event => {
    const b = event.target.closest('button');
    if (!b) return;
    if (b.id === 'firstAsk') return recommendations();
    if (b.id === 'retryInbox') return inbox();
    if (b.dataset.buddyKey) return openBuddy(buddies.find(p => p.key===b.dataset.buddyKey));
    if (b.dataset.personContact) return showContactRequest(contactRequests.find(r => r.id === Number(b.dataset.personContact)));
    if (b.dataset.thread) return run(null, () => window.PingoPartners.open(entries.find(e => e.id === Number(b.dataset.thread))));
    if (b.dataset.suggest) {
      const m = suggested.find(x => x.person.id === Number(b.dataset.suggest));
      if (m) return startMatch(m);
    }
    if (b.dataset.inboxFilter) { inboxFilter = b.dataset.inboxFilter; drawInbox(); return; }
    const box = b.closest('[data-exchange],[data-draft]');
    if (!box) return;
    const action = b.dataset.action;
    run(b, async () => {
      if (box.dataset.draft) {
        const item = saved.find(row => row.id === Number(box.dataset.draft));
        if (action === 'search') { q = item.question; input.value = q; job = item.job; await go('community'); }
        if (action === 'share') shareDialog((await request('questions/' + item.id + '/share','POST')).key);
        if (action === 'remove' && window.confirm('删除这个问题？已分享的链接也会失效。')) {
          await request('questions/' + item.id,'DELETE'); await inbox();
        }
        return;
      }
    });
  };

  $('#findPeopleForm').onsubmit = event => { event.preventDefault(); searchFor(input.value); };
  input.addEventListener('input', () => { if (!input.value && q) searchFor(''); });
  $('#communityGuest').addEventListener('click', event => {
    const b = event.target.closest('button');
    if (!b) return;
    if (b.hasAttribute('data-use-guide')) {
      searchFor(b.closest('details').querySelector('blockquote').textContent);
      $('#guidesSection').open = false; $('#topicTitle').focus();
    }
    if (b.dataset.command === 'members') withAccount('验证邮箱后查看仅向成员开放的经历。', home);
    if (b.dataset.command === 'reload') home();
    if (b.dataset.command === 'match-now') recommendations();
    if (b.dataset.command === 'reading') loadReading(b.closest('.plaza-disclosure'));
    if (b.dataset.command === 'clear') { clearSearch(); home(); input.focus(); }
    if (b.dataset.command === 'keep' || b.dataset.command === 'share') run(b, () => saveQuestion(q, job, b.dataset.command === 'share'));
    if (b.dataset.person) {
      const p = visiblePeople.find(row => row.id === Number(b.dataset.person));
      if (p) showPerson(p);
    }
    if (b.dataset.reportNote) reportNote(Number(b.dataset.reportNote));
  });

  function reportNote(id, reason = '包含隐私或机密') {
    openSheet('<h2 id="sheetTitle">举报这条经历</h2><form id="noteReport"><label for="noteReason">举报原因</label>' +
      '<select id="noteReason"><option>包含隐私或机密</option><option>疑似虚假经历</option><option>攻击或广告</option><option>其他问题</option></select>' +
      '<p id="talkFormError" role="alert"></p><button class="primary-button">提交举报</button></form>');
    $('#noteReason').value = reason;
    $('#noteReport').onsubmit = event => {
      event.preventDefault();
      const value = $('#noteReason').value;
      const send = async () => {
        await api('/api/job-experiences/' + id + '/report', {method:'POST', body:JSON.stringify({reason:value})});
        closeSheet(); showToast('举报已提交，待人工复核。');
      };
      run(event.submitter, () => withAccount('验证邮箱后提交这条举报。', send, () => reportNote(id, value)));
    };
  }

  for (const id of ['#offerTopic','#manageTopic']) {
    $(id).onclick = event => run(event.currentTarget, () => editTopic());
  }

  window.PingoTalk = {
    interestButton, syncInterestButtons,
    hasPending: () => Boolean(pending), withAccount, home, inbox, clearSearch, restoreSharedQuestion, currentQuestion, askPerson, contactLabel, startMatch, recommendations, publishExperience: button => run(button, () => editTopic()), writtenReply, noteDialog, loadMine, reset,
    shareFromProfile: () => {
      const question = me?.user?.looking_for;
      if (question) run(null, () => saveQuestion(question, null, true));
      else { go('community'); input.focus(); }
    },
    cancelLogin: () => { const action = pending; pending = null; action?.onCancel?.(); },
    afterLogin: async () => {
      const action = pending; pending = null;
      const inInbox = !$('#talksView').classList.contains('is-hidden');
      if (action || !inInbox) {
        try { await loadMine(); if (inInbox) drawInbox(); if (!resultsView.classList.contains('is-hidden')) renderMatches(); }
        catch (error) { showToast(error.message); }
      }
      if (action) await run(null, async () => {
        try { await action.next(); }
        catch (error) {
          if (action.onCancel && infoSheet.classList.contains('is-hidden')) await action.onCancel();
          throw error;
        }
      });
    }
  };
})();
