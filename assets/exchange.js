/* Public topics, one-to-one invitations and each participant's private follow-up. */
(() => {
  const $ = selector => document.querySelector(selector);
  const esc = escapeHtml;
  const icon = name => '<i data-lucide="' + name + '" aria-hidden="true"></i>';
  const icons = () => window.lucide?.createIcons();
  const request = (path, method, data) => api('/api/talk/' + path, {method, body: data === undefined ? undefined : JSON.stringify(data)});
  const go = place => window.PingoJobs.navigate(place);
  const input = $('#talkQuestion');
  const guides = [...document.querySelectorAll('.guide-card')];
  let feed = 'all', notes = [], jobs = [], loading = false, failed = [];
  const stateNames = {pending:'待回复', accepted:'已同意约聊', written:'已文字回复', declined:'这次不方便', historical:'以前的联系'};
  let q = '', job = null, pending = null, generation = 0, accountRevision = 0;
  let entries = [], saved = [], ownTopic = '', visiblePeople = [];
  let sharedKey = new URLSearchParams(location.search).get('ask');
  let inboxFilter = 'all';

  function withAccount(hint, next, onCancel) {
    if (me?.user) return next();
    pending = {next, onCancel};
    showLogin(hint);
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
    accountRevision++;
    pending = null; entries = []; saved = []; ownTopic = ''; inboxFilter = 'all'; visiblePeople = [];
    $('#incomingCount').classList.add('is-hidden');
    $('#talkInbox').replaceChildren(); clearSearch();
  }

  function clearSearch() {
    if (sharedKey) {
      const url = new URL(location.href);
      url.searchParams.delete('ask');
      history.replaceState(null, '', url);
    }
    q = ''; job = null; input.value = ''; feed = 'all'; sharedKey = null; generation++;
    $('#sharedQuestion').replaceChildren(); $('#questionJob').replaceChildren();
  }

  async function loadMine() {
    if (!me?.user) return;
    const revision = accountRevision;
    const data = await api('/api/talk/mine');
    if (revision !== accountRevision) return;
    entries = data.exchanges; saved = data.questions; ownTopic = data.topic;
    const count = entries.filter(e => e.incoming && e.status === 'pending').length;
    const badge = $('#incomingCount');
    badge.textContent = count;
    badge.setAttribute('aria-label', count + ' 个待回复邀请');
    badge.classList.toggle('is-hidden', !count);
  }

  function jobText(j) { return j ? j.company + ' · ' + j.title : ''; }

  function jobLink(j) {
    return j ? '<a class="talk-job-link" target="_blank" rel="noopener" href="/?job=' + encodeURIComponent(j.id) + '">' + esc(jobText(j)) + '</a>' : '';
  }

  function currentQuestion() { return input.value.trim() || q; }

  async function fromJob(j) {
    job = j; sharedKey = null; feed = 'all';
    q = '想了解' + j.title + '的工作日常，入职前最该问清什么？';
    input.value = q;
    await go('community');
  }

  function showSection(selector, visible) {
    $(selector).classList.toggle('is-hidden', !visible);
  }

  function drawFeed() {
    const term = q.toLowerCase();
    const show = type => feed === 'all' || feed === type;
    const relevantGuides = guides.filter(card => !term || card.textContent.toLowerCase().includes(term) ||
      card.dataset.keywords.toLowerCase().split(' ').some(word => term.includes(word)));
    for (const card of guides) card.classList.toggle('is-hidden', !relevantGuides.includes(card));
    for (const b of $('#browseFilters').querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.feed === feed));
    showSection('#guidesSection', show('guides') && relevantGuides.length);
    showSection('#peopleSection', show('people') && visiblePeople.length);
    showSection('#notesSection', show('notes') && notes.length);
    showSection('#jobSpotlight', feed === 'all' && !q && jobs.length);

    const total = (show('people') ? visiblePeople.length : 0) + (show('notes') ? notes.length : 0) +
      (show('guides') ? relevantGuides.length : 0);
    const relevantFailures = failed.filter(type => show(type));
    let feedback = '';
    if (relevantFailures.length) feedback = '部分公开内容暂时没有加载出来。 <button class="talk-link" data-command="reload">重试</button>';
    else if (loading && !total) feedback = '正在查找…';
    else if (!total) feedback = q ? '没有找到相关内容。可以换个关键词，或保留这个问题。' :
      feed === 'notes' ? '暂时没有已公开的岗位自述。' : '暂时没有开放的话题。';
    if (!loading && !total && !relevantFailures.length && feed !== 'guides') feedback += ' <button class="talk-link" data-command="guides">浏览提问指南</button>';
    $('#browseFeedback').innerHTML = feedback;
    $('#questionTools').innerHTML = q ? '<div class="question-tools">' +
      '<button class="talk-link" data-command="keep">保存问题</button><button class="talk-link" data-command="share">请朋友回答</button>' +
      (!me?.user && show('people') ? '<button class="talk-link" id="findMembers" data-command="members">查找仅向成员开放的经历</button>' : '') +
      '<button class="talk-link" data-command="clear">清除搜索</button></div>' : '';
  }

  function drawReading() {
    $('#topicResults').innerHTML = '<div class="topic-grid">' + visiblePeople.map(p =>
      '<button type="button" class="topic-open" data-person="' + p.id + '" aria-haspopup="dialog"><span><small>' +
      esc(p.source) + '</small><strong>' + esc(p.topic) + '</strong></span>' + icon('message-circle') + '</button>').join('') + '</div>';
    $('#publicNotes').innerHTML = notes.map(n =>
      '<details class="public-note"><summary><span><small>' + esc(n.company) + ' · ' + n.year + ' 年</small><strong>' +
      esc(n.role_title) + '</strong><span class="note-preview">' + esc(n.body.slice(0, 68)) + (n.body.length > 68 ? '…' : '') +
      '</span></span>' + icon('chevron-down') + '</summary><div class="note-body"><p>' + esc(n.body) +
      '</p><small>匿名本人自述 · 任职未经核验</small><button class="talk-link" data-report-note="' + n.id + '">举报这条经历</button></div></details>').join('');
    $('#spotlightJobs').innerHTML = jobs.map(j => '<a class="spotlight-job" href="/?job=' + encodeURIComponent(j.id) + '"><span><small>' +
      esc(j.company) + ' · ' + esc(({intern:'实习',campus:'应届校招',experienced:'社招'})[j.kind] || '其他') + ' · ' + esc(j.category) + '</small><strong>' + esc(j.title) + '</strong></span>' + icon('chevron-right') + '</a>').join('');
    icons(); drawFeed();
  }

  async function home() {
    const id = ++generation;
    $('#questionJob').innerHTML = jobLink(job);
    $('#topicTitle').textContent = q ? '能聊这个问题的人' : '开放话题';
    if (sharedKey) renderShared(sharedKey); else $('#sharedQuestion').replaceChildren();
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (job) params.set('job_id', job.id);
    loading = true; failed = []; visiblePeople = []; notes = []; jobs = []; drawFeed();
    const [topicData, memberData, reading] = await Promise.allSettled([
      api('/api/talk/topics?' + params),
      me?.user && q ? api('/api/members?' + new URLSearchParams({question:q})) : Promise.resolve({members:[]}),
      api('/api/talk/reading?' + new URLSearchParams(q ? {q} : {})),
    ]);
    if (generation !== id) return;
    loading = false;
    if (topicData.status === 'fulfilled') {
      visiblePeople = topicData.value.topics.filter(t => t.user_id !== me?.user?.id)
        .map(t => ({id:t.user_id, name:'这位分享者', topic:t.topic, source:'本人开放提问'}));
    } else failed.push('people');
    if (memberData.status === 'fulfilled') {
      for (const member of memberData.value.members) {
        if (!visiblePeople.some(p => p.id === member.id)) visiblePeople.push({
          id:member.id, name:member.name, topic:member.experience, source:'成员可见 · 愿意接收提问'
        });
      }
    } else failed.push('people');
    if (reading.status === 'fulfilled') { notes = reading.value.notes; jobs = reading.value.jobs; }
    else failed.push('notes');
    drawReading();
  }

  function searchFor(value, section = 'all') {
    q = value.trim(); input.value = q; feed = section;
    home();
  }

  function pendingFor(id) { return entries.find(e => !e.incoming && e.peer_id === id && e.status === 'pending'); }

  function askPerson(id, name, topic, draft, sourceJob = null) {
    if (pendingFor(id)) { return go('talks'); }
    const value = draft ?? (me?.user?.looking_for || '');
    openSheet('<h2 id="sheetTitle">向' + esc(name) + '提问</h2>' +
      (topic ? '<p class="talk-context">对方做过 · ' + esc(topic) + '</p>' : '') +
      (sourceJob ? '<p>' + esc(jobText(sourceJob)) + '</p>' : '') +
      '<form id="composeInvite"><label for="inviteQuestion">你最想问什么？</label><textarea id="inviteQuestion" rows="2" minlength="2" maxlength="600" required placeholder="想问问你，当时是怎么做的？">' + esc(value) +
      '</textarea><p class="sheet-note">对方可文字回复或婉拒。同意约聊后，双方才会看到彼此邮箱。</p><p id="talkFormError" role="alert"></p><button class="primary-button">发送请教邀请 ' + icon('arrow-right') + '</button></form>');
    icons();
    $('#composeInvite').onsubmit = event => {
      event.preventDefault();
      const question = $('#inviteQuestion').value.trim();
      const payload = {recipient_id:id, question, job_id:sourceJob?.id || null};
      const reopen = () => askPerson(id, name, topic, question, sourceJob);
      const send = async () => {
        try {
          await request('invites', 'POST', payload);
          closeSheet(); await go('talks'); showToast('邀请已放入对方的站内收件箱');
        } catch (error) {
          if (infoSheet.classList.contains('is-hidden')) reopen();
          $('#talkFormError').textContent = error.message;
        }
      };
      run(event.submitter, () => withAccount('验证邮箱后发出这个问题，并在“我的交流”接收回复。', send, reopen));
    };
  }

  function recommendations() {
    return go('matches');
  }

  async function editTopic(draft = null, replacing = false) {
    if (me?.user) await loadMine();
    const wasGuest = !me?.user;
    openSheet('<h2 id="sheetTitle">我愿意分享</h2><form id="topicEditor"><label for="offerText">你做过什么，可以聊什么？</label>' +
      '<textarea rows="2" id="offerText" minlength="2" maxlength="120" required placeholder="做过三轮用户访谈，可以聊从访谈到需求排期。">' + esc(draft ?? ownTopic) +
      '</textarea><p class="sheet-note">' + (replacing ? '这个账号已有公开话题，保存后会替换原话题。' : '发布后只公开这句话。你可以随时收起话题。') +
      '</p><p id="talkFormError" role="alert"></p><button class="primary-button">' +
      (ownTopic ? '保存公开话题' : '公开话题并接收提问') + '</button></form>' +
      (ownTopic ? '<button id="stopTopic" class="talk-link">收起话题</button>' : ''));
    const persist = async (publish, text) => {
      if (publish && wasGuest) {
        await loadMine();
        if (ownTopic && ownTopic !== text) { await editTopic(text, true); return; }
      }
      await request('topic','PUT',{topic:text,publish});
      closeSheet();
      if (!$('#talksView').classList.contains('is-hidden')) await inbox(); else await home();
      showToast(publish ? '话题已公开' : '已收起话题');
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
    openSheet('<h2 id="sheetTitle">请朋友回答</h2><p>持有链接的人能看到这个问题和相关岗位，回答会回到你的“我的交流”。删除保存的问题后，链接失效。</p>' +
      '<label for="shareUrl">问题链接</label><input id="shareUrl" readonly value="' + esc(link.href) + '"><button id="copyQuestionLink" class="primary-button">复制问题链接</button>');
    $('#copyQuestionLink').onclick = async () => {
      try { await navigator.clipboard.writeText(link.href); showToast('问题链接已复制'); }
      catch { $('#shareUrl').focus(); $('#shareUrl').select(); showToast('可复制已选中的链接'); }
    };
  }

  async function saveQuestion(text, source, share) {
    if (!text || text.trim().length < 2) { input.focus(); showToast('先写下想问的问题'); return; }
    await withAccount(share ? '登录后生成问题链接，朋友可以直接回答。' : '登录后把问题保存到“我的交流”。', async () => {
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

  function exchangeCard(e) {
    const btn = (name, label) => '<button type="button" class="talk-link" data-action="' + name + '">' + label + '</button>';
    let content = '<article class="inbox-card" data-exchange="' + e.id + '"><div class="exchange-meta"><small>' +
      (e.incoming ? '来自 ' : '发给 ') + esc(e.peer_name) + '</small><span>' + esc(statusText(e)) + '</span></div><h3>' + esc(e.question) + '</h3>';
    if (e.job) content += '<p class="talk-muted">' + jobLink(e.job) + '</p>';
    if (e.answer) content += '<p class="written-reply"><strong>文字回复</strong>' + esc(e.answer) + '</p>';
    if (e.peer_email) content += '<p>双方已同意交换邮箱 <a href="mailto:' + esc(encodeURIComponent(e.peer_email)) + '">' + esc(e.peer_email) + '</a></p>';
    if (e.status === 'pending' && e.incoming) content += '<div class="question-tools">' +
      btn('write','文字回复') + btn('accept','同意约聊并交换邮箱') + btn('decline','这次不方便') + '</div>';
    if (e.status === 'pending' && !e.incoming) {
      const notice = {sent:'邮件提醒已发送', failed:'邮件提醒未发出', sending:'邮件提醒处理中'};
      content += '<p class="talk-muted">已进入对方站内收件箱 · ' + notice[e.mail_state] + '</p>';
      if (e.mail_state !== 'sent') content += btn('retry','重试邮件提醒');
    }
    if (['written','accepted','historical'].includes(e.status)) {
      if (e.next_step) content += '<p class="private-note"><strong>我的下一步</strong>' + esc(e.next_step) + '</p>';
      content += btn('note', e.next_step || e.completed ? '编辑我的记录' : '记下聊后的下一步');
    }
    return content + '</article>';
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

  function drawInbox() {
    const active = entries.filter(e => inboxFilter === 'all' || (inboxFilter === 'in') === e.incoming);
    const chips = [['all','全部交流'],['in','收到的'],['out','发出的']].map(([key,label]) =>
      '<button class="filter-chip" aria-pressed="' + (key === inboxFilter) + '" data-inbox-filter="' + key + '">' + label + '</button>').join('');
    const drafts = saved.map(s => '<article class="saved-question" data-draft="' + s.id + '"><h3>' + esc(s.question) + '</h3>' +
      (s.job ? '<p>' + jobLink(s.job) + '</p>' : '') +
      '<div class="question-tools"><button class="talk-link" data-action="search">继续找人</button><button class="talk-link" data-action="share">请朋友回答</button><button class="talk-link" data-action="remove">删除问题</button></div></article>').join('');
    $('#talkInbox').innerHTML = '<div class="inbox-filters">' + chips + '</div>' +
      (active.map(exchangeCard).join('') || '<p class="talk-empty">' + (me?.user ? '这里还没有交流记录。' : '收到的请教和发出的邀请会保存在这里。') + '<button type="button" id="firstAsk" class="talk-link">从一个问题开始</button></p>') +
      (drafts ? '<h2 class="saved-heading">保存的问题</h2>' + drafts : '');
  }

  async function inbox() {
    if (!me?.user) {
      drawInbox();
      return;
    }
    try { await loadMine(); if (me?.user) drawInbox(); }
    catch (error) { $('#talkInbox').innerHTML = '<p class="talk-empty">' + esc(error.message) + ' <button class="talk-link" id="retryInbox">重新加载</button></p>'; }
  }

  $('#talkInbox').onclick = event => {
    const b = event.target.closest('button');
    if (!b) return;
    if (b.id === 'firstAsk') return go('community');
    if (b.id === 'retryInbox') return inbox();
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
      const e = entries.find(row => row.id === Number(box.dataset.exchange));
      const path = 'invites/' + e.id;
      if (action === 'write') return writtenReply(e.question, answer => request(path + '/respond','POST',{action:'written', answer}));
      if (action === 'note') return noteDialog(e);
      if (action === 'retry') await request(path + '/notify','POST');
      if (action === 'accept' || action === 'decline') await request(path + '/respond','POST',{action:action === 'accept' ? 'accepted' : 'declined'});
      await inbox();
    });
  };

  $('#findPeopleForm').onsubmit = event => { event.preventDefault(); searchFor(input.value); };
  input.addEventListener('input', () => { if (!input.value && q) searchFor(''); });
  $('#browseFilters').onclick = event => {
    const b = event.target.closest('[data-feed]');
    if (b) { feed = b.dataset.feed; drawFeed(); }
  };
  $('#communityGuest').addEventListener('click', event => {
    const b = event.target.closest('button');
    if (!b) return;
    if (b.hasAttribute('data-use-guide')) {
      searchFor(b.closest('details').querySelector('blockquote').textContent, 'people');
      $('#browseFilters [aria-pressed=true]').focus();
    }
    if (b.dataset.command === 'members') withAccount('验证邮箱后查看仅向成员开放的经历。', home);
    if (b.dataset.command === 'reload') home();
    if (b.dataset.command === 'guides') { clearSearch(); feed = 'guides'; home(); }
    if (b.dataset.command === 'clear') { clearSearch(); home(); input.focus(); }
    if (b.dataset.command === 'keep' || b.dataset.command === 'share') run(b, () => saveQuestion(q, job, b.dataset.command === 'share'));
    if (b.dataset.person) {
      const p = visiblePeople.find(row => row.id === Number(b.dataset.person));
      if (p) askPerson(p.id, p.name, p.topic, currentQuestion() || me?.user?.looking_for, job);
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
    hasPending: () => Boolean(pending), withAccount, home, inbox, fromJob, clearSearch, currentQuestion, askPerson, pendingFor, recommendations, reset,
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
        try { await loadMine(); if (inInbox) drawInbox(); }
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
