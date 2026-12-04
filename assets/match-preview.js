/* The guest only receives a count. Keep their own answers in this tab until they decide to join. */
(() => {
  const $ = s => document.querySelector(s);
  const key = 'pingo.match-draft.v1', ttl = 30 * 60 * 1000;
  const view = $('#guestMatchView'), actions = $('#guestMatchActions'), error = $('#guestMatchError');
  let draft = null, sequence = 0, expiryTimer;
  const visible = () => !view.classList.contains('is-hidden');
  function clear() {
    sequence++; draft = null; clearTimeout(expiryTimer);
    try { sessionStorage.removeItem(key); } catch { /* Storage is optional. */ }
    formOwner = undefined;
  }
  function expired() {
    clear();
    if (visible()) paint('问卷预览已过期', '可以重新选择匹配条件，或先逛搭子广场。',
      [button('重新选择', showProfile, true), plaza()]);
  }
  function has() {
    if (draft && draft.until <= Date.now()) expired();
    return Boolean(draft);
  }
  function schedule() { clearTimeout(expiryTimer); expiryTimer = setTimeout(expired, Math.max(0, draft.until - Date.now())); }
  try {
    const item = JSON.parse(sessionStorage.getItem(key));
    if (item?.until > Date.now() && item.until <= Date.now() + ttl && Array.isArray(item.answers?.tags) && Array.isArray(item.answers?.learn_tags)) {
      draft = item; schedule();
    } else sessionStorage.removeItem(key);
  } catch { /* Continue in memory when this browser disallows storage. */ }

  function button(text, act, primary = false, id = '') {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = text; b.className = primary ? 'match-start' : 'talk-link';
    if (id) b.id = id;
    b.onclick = act; return b;
  }
  function plaza() {
    return button('逛搭子广场', () => { window.PingoTalk.clearSearch(); window.PingoJobs.navigate('community'); });
  }
  function paint(title, hint, buttons) {
    $('#guestMatchTitle').textContent = title; $('#guestMatchHint').textContent = hint;
    error.textContent = ''; actions.replaceChildren(...buttons);
  }
  function edit() {
    if (!has()) return showProfile();
    const {answers: a, ui} = draft;
    showProfile();
    profileForm.profileIntro.value = a.intro; $('#offerReview').value = a.experience; $('#askReview').value = a.looking_for;
    const hasNotes = Boolean(a.experience || a.looking_for);
    $('#introStep').classList.toggle('is-hidden', hasNotes); $('#intentReview').classList.toggle('is-hidden', !hasNotes);
    $('#profileNotes').open = Boolean(ui?.notes); $('#profileQuestionNotes').open = Boolean(ui?.question);
    $('#allowPoolAsk').checked = a.ask_scope === 'pool'; $('#profileContentConsent').checked = false;
    onboardingTags.set(a, 'seek', ui?.offsets); $('#profileTitle').focus({preventScroll:true});
  }
  function result(count, changed = false) {
    const adjust = button('调整匹配标签', edit, !count, 'guestEdit');
    if (count) paint('找到 ' + count + ' 位可以交流的搭子', '匹配到了。查看对方的项目经历时验证邮箱，无需再填问卷。',
      [button('查看搭子资料', () => access('view'), true, 'guestReveal'), adjust, plaza()]);
    else paint(changed ? '这次的匹配结果有变化' : '暂时没有合适的搭子',
      (changed ? '已重新核对可交流的成员。' : '') + '可以调整标签，或去广场找人。想参加之后的推荐，也可以单独保存问卷。',
      [adjust, plaza(), button('保存问卷，参加后续匹配', () => access('join'), false, 'guestJoin')]);
  }
  async function open() {
    if (!has()) return showProfile();
    hideAllViews(); view.classList.remove('is-hidden');
    const seq = ++sequence, item = draft;
    paint('正在按你的问卷匹配', '先看看有没有合适的人。', []);
    $('#guestMatchTitle').focus({preventScroll:true});
    try {
      const {count} = await api('/api/matches/preview', {method:'POST', body:JSON.stringify(item.answers)});
      if (seq === sequence && visible() && has()) result(count);
    } catch (e) {
      if (seq === sequence && visible() && has()) {
        paint('暂时没能查到匹配结果', '已保留你填写的内容，可以再试一次。', [button('重新匹配', open, true), button('调整匹配标签', edit), plaza()]);
        error.textContent = e.message;
      }
    }
  }
  async function start(answers, ui) {
    clear();
    draft = {until:Date.now() + ttl, answers:{...answers, content_confirmed:false}, ui};
    try { sessionStorage.setItem(key, JSON.stringify(draft)); } catch { /* The in-memory draft still works. */ }
    schedule(); await window.PingoJobs.navigate('matches');
  }
  async function accountMatches() { clear(); await window.PingoJobs.navigate('matches'); }
  function access(action) {
    if (!has()) return;
    const item = draft;
    const label = (item.answers.ask_scope === 'pool' ? '同意保存脱敏问卷，向匹配成员展示，并允许其他已登录成员按经历找到我。' :
      '同意保存脱敏问卷，并向匹配成员展示。');
    let confirmed = false, busy = false;
    const current = () => has() && draft === item && visible();
    const isView = action === 'view';

    async function claim(replace = false) {
      if (!current() || busy) return;
      busy = true;
      const uid = me?.user?.id;
      const controls = [...actions.querySelectorAll('button')];
      controls.forEach(b => { b.disabled = true; }); error.textContent = '';
      try {
        const data = await api('/api/matches/claim', {method:'POST', body:JSON.stringify({
          ...item.answers, action, content_confirmed:confirmed, replace_existing:replace
        })});
        if (me?.user?.id !== uid) return;
        if (data.state === 'saved') {
          // Saving may finish while the member is browsing another tab in the site.
          me = data.me;
          if (draft === item) {
            const resume = visible(); clear();
            if (resume) await window.PingoJobs.navigate('matches');
          }
          return;
        }
        if (!current()) return;
        if (data.state === 'existing') {
          paint('这个账号已有匹配档案', '可以保留原档案。使用本次问卷会更新项目标签、经历、问题和展示范围。',
            [button('使用本次问卷', () => claim(true), true, 'guestReplace'), button('保留原档案', accountMatches, false, 'guestKeep')]);
        } else if (data.state === 'paused') {
          paint('这个账号已暂停匹配', '本次问卷没有更改原档案。可以回到账号查看推荐和续期选项。', [button('查看账号匹配', accountMatches, true), plaza()]);
        } else if (data.state === 'empty') {
          result(0, true);
        } else throw new Error('暂时无法读取资料，请再试一次。');
      } catch (e) { if (current()) error.textContent = e.message; }
      finally { busy = false; controls.forEach(b => { b.disabled = false; }); }
    }
    function proceed() {
      if (!current()) return;
      if (confirmed) return claim();
      // A restored session or a login elsewhere did not accept this draft's audience.
      openSheet('<h2 id="sheetTitle">确认问卷展示范围</h2><p>' + escapeHtml(label) + '</p><button type="button" id="confirmSurveyScope" class="primary-button">' +
        (isView ? '同意并查看资料' : '同意并参加匹配') + '</button>');
      $('#confirmSurveyScope').onclick = () => { confirmed = true; closeSheet(); claim(); };
    }
    window.PingoTalk.withAccount(isView ? '验证邮箱后查看匹配搭子的资料。本次问卷会保存到你的账号。' :
      '验证邮箱后保存问卷，参加后续推荐。', proceed, null, {label, accept() { confirmed = true; }});
  }
  window.PingoMatchPreview = {has, start, open, clear};
})();
