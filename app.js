const loginDialog = document.querySelector('#loginDialog');
const communityGuest = document.querySelector('#communityGuest');
const profileView = document.querySelector('#profileView');
const archiveView = document.querySelector('#archiveView');
const resultsView = document.querySelector('#resultsView');
const loginForm = document.querySelector('#loginForm');
const profileForm = document.querySelector('#profileForm');
const archiveForm = document.querySelector('#archiveForm');
const emailInput = document.querySelector('#email');
const otpInput = document.querySelector('#otpCode');
const inviteInput = document.querySelector('#inviteCode');
const formError = document.querySelector('#formError');
const profileError = document.querySelector('#profileError');
const archiveError = document.querySelector('#archiveError');
const avatarButton = document.querySelector('#avatarButton');
const infoSheet = document.querySelector('#infoSheet');
const sheetBackdrop = document.querySelector('#sheetBackdrop');
const sheetContent = document.querySelector('#sheetContent');
const toast = document.querySelector('#toast');
const matchesPanel = document.querySelector('#matchesPanel');
const explorePanel = document.querySelector('#explorePanel');
const matchesTab = document.querySelector('#matchesTab');
const exploreTab = document.querySelector('#exploreTab');
const memberSearch = document.querySelector('#memberSearch');
const matchDeck = document.querySelector('#matchDeck');
const memberRowsEl = document.querySelector('#memberRows');
const matchCarouselIndicator = document.querySelector('#matchCarouselIndicator');
const filterCity = document.querySelector('#filterCity');
const filterGrade = document.querySelector('#filterGrade');
const filterMajor = document.querySelector('#filterMajor');

const onboardingTags = new ProjectTagPicker(document.querySelector('#onboardProjectTags'));
const archiveTags = new ProjectTagPicker(document.querySelector('#archiveProjectTags'));
let formOwner;
let formQuestion = '';

let toastTimer;
let sheetTrigger, sheetScrollLock;
let activeFilter = '全部';
let me = null;
let matches = [];
let members = [];
let awaitingCode = false;
let loginBusy = false;
let loginRevision = 0;
let loginTrigger, loginScrollLock, loginTimer;
const codeCooldowns = new Map();
let filterOptions = { cities: [], grades: [], majors: [] };
let pool = { count: 0, waiting: true, next_match_label: '周一 21:00', match_hour: 21, schedule_label: '每周一、周三 21:00' };

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[char]));
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add('is-visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('is-visible'), 2300);
}

function openSheet(content) {
  if (infoSheet.classList.contains('is-hidden')) {
    sheetTrigger = document.activeElement;
    const shell = document.querySelector('.site-shell');
    sheetScrollLock = {shell, overflow:shell.style.overflow, body:document.body.style.overflow};
    shell.style.overflow = 'hidden';
    shell.inert = true;
  }
  sheetContent.innerHTML = content;
  infoSheet.classList.remove('is-hidden');
  sheetBackdrop.classList.remove('is-hidden');
  document.body.style.overflow = 'hidden';
  document.querySelector('#closeSheet').focus();
}

function closeSheet() {
  if (infoSheet.classList.contains('is-hidden')) return;
  window.PingoResume?.discard();
  infoSheet.classList.add('is-hidden');
  sheetBackdrop.classList.add('is-hidden');
  document.body.style.overflow = sheetScrollLock.body;
  sheetScrollLock.shell.style.overflow = sheetScrollLock.overflow;
  sheetScrollLock.shell.inert = false;
  if (sheetTrigger?.isConnected) sheetTrigger.focus({preventScroll:true});
}

async function api(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    'X-Pingo-Client': '1',
    ...(options.headers || {}),
  };
  const response = await fetch(path, { credentials: 'include', ...options, headers });
  let data = {};
  try {
    data = await response.json();
  } catch {
    data = {};
  }
  if (response.status === 401) {
    localStorage.removeItem('pingo-token');
    throw new Error(data.detail || '请先登录');
  }
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((item) => item.msg || item).join('；')
      : data.detail;
    const error = new Error(detail || data.message || '请求失败，请稍后重试');
    error.retryAfter = Number(response.headers.get('Retry-After')) || 0;
    throw error;
  }
  return data;
}

function clearLocalAuth() {
  localStorage.removeItem('pingo-token');
}

function setAuth(nextToken) {
  if (!nextToken) clearLocalAuth();
}

function hideAllViews() {
  window.PingoProduct?.hide();
  document.querySelector('.site-shell').classList.remove('survey-active');
  window.PingoJobs?.hide();
  communityGuest.classList.add('is-hidden');
  document.querySelector('#talksView').classList.add('is-hidden');
  profileView.classList.add('is-hidden');
  archiveView.classList.add('is-hidden');
  resultsView.classList.add('is-hidden');
  document.querySelector('#guestMatchView').classList.add('is-hidden');
}

function updateLoginControls() {
  const seconds = Math.max(0, Math.ceil(((codeCooldowns.get(emailInput.value.trim().toLowerCase()) || 0) - Date.now()) / 1000));
  document.querySelector('#codeField').classList.toggle('is-hidden', !awaitingCode);
  emailInput.readOnly = loginBusy || awaitingCode;
  document.querySelector('#loginSubmit').disabled = loginBusy || !awaitingCode && seconds > 0;
  document.querySelector('#loginSubmitLabel').textContent = loginBusy
    ? loginBusy === 'sending' ? '发送中…' : '验证中…'
    : awaitingCode ? '验证并登录' : seconds ? seconds + ' 秒后重新发送' : '发送验证码';
  const resend = document.querySelector('#resendCode');
  resend.disabled = loginBusy || seconds > 0;
  resend.textContent = seconds ? seconds + ' 秒后重发' : '重新发送';
  document.querySelector('#changeLoginEmail').disabled = loginBusy;
}

let loginPurpose = '验证邮箱后继续。';
let loginSurveyConsent = null;
function showLogin(purpose = '验证邮箱后继续。', surveyConsent = null) {
  if (loginDialog.open) return;
  loginPurpose = purpose;
  const terms = document.querySelector('#loginTermsText');
  if (surveyConsent || loginSurveyConsent) document.querySelector('#acceptTerms').checked = false;
  loginSurveyConsent = surveyConsent;
  terms.textContent = '我已满 18 周岁，并同意用户协议与隐私政策' + (surveyConsent ? '。' + surveyConsent.label : '');
  if (!awaitingCode) document.querySelector('#loginHint').textContent = loginPurpose;
  if (!infoSheet.classList.contains('is-hidden')) closeSheet();
  loginTrigger = document.activeElement;
  const shell = document.querySelector('.site-shell');
  loginScrollLock = {body: document.body.style.overflow, shell: shell.style.overflow};
  document.body.style.overflow = 'hidden';
  shell.style.overflow = 'hidden';
  loginDialog.showModal();
  updateLoginControls();
  loginTimer = setInterval(updateLoginControls, 1000);
  (awaitingCode ? otpInput : emailInput).focus({preventScroll:true});
}

function closeLogin(completed = false) {
  if (completed) {
    loginRevision++;
    loginBusy = false;
    resetLoginCode();
  }
  if (!loginDialog.open) return;
  clearInterval(loginTimer);
  loginDialog.close();
  if (loginSurveyConsent) {
    loginSurveyConsent = null; document.querySelector('#acceptTerms').checked = false;
    document.querySelector('#loginTermsText').textContent = '我已满 18 周岁，并同意用户协议与隐私政策';
  }
  document.body.style.overflow = loginScrollLock.body;
  document.querySelector('.site-shell').style.overflow = loginScrollLock.shell;
  if (!completed) {
    window.PingoJobs?.loginCancelled();
    window.PingoTalk?.cancelLogin();
  }
  if (!document.querySelector('#jobDialog').open && infoSheet.classList.contains('is-hidden') && loginTrigger?.isConnected) loginTrigger.focus({preventScroll:true});
}

function resetLoginCode() {
  awaitingCode = false;
  otpInput.value = '';
  formError.textContent = '';
  emailInput.removeAttribute('aria-invalid');
  otpInput.removeAttribute('aria-invalid');
  document.querySelector('#loginHint').textContent = loginPurpose;
  updateLoginControls();
}

loginDialog.addEventListener('cancel', event => { event.preventDefault(); closeLogin(); });
loginDialog.addEventListener('click', event => {
  if (event.target !== loginDialog) return;
  const box = loginDialog.getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) closeLogin();
});
document.querySelector('#closeLogin').addEventListener('click', () => closeLogin());
document.querySelector('#browseWithoutLogin').addEventListener('click', () => closeLogin());

function showProfile() {
  hideAllViews();
  document.querySelector('.site-shell').classList.add('survey-active');
  profileView.classList.remove('is-hidden');
  fillProfileForm();
}

function showArchive() {
  hideAllViews();
  document.querySelector('.site-shell').classList.add('survey-active');
  archiveView.classList.remove('is-hidden');
  avatarButton.classList.remove('is-hidden');
  avatarButton.textContent = (me?.user?.name || me?.user?.email || 'U').charAt(0).toUpperCase();
  fillArchiveForm();
}

function showResults() {
  hideAllViews();
  resultsView.classList.remove('is-hidden');
  avatarButton.classList.remove('is-hidden');
  avatarButton.textContent = (me?.user?.name || me?.user?.email || 'U').charAt(0).toUpperCase();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function setResultsView(view) {
  const showMatches = view === 'matches';
  matchesPanel.classList.toggle('is-hidden', !showMatches);
  explorePanel.classList.toggle('is-hidden', showMatches);
  matchesTab.classList.toggle('is-selected', showMatches);
  exploreTab.classList.toggle('is-selected', !showMatches);
  matchesTab.setAttribute('aria-selected', String(showMatches));
  exploreTab.setAttribute('aria-selected', String(!showMatches));
  if (!showMatches) loadMembers().catch(error => showToast(error.message));
}

function fillProfileForm() {
  profileForm.dataset.audience = !me?.user || window.PingoMatchPreview?.has() ? 'guest' : 'member';
  const user = me?.user || {};
  const question = window.PingoTalk.currentQuestion();
  const owner = user.id ?? null;
  if (formOwner === owner && formQuestion === question) return;
  formOwner = owner;
  formQuestion = question;
  onboardingTags.set(user);
  profileForm.profileIntro.value = user.intro || '';
  const hasNotes = Boolean(user.experience || user.looking_for || question);
  document.querySelector('#offerReview').value = user.experience || '';
  document.querySelector('#askReview').value = user.looking_for || question;
  document.querySelector('#introStep').classList.toggle('is-hidden', hasNotes);
  document.querySelector('#intentReview').classList.toggle('is-hidden', !hasNotes);
  document.querySelector('#profileNotes').open = Boolean(user.experience || user.intro);
  document.querySelector('#profileQuestionNotes').open = Boolean(user.looking_for || question);
  profileError.textContent = '';
  document.querySelector('#allowPoolAsk').checked = user.ask_scope === 'pool';
  document.querySelector('#profileContentConsent').checked = false;
}

function fillArchiveForm() {
  const user = me?.user || {};
  archiveForm.archiveName.value = user.name || '';
  document.querySelector('#archiveAskScope').value = user.ask_scope || 'matches';
  archiveForm.archiveRole.value = user.role || '';
  archiveForm.archiveCity.value = user.city || '';
  archiveForm.archiveGrade.value = user.grade || '';
  archiveForm.archiveMajor.value = user.major || '';
  archiveForm.archiveSchool.value = user.school || '';
  archiveForm.archiveExperience.value = user.experience || user.skills || '';
  archiveForm.archiveLooking.value = user.looking_for || user.wants || '';
  archiveForm.archiveSameCity.checked = user.prefer_same_city !== false;
  archiveTags.set(user);
  document.querySelector('#archiveNotes').open = Boolean(user.experience);
  document.querySelector('#archiveQuestionNotes').open = Boolean(user.looking_for);
}

function hintHtml(person) {
  const hints = [];
  if (person.same_city) hints.push('同城');
  if (person.similar_background) hints.push('背景相近');
  return hints.length ? `<div class="hint-row">${hints.map((item) => `<span class="hint-chip">${item}</span>`).join('')}</div>` : '';
}

function renderMatchCarousel() {
  if (!matchCarouselIndicator) return;
  const cards = [...matchDeck.querySelectorAll('.match-card')];
  if (cards.length < 2) {
    matchCarouselIndicator.innerHTML = '';
    matchCarouselIndicator.classList.add('is-hidden');
    matchDeck.onscroll = null;
    return;
  }
  matchCarouselIndicator.classList.remove('is-hidden');
  matchCarouselIndicator.innerHTML = cards.map((_, index) => (
    `<button type="button" class="carousel-dot${index === 0 ? ' is-active' : ''}" aria-label="查看第 ${index + 1} 位匹配" aria-current="${index === 0 ? 'true' : 'false'}"></button>`
  )).join('');
  const dots = [...matchCarouselIndicator.querySelectorAll('.carousel-dot')];
  const sync = () => {
    const activeIndex = cards.reduce((closest, card, index) => (
      Math.abs(card.offsetLeft - matchDeck.scrollLeft) < Math.abs(cards[closest].offsetLeft - matchDeck.scrollLeft) ? index : closest
    ), 0);
    dots.forEach((dot, index) => {
      const active = index === activeIndex;
      dot.classList.toggle('is-active', active);
      dot.setAttribute('aria-current', String(active));
    });
  };
  matchDeck.onscroll = () => requestAnimationFrame(sync);
  dots.forEach((dot, index) => dot.addEventListener('click', () => {
    cards[index].scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'start' });
  }));
  sync();
}

function formatCountdown(iso) {
  const end = new Date(iso).getTime();
  if (!Number.isFinite(end)) return '';
  const left = Math.max(0, end - Date.now());
  const total = Math.floor(left / 1000);
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const mins = Math.floor((total % 3600) / 60);
  if (days > 0) return `${days} 天 ${hours} 小时`;
  if (hours > 0) return `${hours} 小时 ${mins} 分钟`;
  return `${Math.max(1, mins)} 分钟`;
}

function renderCountdown() {
  const el = document.querySelector('#poolCountdown');
  if (!el) return;
  const when = formatCountdown(pool.next_match_at);
  const schedule = pool.schedule_label || '每周一、周三 21:00';
  el.textContent = when ? `下次匹配还有 ${when} · ${schedule}` : schedule;
}

function renderPoolRally(data) {
  pool = { ...pool, ...(data || {}) };
  const el = document.querySelector('#poolRally');
  if (!el) return;
  const count = Number(pool.count || 0);
  el.innerHTML = `现在已经有 <strong>${count}</strong> 人参与进来，就差你了`;
  renderCountdown();
}

function poolWaitCard() {
  const paused = me?.pool_pass?.paused;
  const title = paused ? '这轮推荐已结束' : '这次还没有合适的推荐';
  const hint = paused ? '可以去广场看看其他人的经历，或继续参加接下来的四轮推荐。' :
    '广场上也可以按经历找人。下一轮推荐在 ' + escapeHtml(pool.next_match_label || '周一或周三 21:00') + '。';
  const retry = paused ? '<button type="button" id="renewPool" class="talk-link">继续参加推荐</button>' :
    pool.count >= 2 ? '<button type="button" id="earlyMatch" class="talk-link">现在试试推荐</button>' : '';
  const share = me?.user?.experience || me?.user?.tags?.length ? '<button type="button" id="shareFromWait" class="talk-link">分享我的经验</button>' : '';
  return '<article class="match-card pool-wait"><h2>' + title + '</h2><p>' + hint + '</p><div class="question-tools">' +
    '<button type="button" id="browsePlaza" class="talk-primary">逛搭子广场</button>' + share + retry + '</div></article>';
}

async function confirmEarlyMatch() {
  const button = document.querySelector('#earlyMatch');
  if (button) button.disabled = true;
  try {
    const data = await api('/api/matches/early', { method: 'POST' });
    matches = data.matches || [];
    if (data.pool) {
      me = { ...me, pool: data.pool };
      renderPoolRally(data.pool);
    }
    renderMatches();
    showToast(matches.length ? '已经按现在的池子配好了' : '现在还配不到人，先等等');
  } catch (error) {
    if (button) button.disabled = false;
    showToast(error.message);
  }
}

async function renewPool() {
  const button = document.querySelector('#renewPool');
  if (button) button.disabled = true;
  try {
    const data = await api('/api/pool/renew', { method: 'POST' });
    me.pool_pass = data.pool_pass;
    me.pool = data.pool;
    renderPoolRally(data.pool);
    await loadMatches();
    showToast('已确认，接下来再给你 4 轮');
  } catch (error) {
    if (button) button.disabled = false;
    showToast(error.message);
  }
}

function matchIntentSummary(user) {
  if (user?.target_mode === 'open') return '对方的项目方向都可以。';
  const tags = user?.learn_tags || [];
  if (user?.target_mode === 'tags' && tags.length) {
    const preview = tags.slice(0, 4).join('、');
    return '我想找 · ' + preview + (tags.length > 4 ? ' 等 ' + tags.length + ' 个标签' : '');
  }
  const question = user?.looking_for || tags.join('、');
  if (question) return '我想请教 · ' + question;
  return user?.profile_complete ? '找到想了解你这段经历的人。' : '选几个项目标签，找到可以交流经验的人。';
}

function renderMatches() {
  document.querySelector('#resultsLead').textContent = matchIntentSummary(me?.user);
  matchDeck.classList.toggle('has-five', matches.length >= 5);
  if (!matches.length) {
    matchDeck.innerHTML = poolWaitCard();
    document.querySelector('#renewPool')?.addEventListener('click', renewPool);
    document.querySelector('#earlyMatch')?.addEventListener('click', confirmEarlyMatch);
    document.querySelector('#shareFromWait')?.addEventListener('click', e => window.PingoTalk.publishExperience(e.currentTarget));
    document.querySelector('#browsePlaza')?.addEventListener('click', () => { window.PingoTalk.clearSearch(); window.PingoJobs.navigate('community'); });
    renderMatchCarousel();
    return;
  }
  matchDeck.innerHTML = matches.map((item, index) => {
    const person = item.person;
    const tags = (item.shared_tags || person.tags || []).map((tag) => `<span>${escapeHtml(tag)}</span>`).join('');
    const meta = [person.role && '意向 ' + person.role, person.city, person.grade].filter(Boolean).join(' · ');
    const contact = window.PingoTalk.contactLabel(person.id, item.direction === 'offer' ? '分享我的经验' : '发起一对一交流');
    const direction = {mutual:'可以互相交流',offer:'对方想请教你',ask:'你可以向对方请教'}[item.direction] || '经历匹配';
    return `
      <article class="match-card exchange-match" data-id="${person.id}">
        <div class="match-topline"><span class="match-number">${index + 1} · ${direction}</span>${window.PingoTalk.interestButton("member", person.id, person.name)}</div>
        <div class="person-row"><div class="person-avatar tone-${escapeHtml(person.tone)}">${escapeHtml(person.letter)}</div><div><h2>${escapeHtml(person.name)}</h2><p>${escapeHtml(meta)}</p></div></div>
        <div class="exchange-grid">${item.can_share ? '<div><span>对方做过</span><p>' + escapeHtml(item.can_share) + '</p></div>' : ''}
        ${item.wants ? '<div><span>对方想请教</span><p>' + escapeHtml(item.wants) + '</p></div>' : ''}</div>
        <p class="match-evidence">${escapeHtml(item.reason)}</p><div class="tag-row">${tags}</div>
        <button type="button" class="primary-button contact-button" data-id="${person.id}">${contact} <span aria-hidden="true">→</span></button>
      </article>`;
  }).join('');
  matchDeck.querySelectorAll('.contact-button').forEach(button => {
    const match = matches.find(row => row.person.id === Number(button.dataset.id));
    button.onclick = () => window.PingoTalk.startMatch(match);
  });
  renderMatchCarousel();
  window.PingoTalk.syncInterestButtons();
}

function personMeta(row) {
  return [row.city, row.grade, row.major].filter(Boolean).join(' · ');
}

function renderMembers() {
  memberRowsEl.innerHTML = members.map((row) => `
    <button class="member-row" type="button" data-id="${row.id}">
      <span class="member-person"><i class="member-avatar tone-${escapeHtml(row.tone)}">${escapeHtml(row.letter)}</i><span><strong>${escapeHtml(row.name)}</strong><small>${escapeHtml(personMeta(row) || '方向待补充')}${row.same_city ? ' · 同城' : ''}</small></span></span>
      <span class="member-skill">${escapeHtml(row.skills)}</span>
      <span class="member-tags">${(row.tags || []).map((tag) => `<i>${escapeHtml(tag)}</i>`).join('')}</span>
    </button>
  `).join('');
  document.querySelector('#emptyMembers').classList.toggle('is-hidden', members.length > 0);
  memberRowsEl.querySelectorAll('.member-row').forEach((row) => {
    row.addEventListener('click', () => openPersonDetail(Number(row.dataset.id)));
  });
}

function fillSelect(select, values, current, placeholder) {
  const selected = current || '';
  select.innerHTML = `<option value="">${placeholder}</option>` + values.map((value) => (
    `<option value="${escapeHtml(value)}" ${value === selected ? 'selected' : ''}>${escapeHtml(value)}</option>`
  )).join('');
}

function syncMemberFilters(filters) {
  filterOptions = filters || filterOptions;
  fillSelect(filterCity, filterOptions.cities || [], filterCity.value, '全部城市');
  fillSelect(filterGrade, filterOptions.grades || [], filterGrade.value, '全部年级');
  fillSelect(filterMajor, filterOptions.majors || [], filterMajor.value, '全部专业');
}

async function loadMatches() {
  const data = await api('/api/matches');
  matches = data.matches || [];
  if (data.pool) {
    pool = { ...pool, ...data.pool };
    renderPoolRally(data.pool);
  }
  renderMatches();
}

async function loadMembers() {
  memberRowsEl.innerHTML = '<div class="empty-members">加载中…</div>';
  const query = new URLSearchParams();
  if (memberSearch.value.trim()) query.set('q', memberSearch.value.trim());
  if (activeFilter && activeFilter !== '全部') query.set('tag', activeFilter);
  if (filterCity.value) query.set('city', filterCity.value);
  if (filterGrade.value) query.set('grade', filterGrade.value);
  if (filterMajor.value) query.set('major', filterMajor.value);
  const data = await api(`/api/members?${query.toString()}`);
  members = data.members || [];
  syncMemberFilters(data.filters);
  renderMembers();
}

async function enterApp(payload) {
  closeLogin(true);
  me = payload;
  if (me?.pool) {
    pool = { ...pool, ...me.pool };
    renderPoolRally(me.pool);
  }
  clearLocalAuth();
  avatarButton.classList.remove('is-hidden');
  if (window.PingoJobs) {
    await window.PingoJobs.authChanged();
    return;
  }
  if (!me.user.profile_complete) {
    showProfile();
    return;
  }
  await loadMatches();
  showResults();
}

function openReport(id, name) {
  openSheet(`
    <h2 id="sheetTitle">举报资料</h2>
    <p>请告诉我们 ${escapeHtml(name || '这位成员')} 的资料哪里需要复核。我们会人工查看，不会向对方展示举报人信息。</p>
    <label for="reportReason">原因</label>
    <select id="reportReason">
      <option value="资料疑似不实">资料疑似不实</option>
      <option value="包含不当内容">包含不当内容</option>
      <option value="侵犯他人隐私">侵犯他人隐私</option>
      <option value="其他需要复核">其他需要复核</option>
    </select>
    <label for="reportDetail">补充说明（选填）</label>
    <textarea class="email-draft" id="reportDetail" maxlength="1000" placeholder="例如：哪一段内容需要核实"></textarea>
    <button class="primary-button" id="submitReport" type="button"><span>提交举报</span><span class="arrow">→</span></button>
  `);
  document.querySelector('#submitReport').addEventListener('click', async () => {
    const submit = document.querySelector('#submitReport');
    submit.disabled = true;
    try {
      await api('/api/reports', {
        method: 'POST',
        body: JSON.stringify({
          target_user_id: id,
          reason: document.querySelector('#reportReason').value,
          detail: document.querySelector('#reportDetail').value.trim(),
        }),
      });
      closeSheet();
      showToast('已提交，我们会尽快复核');
    } catch (error) {
      submit.disabled = false;
      showToast(error.message);
    }
  });
}

function personSheetHtml(person, extra = '') {
  const meta = [person.role && '意向 ' + person.role, person.city, person.grade, person.major].filter(Boolean).join(' · ');
  return `
    <h2 id="sheetTitle">${escapeHtml(person.name)}</h2>
    <p>${escapeHtml(meta)}</p>
    ${hintHtml(person)}
    ${person.experience ? `<p><strong>做过的项目 </strong>${escapeHtml(person.experience)}</p>` : ''}
    ${person.looking_for ? `<p><strong>想请教 </strong>${escapeHtml(person.looking_for)}</p>` : ''}
    ${person.skills && person.skills !== person.experience ? `<p><strong>擅长 </strong>${escapeHtml(person.skills)}</p>` : ''}
    ${extra}
    <button class="text-button report-button" type="button">举报这份资料</button>
  `;
}

async function openPersonDetail(id) {
  try {
    const data = await api(`/api/members/${id}`);
    const person = data.person;
    const match = matches.find((item) => item.person.id === id);
    const open = person.ask_scope === 'pool' || (match && person.ask_scope !== 'off');
    const extra = open
      ? '<button type="button" class="primary-button candidate-contact">问一个具体问题 →</button>'
      : '<p class="sheet-note">' + (person.ask_scope === 'off' ? '对方暂停了池内邀请。' : '对方仅接收本轮推荐成员的问题。') + '</p>';
    openSheet(personSheetHtml(person, extra));
    document.querySelector('.candidate-contact')?.addEventListener('click', () => {
      closeSheet();
      window.PingoTalk.askPerson(id, person.name, person.experience);
    });
    document.querySelector('.report-button')?.addEventListener('click', () => openReport(id, person.name));
  } catch (error) {
    showToast(error.message);
  }
}

function openMember(id) {
  openPersonDetail(id);
}

function validLoginEmail() {
  if (!emailInput.value.trim() || !emailInput.checkValidity()) {
    formError.textContent = '请输入有效的邮箱地址';
    emailInput.setAttribute('aria-invalid', 'true');
    emailInput.focus();
    return false;
  }
  if (!document.querySelector('#acceptTerms').checked) {
    formError.textContent = '请确认已满 18 周岁并同意用户协议与隐私政策';
    return false;
  }
  return true;
}

async function requestLoginCode() {
  if (loginBusy || !validLoginEmail()) return;
  const revision = loginRevision;
  const email = emailInput.value.trim().toLowerCase();
  formError.textContent = '';
  loginBusy = 'sending';
  updateLoginControls();
  document.querySelector('#loginSubmitLabel').textContent = '发送中…';
  try {
    const data = await api('/api/auth/enter', {
      method: 'POST',
      body: JSON.stringify({email, invite_code: inviteInput.value.trim(), accept_terms: true}),
    });
    if (data.status !== 'code_sent') throw new Error('邮箱验证服务版本不一致，请稍后重试');
    codeCooldowns.set(email, Date.now() + (data.retry_after || 60) * 1000);
    if (revision !== loginRevision) return;
    awaitingCode = true;
    otpInput.value = '';
    document.querySelector('#loginHint').textContent = '验证码已发送至 ' + email + '，10 分钟内有效。';
    document.querySelector('#codeField').classList.remove('is-hidden');
    if (loginDialog.open) otpInput.focus();
  } catch (error) {
    if (error.retryAfter) codeCooldowns.set(email, Date.now() + error.retryAfter * 1000);
    if (revision === loginRevision) formError.textContent = error.message;
  } finally {
    if (revision === loginRevision) { loginBusy = false; updateLoginControls(); }
  }
}

loginForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (loginBusy || !validLoginEmail()) return;
  if (!awaitingCode) { await requestLoginCode(); return; }
  if (!/^[0-9]{6}$/.test(otpInput.value.trim())) {
    formError.textContent = '请输入 6 位验证码';
    otpInput.setAttribute('aria-invalid', 'true');
    otpInput.focus();
    return;
  }
  const revision = loginRevision;
  loginBusy = 'verifying';
  formError.textContent = '';
  updateLoginControls();
  try {
    const data = await api('/api/auth/verify', {
      method: 'POST',
      body: JSON.stringify({email: emailInput.value.trim(), code: otpInput.value.trim(), remember: document.querySelector('#rememberMe').checked}),
    });
    if (revision === loginRevision) {
      if (loginDialog.open && document.querySelector('#acceptTerms').checked) loginSurveyConsent?.accept();
      await enterApp(data);
    }
  } catch (error) {
    if (revision === loginRevision) {
      formError.textContent = error.message;
      otpInput.setAttribute('aria-invalid', 'true');
    }
  } finally {
    if (revision === loginRevision) { loginBusy = false; updateLoginControls(); }
  }
});

document.querySelector('#resendCode').addEventListener('click', requestLoginCode);
document.querySelector('#changeLoginEmail').addEventListener('click', () => {
  loginRevision++;
  resetLoginCode();
  emailInput.focus();
});
emailInput.addEventListener('input', () => {
  formError.textContent = '';
  emailInput.removeAttribute('aria-invalid');
  updateLoginControls();
});
otpInput.addEventListener('input', () => {
  otpInput.value = otpInput.value.replace(/[^0-9]/g, '').slice(0, 6);
  otpInput.removeAttribute('aria-invalid');
});

function reviewProfileText(experience, lookingFor) {
  document.querySelector('#offerReview').value = experience;
  const question = document.querySelector('#askReview');
  if (!question.value.trim()) question.value = lookingFor;
  if (question.value.trim()) document.querySelector('#profileQuestionNotes').open = true;
  document.querySelector('#introStep').classList.add('is-hidden');
  document.querySelector('#intentReview').classList.remove('is-hidden');
}

async function parseProfileIntro() {
  const text = profileForm.profileIntro.value.trim();
  const {profile} = await api('/api/talk/preview-intro', {method:'POST', body:JSON.stringify({text})});
  reviewProfileText(profile.experience, profile.looking_for);
}

document.querySelector('#parseProfileIntro').onclick = async event => {
  const button = event.currentTarget;
  const next = document.querySelector('#profileSubmit');
  if (next.disabled) return;
  button.disabled = true;
  next.disabled = true;
  try {
    await parseProfileIntro();
    profileError.textContent = '';
    document.querySelector('#offerReview').focus();
  } catch (error) { profileError.textContent = error.message; }
  finally { button.disabled = false; next.disabled = false; }
};
document.querySelector('#editMatchTags').onclick = showArchive;

profileForm.addEventListener('submit', async event => {
  event.preventDefault();
  profileError.textContent = '';
  const submit = document.querySelector('#profileSubmit');
  if (submit.disabled) return;
  submit.disabled = true;
  try {
    const intro = profileForm.profileIntro.value.trim();
    if (onboardingTags.step === 'offer') {
      if (intro && document.querySelector('#intentReview').classList.contains('is-hidden')) {
        try { await parseProfileIntro(); }
        catch { reviewProfileText(intro, ''); }
      }
      onboardingTags.go('seek');
      return;
    }
    const draft = {
      ...onboardingTags.value(), intro,
      experience:document.querySelector('#offerReview').value.trim(),
      looking_for:document.querySelector('#askReview').value.trim(),
      ask_scope:document.querySelector('#allowPoolAsk').checked ? 'pool' : 'matches',
      content_confirmed:document.querySelector('#profileContentConsent').checked,
    };
    if (!draft.tags.length && !draft.learn_tags.length && draft.target_mode !== 'open' && Math.max(draft.experience.length, draft.looking_for.length) < 2) {
      profileError.textContent = '选一个标签、选“都可以”，或补充一句经历或问题。';
      return;
    }
    if (!me?.user || window.PingoMatchPreview.has()) {
      await window.PingoMatchPreview.start(draft, {notes:document.querySelector('#profileNotes').open,
        question:document.querySelector('#profileQuestionNotes').open, offsets:onboardingTags.scrollPositions()});
      return;
    }
    if (!draft.content_confirmed) {
      profileError.textContent = '请先确认这份资料的展示范围。';
      document.querySelector('#profileContentConsent').focus();
      return;
    }
    me = await api('/api/me/onboard', {method:'POST',body:JSON.stringify(draft)});
    formOwner = undefined;
    await window.PingoJobs.navigate('matches',true);
  } catch (error) { profileError.textContent = error.message; }
  finally { submit.disabled = false; }
});

archiveForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  archiveError.textContent = '';
  const submit = document.querySelector('#archiveSubmit');
  if (submit.disabled) return;
  if (archiveTags.step === 'offer') {
    archiveTags.go('seek');
    return;
  }
  submit.disabled = true;
  try {
    me = await api('/api/me', {
      method: 'PATCH',
      body: JSON.stringify({
        name: archiveForm.archiveName.value.trim(),
        role: archiveForm.archiveRole.value.trim(),
        city: archiveForm.archiveCity.value.trim(),
        grade: archiveForm.archiveGrade.value.trim(),
        major: archiveForm.archiveMajor.value.trim(),
        school: archiveForm.archiveSchool.value.trim(),
        experience: archiveForm.archiveExperience.value.trim(),
        looking_for: archiveForm.archiveLooking.value.trim(),
        ask_scope: document.querySelector('#archiveAskScope').value,
        prefer_same_city: archiveForm.archiveSameCity.checked,
        ...archiveTags.value(),
        skills: archiveForm.archiveExperience.value.trim().slice(0, 80),
        wants: archiveForm.archiveLooking.value.trim().slice(0, 80),
      }),
    });
    await window.PingoJobs.navigate('matches', true);
    showToast('档案已保存');
  } catch (error) {
    archiveError.textContent = error.message;
  } finally { submit.disabled = false; }
});


document.querySelector('#brandButton').addEventListener('click', () => { window.PingoTalk.clearSearch(); window.PingoJobs.navigate('home'); });
matchesTab.addEventListener('click', () => setResultsView('matches'));
exploreTab.addEventListener('click', () => setResultsView('explore'));

document.querySelector('#aboutButton').addEventListener('click', () => {
  openSheet('<img class="brand-dialog-mark" alt="" src="assets/pingo-mascot.webp"><h2 id="sheetTitle">拼个实习怎么玩</h2>' +
    '<p class="community-lead">你刚踩过的一个坑，可能正是另一个人开口想问的事。</p>' +
    '<p>先看看大家在哪家公司、哪个业务做过什么。对一个人的经历感兴趣，就私信约聊，商量线上聊或喝杯咖啡。也可以点“匹配搭子”，按经历找人。收藏和推荐的人都会保存在“我的搭子”。</p>' +
    '<section class="community-pact" aria-labelledby="pactTitle"><h3 id="pactTitle">我们的社区公约</h3><dl>' +
    '<dt>讲你亲手做过的那一段</dt><dd>说说当时卡在哪里、你试了什么。不确定的地方，直接说“不知道”就好。</dd>' +
    '<dt>带走经验，也留下一点经验</dt><dd>像做开源项目一样，把别人能复用的方法写下来。后来试出了新办法，欢迎回来补一句。</dd>' +
    '<dt>先问一句“你方便吗”</dt><dd>你可以只回一次，也可以婉拒。聊到公开资料时记得注明出处。转述私聊、发简历或截图前，先问本人。请把联系方式和未公开的业务细节留在广场之外。</dd></dl></section>' +
    '<button id="closeBrandInfo" class="primary-button">回去逛逛</button>');
  document.querySelector('#closeBrandInfo').onclick = closeSheet;
});

document.querySelector('#privacyButton').addEventListener('click', () => {
  openSheet('<h2 id="sheetTitle">隐私说明</h2><p>注册成员向游客公开的话题仍使用化名。本人署名卡和授权群友卡展示称呼、公司及任职自述，不公开联系方式。已登录成员还能看到明确开放给成员的昵称和项目经历。你可以收起公开话题，也可以在“我的档案”调整成员可见范围。岗位自述经审核匿名展示，具体经历仍可能让熟人识别你。</p><p>邀请和聊天仅双方可见，站内聊天不公开邮箱。在岗位里主动报名后，会向浏览者展示你的昵称和该意愿，可随时撤回。聊后记录仅自己可见。主动分享的问题链接可供持有链接的人阅读。</p>');
});

avatarButton.addEventListener('click', () => {
  const user = me?.user || {};
  openSheet(`
    <h2 id="sheetTitle">${escapeHtml(user.email || '当前用户')}</h2>
    <p>${escapeHtml(user.looking_for || '在我的档案里补充项目经历和想请教的问题。')}</p>
    <div class="code-box"><span>我的邀请码</span><strong id="accountReferralCode">${escapeHtml(user.referral_code || '—')}</strong><button class="text-button" id="copyAccountReferral" type="button">复制</button></div>
    <button class="primary-button" id="editProfileButton"><span>我的档案</span><span class="arrow">→</span></button>
    ${me?.is_data_admin ? '<button class="text-button" id="openImportConsole" style="margin-top:12px;width:100%;">内容管理</button>' : ''}
    <button class="text-button" id="deleteAccountButton" style="margin-top:12px;width:100%;color:#a33;">注销并删除账户</button>
    <button class="text-button" id="logoutButton" style="margin-top:12px;width:100%;">退出账户</button>
  `);
  document.querySelector('#editProfileButton').addEventListener('click', () => {
    closeSheet();
    if (user.profile_complete) showArchive();
    else window.PingoJobs.navigate('matches');
  });
  document.querySelector('#copyAccountReferral')?.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(user.referral_code); showToast('邀请码已复制'); }
    catch { showToast('可长按或选中邀请码复制'); }
  });
  document.querySelector('#openImportConsole')?.addEventListener('click', () => { window.location.href = '/imports'; });
  document.querySelector('#deleteAccountButton').addEventListener('click', () => {
    openSheet(`
      <h2 id="sheetTitle">确认注销并删除账户？</h2>
      <p>档案、会话、匹配记录和联系请求将从平台删除。该操作无法撤销。</p>
      <button class="primary-button" id="confirmDeleteAccount"><span>确认永久删除</span><span class="arrow">→</span></button>
      <button class="text-button" id="cancelDeleteAccount" style="margin-top:12px;width:100%;">取消</button>
    `);
    document.querySelector('#cancelDeleteAccount').addEventListener('click', closeSheet);
    document.querySelector('#confirmDeleteAccount').addEventListener('click', async () => {
      try {
        await api('/api/me', { method: 'DELETE' });
        me = null;
        matches = [];
        closeSheet();
        window.PingoJobs?.signedOut();
        showToast('账户与平台数据已删除');
      } catch (error) {
        showToast(error.message);
      }
    });
  });
  document.querySelector('#logoutButton').addEventListener('click', async () => {
    try {
      await api('/api/auth/logout', { method: 'POST' });
    } catch {
      /* ignore */
    }
    setAuth('');
    me = null;
    matches = [];
    awaitingCode = false;
    closeSheet();
    window.PingoJobs?.signedOut();
  });
});

document.querySelector('#shareQuestionFromMatches').addEventListener('click', () => window.PingoTalk.shareFromProfile());

memberSearch.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadMembers, 180);
});
document.querySelectorAll('#filterRow .filter-chip').forEach((chip) => {
  chip.addEventListener('click', () => {
    activeFilter = chip.dataset.filter;
    document.querySelectorAll('#filterRow .filter-chip').forEach((item) => item.classList.toggle('is-active', item === chip));
    loadMembers();
  });
});

[filterCity, filterGrade, filterMajor].forEach((select) => {
  select.addEventListener('change', loadMembers);
});

document.querySelector('#closeSheet').addEventListener('click', closeSheet);
sheetBackdrop.addEventListener('click', closeSheet);
document.addEventListener('keydown', (event) => {
  if (infoSheet.classList.contains('is-hidden')) return;
  if (event.key === 'Escape') closeSheet();
  if (event.key === 'Tab') {
    const focusable = [...infoSheet.querySelectorAll('button, textarea, input, select, a[href], [tabindex]:not([tabindex="-1"])')].filter((el) => !el.disabled);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
});

document.addEventListener('DOMContentLoaded', async function boot() {
  clearLocalAuth();
  const params = new URLSearchParams(window.location.search);
  const invite = params.get('code') || params.get('invite');
  if (invite && !inviteInput.value) inviteInput.value = invite;
  const initialView = window.PingoJobs.navigate(window.PingoJobs.firstView);
  api('/api/config').then(config => {
    if (!me?.pool) renderPoolRally(config.pool);
    setInterval(renderCountdown, 30000);
  }).catch(() => renderPoolRally(pool));
  // Browsing starts immediately, even if the session or email service is unavailable.
  const session = await api('/api/me').catch(() => null);
  await initialView;
  if (session && !me?.user) await enterApp(session);

});
