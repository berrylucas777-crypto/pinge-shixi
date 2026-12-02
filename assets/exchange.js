/* Public topics, one-to-one invitations and each participant's private follow-up. */
(() => {
  const $ = selector => document.querySelector(selector);
  const esc = escapeHtml;
  const icon = name => '<i data-lucide="' + name + '" aria-hidden="true"></i>';
  const icons = () => window.lucide?.createIcons();
  const request = (path, method, data) => api('/api/talk/' + path, {method, body: data === undefined ? undefined : JSON.stringify(data)});
  const go = place => window.PingoJobs.navigate(place);
  const input = $('#talkQuestion');
  const example = '增长产品实习生怎么决定先做哪个需求？';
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
    pending = null; entries = []; saved = []; ownTopic = ''; inboxFilter = 'all';
    $('#incomingCount').classList.add('is-hidden');
    $('#talkInbox').replaceChildren(); clearSearch();
  }

  function clearSearch() {
    if (sharedKey) {
      const url = new URL(location.href);
      url.searchParams.delete('ask');
      history.replaceState(null, '', url);
    }
    q = ''; job = null; input.value = ''; sharedKey = null; generation++;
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
    job = j; sharedKey = null;
    q = '想了解' + j.title + '的工作日常，入职前最该问清什么？';
    input.value = q;
    await go('community');
  }

  async function home() {
    const id = ++generation;
    $('#questionJob').innerHTML = jobLink(job);
    $('#topicTitle').textContent = q ? '能聊这个问题的人' : '大家愿意聊的话题';
    $('#topicResults').innerHTML = '<p class="talk-muted">正在查找话题…</p>';
    if (sharedKey) renderShared(sharedKey); else $('#sharedQuestion').replaceChildren();
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (job) params.set('job_id', job.id);
    try {
      const [topics, members] = await Promise.all([
        api('/api/talk/topics?' + params),
        me?.user && q ? api('/api/members?' + new URLSearchParams({question:q})) : Promise.resolve({members:[]}),
      ]);
      if (generation !== id) return;
      visiblePeople = topics.topics.filter(t => t.user_id !== me?.user?.id)
        .map(t => ({id:t.user_id, name:'这位分享者', topic:t.topic, source:'本人开放的话题'}));
      for (const member of members.members) {
        if (!visiblePeople.some(p => p.id === member.id)) {
          visiblePeople.push({id:member.id, name:member.name, topic:member.experience, source:'本人经历 · 愿意接收提问'});
        }
      }
      const people = visiblePeople.map(p => '<article class="topic-card"><small>' + esc(p.source) + '</small><h3>' + esc(p.topic) +
        '</h3><button class="talk-link" data-person="' + p.id + '">向' + esc(p.name) + '提问 ' + icon('arrow-up-right') + '</button></article>').join('');
      let content = people ? '<div class="topic-grid">' + people + '</div>' : '';
      if (!people && !q) {
        content = '<article class="example-card"><small>交流示例 · 数据分析 → 增长产品</small><h3>' + example +
          '</h3><p>可以请教参与过需求评审、也做过用户增长实验的人。</p><button type="button" id="useExample" class="talk-link">用这个问题找人 ' + icon('arrow-right') + '</button></article>';
      } else if (!people) {
        content = '<div class="talk-empty"><p>' + (me?.user ? '暂时没有找到能回答这个问题的人。你可以先保存，或请一位朋友回答。' :
          '暂时没有相关的公开话题。登录后还可以按经历查找愿意接收提问的人。') + '</p>' +
          (me?.user ? '' : '<button class="talk-primary" id="findMembers">登录查找分享者</button>') + '</div>';
      }
      if (q) content += '<div class="question-tools"><button class="talk-link" id="keepQuestion">保存这个问题</button><button class="talk-link" id="shareCurrent">请朋友回答</button><button class="talk-link" id="allTopics">看全部话题</button></div>';
      $('#topicResults').innerHTML = content;
      icons();
    } catch (error) {
      if (generation === id) $('#topicResults').innerHTML = '<p class="talk-empty">' + esc(error.message) + ' <button id="reloadTopics" class="talk-link">重新加载</button></p>';
    }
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
    return withAccount('验证邮箱后，用你做过的项目和想问的问题生成推荐。', () => go('matches'));
  }

  async function editTopic() {
    await loadMine();
    openSheet('<h2 id="sheetTitle">我愿意分享</h2><form id="topicEditor"><label for="offerText">你做过什么，可以聊什么？</label>' +
      '<textarea rows="2" id="offerText" minlength="2" maxlength="120" required placeholder="做过三轮用户访谈，可以聊从访谈到需求排期。">' + esc(ownTopic) +
      '</textarea><p class="sheet-note">只公开这句话。访客看不到你的姓名和邮箱，你可以随时收起话题。</p><p id="talkFormError" role="alert"></p><button class="primary-button">' +
      (ownTopic ? '保存公开话题' : '公开话题并接收提问') + '</button></form>' +
      (ownTopic ? '<button id="stopTopic" class="talk-link">收起话题，关闭这个入口</button>' : ''));
    const persist = async publish => {
      await request('topic','PUT',{topic:$('#offerText').value.trim(),publish});
      closeSheet();
      if (!$('#talksView').classList.contains('is-hidden')) await inbox(); else await home();
      showToast(publish ? '话题已公开' : '已收起话题');
    };
    $('#topicEditor').onsubmit = event => { event.preventDefault(); run(event.submitter, () => persist(true)); };
    if ($('#stopTopic')) $('#stopTopic').onclick = event => run(event.currentTarget, () => persist(false));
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
      $('#answerFriend').onclick = () => withAccount('登录后可以给朋友留一条回复。', () => writtenReply(data.question, async answer => {
        await request('shared/' + encodeURIComponent(key) + '/answer','POST',{answer});
      }));
    } catch (error) { if (key === sharedKey) container.textContent = error.message; }
  }

  function writtenReply(question, send) {
    openSheet('<h2 id="sheetTitle">文字回复</h2><p>' + esc(question) + '</p><form id="replyForm"><label for="writtenAnswer">你的经验</label>' +
      '<textarea rows="3" id="writtenAnswer" required minlength="2" maxlength="1600"></textarea><p class="sheet-note">只有你和提问者可见。</p><p id="talkFormError" role="alert"></p><button class="primary-button">发送回复</button></form>');
    $('#replyForm').onsubmit = event => {
      event.preventDefault();
      run(event.submitter, async () => { await send($('#writtenAnswer').value.trim()); closeSheet(); await go('talks'); });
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
      (active.map(exchangeCard).join('') || '<p class="talk-empty">这里还没有交流记录。<button type="button" id="firstAsk" class="talk-link">从一个问题开始</button></p>') +
      (drafts ? '<h2 class="saved-heading">保存的问题</h2>' + drafts : '');
  }

  async function inbox() {
    if (!me?.user) {
      $('#talkInbox').innerHTML = '<div class="talk-empty"><h2>把聊过的人和下一步留在这里</h2><p>登录后查看收到的问题、对方的回复和自己的记录。</p><button class="talk-primary" id="inboxLogin">登录查看交流</button></div>';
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
    if (b.id === 'inboxLogin') return withAccount('验证邮箱后查看你的邀请和回复。', inbox);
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

  $('#findPeopleForm').onsubmit = event => {
    event.preventDefault(); q = input.value.trim();
    if (!q) { input.focus(); return; }
    home();
  };
  $('#topicResults').onclick = event => {
    const b = event.target.closest('button');
    if (!b) return;
    if (b.id === 'useExample') { q = example; input.value = q; home(); }
    if (b.id === 'allTopics') { clearSearch(); home(); }
    if (b.id === 'reloadTopics') home();
    if (b.id === 'findMembers') withAccount('验证邮箱后，继续用这个问题查找愿意接收提问的人。', home);
    if (b.id === 'keepQuestion' || b.id === 'shareCurrent') run(b, () => saveQuestion(q, job, b.id === 'shareCurrent'));
    if (b.dataset.person) {
      const p = visiblePeople.find(row => row.id === Number(b.dataset.person));
      if (p) askPerson(p.id, p.name, p.topic, currentQuestion() || me?.user?.looking_for, job);
    }
  };

  for (const id of ['#offerTopic','#manageTopic']) {
    $(id).onclick = event => run(event.currentTarget, () => withAccount('验证邮箱后，公开你愿意分享的话题。', editTopic));
  }

  window.PingoTalk = {
    home, inbox, fromJob, clearSearch, currentQuestion, askPerson, pendingFor, recommendations, reset,
    shareFromProfile: () => {
      const question = me?.user?.looking_for;
      if (question) run(null, () => saveQuestion(question, null, true));
      else { go('community'); input.focus(); }
    },
    cancelLogin: () => { const action = pending; pending = null; action?.onCancel?.(); },
    afterLogin: async () => {
      const action = pending; pending = null;
      if ($('#talksView').classList.contains('is-hidden')) {
        try { await loadMine(); } catch (error) { showToast(error.message); }
      }
      if (action) await run(null, action.next);
    }
  };
})();
