/* Contextual matching and private conversations. All member content is escaped. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = escapeHtml;
  const icon = name => '<i aria-hidden="true" data-lucide="' + name + '"></i>';
  const icons = () => window.lucide?.createIcons();
  const call = (path, method = 'GET', body) => api('/api/talk/' + path, {
    method, body: body === undefined ? undefined : JSON.stringify(body)
  });
  const chat = $('#chatDialog'), composer = $('#chatComposer'), field = $('#chatText');
  const drafts = new Map();
  const canChat = status => ['chatting','accepted'].includes(status);
  const purposeName = e => e.purpose === 'prepare' ? '一起准备' : e.purpose === 'offer' ? '分享项目经验' : '请教经验';
  const statusName = e => ({pending:e.incoming ? '收到邀请' : '等待回应', written:'已文字回复', accepted:'已同意约聊',
    chatting:'站内聊天', closed:'对话已结束', declined:'这次不方便', historical:'过去的联系'})[e.status];
  function jobPanel(detail, job, closeDetail, openDetail, loadInterviews) {
    const wrap = document.createElement('section');
    wrap.className = 'job-partners'; wrap.setAttribute('aria-label', '按这个岗位匹配搭子');
    wrap.innerHTML = '<h3>从这个岗位找搭子</h3><div class="job-intents" role="group" aria-label="选择匹配意向">' +
      '<button type="button" class="ask-about-job" data-purpose="consult" aria-pressed="false" aria-controls="jobPeople">' + icon('messages-square') +
      '<span><strong>请教项目经验</strong><small>找做过相关工作的人</small></span></button>' +
      '<button type="button" data-purpose="prepare" aria-pressed="false" aria-controls="jobPeople">' + icon('users-round') +
      '<span><strong>拼实习搭子</strong><small>找想一起准备的人</small></span></button>' +
      '<button type="button" data-purpose="interviews" aria-pressed="false" aria-controls="jobPeople">' + icon('notebook-text') +
      '<span><strong>看过往面经</strong><small>读这个岗位的面试复盘</small></span></button></div>' +
      '<div id="jobPeople" class="job-people" hidden></div>';
    detail.querySelector('#jobExperiences').before(wrap);
    const people = $('#jobPeople', wrap), path = 'jobs/' + encodeURIComponent(job.id) + '/people';
    let generation = 0;
    async function select(purpose) {
      const seq = ++generation, together = purpose === 'prepare';
      const valid = () => seq === generation && wrap.isConnected;
      wrap.querySelectorAll('[data-purpose]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.purpose === purpose)));
      people.hidden = false;
      people.replaceChildren();
      if (purpose === 'interviews') {
        const panel = document.createElement('section');
        panel.className = 'job-experiences interview-notes'; panel.dataset.jobId = job.id;
        panel.setAttribute('aria-label','这个岗位的面经'); people.append(panel);
        panel.textContent = '正在读取面经…';
        await loadInterviews(panel); return;
      }
      people.innerHTML = '<p role="status">正在匹配…</p>';
      try {
        const data = await call(path + '?purpose=' + purpose);
        if (!valid()) return;
        const scope = together ? '同一岗位，双方自愿结伴。' : '按本人开放的经历或话题匹配，任职经历未经核验。';
        people.innerHTML = '<div class="job-matches-head"><strong>' + (data.total ? '匹配到 ' + data.total + ' 位搭子' :
          !data.accepting ? '岗位已下架，停止新的结伴匹配' : together ? '还没有人报名一起准备' : '暂时没有匹配到愿意分享的人') + '</strong><small>' + scope + '</small></div>' +
          data.people.map(p => '<button class="job-peer" type="button" data-job-person="' + Number(p.id) + '"><span class="peer-mark">' + icon(together ? 'users-round' : 'message-circle') +
            '</span><span class="peer-copy"><strong>' + esc(p.name) + '</strong><small>' + esc(p.reason) + '</small>' +
            (p.evidence ? '<span>' + esc(p.evidence) + '</span>' : '') + '</span><span class="row-cta">' +
            (together ? '约一起准备' : '去请教') + '</span></button>').join('') +
          (data.total > data.people.length ? '<small>先展示最相关的 ' + data.people.length + ' 位。</small>' : '') +
          (data.accepting || data.joined ? '<div class="job-opt-in"><button type="button" class="talk-link" data-signal>' +
          (data.joined ? '已报名 · 撤回' : together ? '我也想一起准备' : '我做过相关项目，愿意分享') +
          '</button><small>报名后只展示昵称和意愿，可随时撤回。</small></div>' : '') +
          (!me?.user && !together ? '<button type="button" class="talk-link" data-more>查看仅向成员开放的经历</button>' : '');
        const more = $('[data-more]', wrap);
        if (more) more.onclick = () => window.PingoTalk.withAccount('验证邮箱后查看成员愿意分享的经历。', () => select(purpose));
        const signal = $('[data-signal]', people);
        if (signal) signal.onclick = e => {
          const button = e.currentTarget;
          const write = async () => {
            button.disabled = true;
            try { await call(path + '/' + purpose,'PUT',{active:!data.joined}); await select(purpose); }
            catch (error) { if (valid()) { button.disabled = false; showToast(error.message); } }
          };
          window.PingoTalk.withAccount('验证后在这个岗位展示你的昵称和交流意愿，可随时撤回。', write);
        };
        people.querySelectorAll('[data-job-person]').forEach(b => {
          b.onclick = () => {
            const p = data.people.find(item => item.id === Number(b.dataset.jobPerson));
            const draft = together ? '我也在准备“' + job.title + '”，想一起梳理项目经历、练一次面试。你想先准备哪一块？' :
              '想请教“' + job.title + '”相关的项目，你亲手做过哪一部分？日常工作和 JD 有什么差别？';
            closeDetail();
            window.PingoTalk.askPerson(p.id, p.name, p.evidence || p.reason, draft, job, purpose, openDetail);
          };
        });
        icons();
      } catch (error) {
        if (!valid()) return;
        people.innerHTML = '<p role="alert">' + esc(error.message) + ' <button class="talk-link">再试一次</button></p>';
        $('button',people).onclick = () => select(purpose);
      }
    }
    wrap.querySelectorAll('[data-purpose]').forEach(b => b.onclick = () => select(b.dataset.purpose));
  }

  function shortTime(value) {
    const t = new Date((value || '').replace(' ','T') + 'Z');
    if (Number.isNaN(t.getTime())) return '';
    const today = new Date().toDateString() === t.toDateString();
    return new Intl.DateTimeFormat('zh-CN',today ? {hour:'2-digit',minute:'2-digit'} : {month:'numeric',day:'numeric'}).format(t);
  }
  function cell(e, status) {
    const last = e.last_message;
    const preview = last?.kind === 'text' ? (last.mine ? '我：' : '') + last.text : e.answer || e.question;
    const badge = e.unread || Number(e.incoming && e.status === 'pending');
    return '<button type="button" class="partner-row" data-thread="' + e.id + '"><span class="peer-mark">' + icon('user-round') +
      '</span><span class="peer-copy"><strong>' + esc(e.peer_name) + '</strong><span class="peer-preview">' + esc(preview) +
      '</span><small>' + esc(e.completed ? status : statusName(e)) + ' · ' +
      esc(e.job ? e.job.title + ' · ' + purposeName(e) : last?.kind === 'text' ? '聊起 ' + e.question : '项目经验交流') + '</small></span><span class="peer-tail"><time>' + esc(shortTime(e.updated_at)) + '</time>' +
      (badge ? '<b class="unread" aria-label="' + badge + ' 条待查看">' + (badge > 99 ? '99+' : badge) + '</b>' : icon('chevron-right')) + '</span></button>';
  }

  let active = null, tick = null, readTimer = null;
  const base = state => 'invites/' + state.e.id;
  const current = state => active === state && chat.open;
  function context(state) {
    const e = state.e;
    $('#chatTitle').textContent = e.peer_name;
    $('#chatContext').innerHTML = '<div class="chat-origin"><small>' + (e.incoming ? '对方发起' : '我发起') + ' · ' + purposeName(e) +
      '</small><p>' + esc(e.question) + '</p>' + (e.job ? '<a class="talk-job-link" href="/?job=' + encodeURIComponent(e.job.id) +
      '">' + esc(e.job.title) + '</a>' : '') + '</div>' +
      (e.answer ? '<div class="chat-answer"><small>一次性文字回复</small><p>' + esc(e.answer) + '</p></div>' : '') +
      (e.peer_email ? '<p class="sheet-note">双方已同意交换邮箱 <a href="mailto:' + esc(encodeURIComponent(e.peer_email)) + '">' + esc(e.peer_email) + '</a></p>' : '');
    composer.hidden = !canChat(e.status);
    const act = (id,txt,primary=false) => '<button type="button" class="' + (primary?'thread-primary':'talk-link') + '" data-thread-action="' + id + '">' + txt + '</button>';
    let actions = '';
    if (e.status === 'pending' && e.incoming) {
      actions = '<p>同意后可以在这里持续聊天，邮箱不公开。</p>' + act('chatting','同意站内聊', true) + act('write','仅回复一次') +
        (e.allow_email ? act('accepted','同意约聊并交换邮箱') : '') + act('declined','婉拒');
    } else if (e.status === 'pending') {
      actions = '<p>等待对方回应 · ' + ({failed:'邮件提醒未发出',sent:'邮件提醒已发送',sending:'邮件提醒处理中'})[e.mail_state] + '</p>' +
        (e.mail_state === 'failed' ? act('retry','重试邮件提醒') : '');
    } else {
      if (e.status === 'closed' || e.status === 'declined' || e.status === 'written') actions += '<small>' +
        (e.status === 'written' ? '对方选择了仅回复一次。' : statusName(e)) + '</small>';
      if (['accepted','chatting','written','historical','closed'].includes(e.status)) actions += act('note',e.next_step || e.completed ? '编辑我的记录' : '记下聊后的下一步');
      if (canChat(e.status)) actions += act('end','结束聊天');
      if (e.next_step) actions += '<p class="private-note">仅自己可见 · ' + esc(e.next_step) + '</p>';
    }
    $('#threadActions').innerHTML = actions;
  }
  function display(state, scrollToEnd = false, prepend = false) {
    const log = $('#chatLog'), scroller = $('#chatScroll'), oldHeight = scroller.scrollHeight, top = scroller.scrollTop;
    const rows = [...state.messages.values()].sort((a,b) => a.id-b.id);
    log.innerHTML = rows.map(m => m.kind === 'event' ? '<p class="chat-event" data-mid="' + m.id + '">' + esc(m.text) + '</p>' :
      '<div data-mid="' + m.id + '" class="bubble-row ' + (m.mine ? 'from-me' : 'from-peer') + '"><span class="bubble">' +
      esc(m.text) + '</span><small>' + (m.mine ? '我' : esc(state.e.peer_name)) + ' · ' + esc(shortTime(m.created_at)) + '</small></div>').join('');
    $('#olderMessages').hidden = !state.older;
    if (scrollToEnd) scroller.scrollTop = scroller.scrollHeight;
    else if (prepend) scroller.scrollTop = top + scroller.scrollHeight - oldHeight;
    scheduleRead(state);
  }
  function scheduleRead(state) {
    clearTimeout(readTimer);
    if (!state || !current(state) || document.hidden) return;
    readTimer = setTimeout(async () => {
      if (!current(state) || document.hidden) return;
      const box = $('#chatScroll').getBoundingClientRect();
      const ids = [...$('#chatLog').children].filter(node => {
        const rect = node.getBoundingClientRect(); return rect.bottom > box.top && rect.top < box.bottom;
      }).map(node => Number(node.dataset.mid));
      const highest = Math.max(0,...ids);
      if (highest <= state.read) return;
      try { await call(base(state) + '/read','PUT',{through:highest}); state.read = Math.max(state.read,highest); }
      catch (_) { /* The next visible refresh retries. */ }
    },120);
  }
  async function sync(state, first = false) {
    if (!current(state) || state.syncing || document.hidden) return;
    state.syncing = true;
    try {
      let changed = false, more;
      const scroller = $('#chatScroll');
      const pinned = first || scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 70;
      do {
        const page = await call(base(state) + '/messages' + (state.initial ? '?after=' + state.last : ''));
        if (!current(state)) return;
        if (page.status !== state.e.status) {
          const e = await call(base(state)); if (!current(state)) return; state.e = e; context(state);
        }
        if (!state.initial) state.older = page.has_older;
        state.initial = true;
        for (const m of page.messages) { state.messages.set(m.id,m); state.last = Math.max(state.last,m.id); changed = true; }
        more = page.has_newer;
      } while (more);
      if (changed || first) display(state, pinned); else scheduleRead(state);
      if ($('#chatFeedback').dataset.syncError) { $('#chatFeedback').textContent = ''; delete $('#chatFeedback').dataset.syncError; }
    } catch (error) {
      if (current(state)) { $('#chatFeedback').textContent = '消息未能更新，稍后自动重试。' + error.message; $('#chatFeedback').dataset.syncError = '1'; }
    } finally { state.syncing = false; }
  }
  async function open(e, draft = '') {
    if (!e) return;
    const state = {e, messages:new Map(), last:0, read:0, initial:false, older:false, syncing:false, sending:false};
    active = state; context(state); field.value = drafts.get(e.id) || draft || '';
    $('#chatLog').replaceChildren(); $('#chatFeedback').textContent = ''; $('#olderMessages').hidden = true;
    if (!chat.open) chat.showModal();
    $('#chatClose').focus({preventScroll:true});
    clearInterval(tick); tick = setInterval(() => sync(state), 4000);
    await sync(state, true);
  }
  $('#chatClose').onclick = () => chat.close();
  chat.addEventListener('close', () => {
    if (active && field.value.trim()) drafts.set(active.e.id, field.value);
    else if (active) drafts.delete(active.e.id);
    active = null; clearInterval(tick); clearTimeout(readTimer); field.value = '';
    if (me?.user && !$('#talksView').classList.contains('is-hidden')) window.PingoTalk.inbox();
  });
  $('#chatScroll').addEventListener('scroll', () => scheduleRead(active), {passive:true});
  document.addEventListener('visibilitychange', () => { if (!document.hidden && active) sync(active); });
  window.addEventListener('focus', () => { if (active) sync(active); });
  $('#olderMessages').onclick = async event => {
    const state = active, button = event.currentTarget; if (!state || !state.messages.size) return;
    button.disabled = true;
    try {
      const first = Math.min(...state.messages.keys());
      const data = await call(base(state) + '/messages?before=' + first);
      if (!current(state)) return;
      data.messages.forEach(m => state.messages.set(m.id,m)); state.older = data.has_older;
      display(state,false,true);
    } catch (error) { if (current(state)) $('#chatFeedback').textContent = error.message; }
    finally { button.disabled = false; }
  };
  composer.onsubmit = async event => {
    event.preventDefault();
    const state = active, text = field.value.trim();
    if (!text || !state || state.sending || !canChat(state.e.status)) return;
    if (!state.pending || state.pending.text !== text) state.pending = {text, client_id:globalThis.crypto?.randomUUID?.() || (Date.now().toString(36) + Math.random().toString(36).slice(2))};
    state.sending = true; composer.querySelector('button').disabled = true; $('#chatFeedback').textContent = '';
    try {
      await call(base(state) + '/messages','POST',state.pending);
      if (!current(state)) return;
      if (field.value.trim() === text) field.value = '';
      state.pending = null; drafts.delete(state.e.id);
      await sync(state, true); field.focus();
    } catch (error) { if (current(state)) $('#chatFeedback').textContent = error.message; }
    finally { state.sending = false; composer.querySelector('button').disabled = false; }
  };
  field.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); composer.requestSubmit(); }
  });
  $('#threadActions').onclick = async event => {
    const button = event.target.closest('button'), state = active;
    if (!button || !state) return;
    const e = state.e, action = button.dataset.threadAction, path = base(state);
    if (action === 'write') { chat.close(); return window.PingoTalk.writtenReply(e.question, answer => call(path + '/respond','POST',{action:'written',answer})); }
    if (action === 'note') { chat.close(); return window.PingoTalk.noteDialog(e); }
    if (action === 'end' && !window.confirm('结束后双方均不能在这段对话里继续发消息。确定结束吗？')) return;
    button.disabled = true;
    try {
      if (action === 'end') await call(path + '/end','POST');
      else if (action === 'retry') await call(path + '/notify','POST');
      else await call(path + '/respond','POST',{action});
      const changed = await call(path);
      if (!current(state)) return;
      state.e = changed; context(state); await sync(state,true);
      if (canChat(state.e.status)) field.focus();
    } catch (error) { if (current(state)) $('#chatFeedback').textContent = error.message; }
    finally { button.disabled = false; }
  };
  window.PingoPartners = {jobPanel, cell, open, reset() { if (chat.open) chat.close(); active = null; drafts.clear(); field.value = '';
    for (const id of ['#chatContext','#chatLog','#threadActions','#chatFeedback']) $(id).replaceChildren();
    $('#chatTitle').textContent = '搭子对话'; composer.hidden = true; }};
})();
