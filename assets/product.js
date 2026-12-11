/* The product demo shares navigation, but never sends example invitations. */
(() => {
  const $ = selector => document.querySelector(selector);
  const data = window.PingoDemoData;
  const storageKey = 'pingo.product-demo.v1';
  const ttl = 30 * 60 * 1000;
  const views = ['#landingView', '#requestView', '#demoResultsView'];
  const form = $('#productRequestForm');
  const dialog = $('#productPersonDialog');
  const esc = escapeHtml;
  const icon = name => '<i data-lucide="' + name + '" aria-hidden="true"></i>';
  const icons = () => window.lucide?.createIcons();
  let demand = {direction: 'product', question: '', experience: '', topics: [], city: ''};
  let ready = false, historyRestore = false, timer, revision = 0, dialogTrigger, bodyOverflow;
  let interested = new Set(), invited = new Set();

  function validDemand(value) {
    return value && data.directions.some(item => item.id === value.direction) &&
      ['question', 'experience', 'city'].every(key => typeof value[key] === 'string') &&
      value.question.length <= 600 && value.experience.length <= 1200 && value.city.length <= 40 &&
      Array.isArray(value.topics) && value.topics.every(topic => data.directions.find(item => item.id === value.direction).topics.includes(topic));
  }
  try {
    const stored = JSON.parse(sessionStorage.getItem(storageKey));
    if (stored?.until > Date.now() && stored.until <= Date.now() + ttl && validDemand(stored.demand)) {
      demand = stored.demand;
      ready = stored.ready === true && demand.question.trim().length >= 5;
      interested = new Set((Array.isArray(stored.interested) ? stored.interested : []).filter(id => data.people.some(person => person.id === id)));
      invited = new Set((Array.isArray(stored.invited) ? stored.invited : []).filter(id => data.people.some(person => person.id === id)));
    }
  } catch { /* A blocked storage API does not prevent the demo. */ }

  function save() {
    try { sessionStorage.setItem(storageKey, JSON.stringify({demand, ready, interested: [...interested], invited: [...invited], until: Date.now() + ttl})); }
    catch { /* Keep the draft in memory. */ }
  }
  function readForm() {
    demand.question = form.elements.question.value;
    demand.experience = form.elements.experience.value;
    demand.city = form.elements.city.value;
  }
  function renderChoices() {
    $('#productDirections').innerHTML = data.directions.map(item => '<button type="button" class="product-direction" data-product-direction="' + item.id + '" aria-pressed="' + (demand.direction === item.id) + '">' + icon(item.icon) + esc(item.label) + '</button>').join('');
    const direction = data.directions.find(item => item.id === demand.direction);
    $('#productTopics').innerHTML = direction.topics.map(topic => '<button type="button" class="product-topic" data-product-topic="' + esc(topic) + '" aria-pressed="' + demand.topics.includes(topic) + '">' + icon(demand.topics.includes(topic) ? 'check' : 'plus') + esc(topic) + '</button>').join('');
    icons();
  }
  function fillForm() {
    for (const key of ['question', 'experience', 'city']) form.elements[key].value = demand[key];
    $('#productQuestionCount').textContent = demand.question.length + ' / 600';
    $('#productQuestionError').textContent = '';
    form.elements.question.removeAttribute('aria-invalid');
    renderChoices();
  }
  function chooseScenario(id) {
    demand = {...data.scenarios[id], topics: [...data.scenarios[id].topics]};
    ready = false; save();
    if (!$('#requestView').classList.contains('is-hidden')) {
      fillForm();
      form.elements.question.focus();
    } else window.PingoJobs.navigate('request');
  }
  function interestButton(person) {
    const selected = interested.has(person.id);
    return '<button type="button" class="product-interest" data-product-interest="' + person.id + '" aria-pressed="' + selected + '" aria-label="' + (selected ? '取消' : '标记') + '对' + esc(person.name) + '感兴趣（Demo）" title="' + (selected ? '取消感兴趣' : '感兴趣') + '（Demo）">' + icon('heart') + '</button>';
  }
  function personHead(person) {
    return '<div class="product-person-head"><span class="product-avatar avatar-' + person.color + '" aria-hidden="true">' + esc(person.initial) + '</span><div><h3>' + esc(person.name) + '</h3><p>' + esc(person.role) + ' · ' + esc(person.city) + '</p></div>' + interestButton(person) + '</div>';
  }
  function tagRow(topics, overlap = []) {
    return '<div class="product-tag-row">' + topics.map(topic => '<span class="product-tag' + (overlap.includes(topic) ? ' is-relevant' : '') + '">' + esc(topic) + '</span>').join('') + '</div>';
  }
  function landingPeople() {
    $('#productPeople').innerHTML = ['lin', 'xu', 'song'].map(id => {
      const person = data.people.find(item => item.id === id);
      return '<article class="product-person-card">' + personHead(person) + '<p class="product-person-bio">' + esc(person.bio) + '</p><p class="product-person-project">' + esc(person.project) + '</p>' + tagRow(person.topics) + '<div class="product-card-bottom"><span>' + esc(person.field) + ' · 示例</span><button type="button" class="product-text-action" data-product-person="' + person.id + '">认识一下' + icon('arrow-up-right') + '</button></div></article>';
    }).join('');
    icons();
  }
  function summary() {
    const direction = data.directions.find(item => item.id === demand.direction);
    $('#productDemandSummary').innerHTML = '<span>我的需求 · ' + esc(direction.label) + (demand.city.trim() ? ' · ' + esc(demand.city.trim()) : '') + '</span><p>' + esc(demand.question) + '</p>' + tagRow(demand.topics);
  }
  function results() {
    const candidates = data.match(demand);
    const status = $('#productMatchStatus');
    status.classList.remove('is-loading');
    status.textContent = '为你推荐 ' + candidates.length + ' 位示例搭子 · 按话题相关性' + (demand.city.trim() ? '与城市' : '') + '排序';
    $('#demoResultsTitle').textContent = '这些搭子，值得聊聊。';
    $('#demoResultsSubtitle').textContent = '先看看 TA 的项目，再决定第一句怎么说。';
    $('#productMatchResults').innerHTML = candidates.map(person => '<article class="product-person-card">' + personHead(person) + '<p class="product-person-bio">' + esc(person.bio) + '</p><p class="product-person-project">' + esc(person.project) + '</p>' + tagRow(person.topics, person.overlap) + '<div class="product-match-reason"><span>' + icon('sparkles') + ' 为什么适合聊' + (person.sameCity ? ' · 同城' : '') + '</span><p>' + esc(person.reason) + '</p></div><blockquote class="product-result-opening">“' + esc(person.opening) + '”</blockquote><div class="product-card-bottom"><button type="button" class="product-text-action" data-product-person="' + person.id + '">看项目经历' + icon('arrow-up-right') + '</button><button type="button" class="product-button product-button-small product-button-outline" data-product-invite="' + person.id + '">' + icon(invited.has(person.id) ? 'check' : 'messages-square') + (invited.has(person.id) ? '已演示约聊' : '约聊看看') + '</button></div></article>').join('');
    $('#productMatchResults').setAttribute('aria-busy', 'false');
    $('#productResultActions').classList.remove('is-hidden');
    $('#productRealMatch').disabled = false;
    icons();
  }
  function matchDemo() {
    ready = false; save();
    window.PingoJobs.navigate('demo-results');
  }
  function renderResults() {
    if (demand.question.trim().length < 5) {
      const url = new URL(location.href);
      url.searchParams.set('view', 'request');
      url.searchParams.delete('demo');
      history.replaceState(null, '', url);
      historyRestore = true;
      window.PingoJobs.navigate('request');
      historyRestore = false;
      return;
    }
    summary();
    if (ready) { results(); return; }
    const seq = ++revision;
    $('#demoResultsTitle').textContent = '正在寻找共同话题…';
    $('#demoResultsSubtitle').textContent = '从项目经历和交流话题里，找一位聊得来的搭子。';
    $('#productMatchStatus').innerHTML = '<span class="product-loading-dot" aria-hidden="true"></span>正在匹配示例搭子';
    $('#productMatchStatus').classList.add('is-loading');
    $('#productMatchResults').replaceChildren();
    $('#productMatchResults').setAttribute('aria-busy', 'true');
    $('#productResultActions').classList.add('is-hidden');
    $('#productRealMatch').disabled = true;
    timer = setTimeout(() => {
      if (seq !== revision || $('#demoResultsView').classList.contains('is-hidden')) return;
      ready = true; save(); results();
    }, 650);
  }
  function closePerson() {
    if (!dialog.open) return;
    dialog.close();
    document.body.style.overflow = bodyOverflow;
    if (dialogTrigger?.isConnected && dialogTrigger.getClientRects().length) dialogTrigger.focus({preventScroll: true});
  }
  function openDialog(content) {
    $('#productPersonContent').innerHTML = content;
    icons();
    if (!dialog.open) {
      dialogTrigger = document.activeElement;
      bodyOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      dialog.showModal();
    }
    $('#productPersonClose').focus({preventScroll: true});
  }
  function personDialog(id) {
    const person = data.people.find(item => item.id === id);
    if (!person) return;
    openDialog('<span class="product-eyebrow">项目经历 <span class="product-example-label">示例人物</span></span><div class="product-dialog-heading"><span class="product-avatar avatar-' + person.color + '">' + esc(person.initial) + '</span><div><h2 id="productPersonTitle">' + esc(person.name) + '</h2><p>' + esc(person.role) + ' · ' + esc(person.city) + '</p></div></div><h3>我做过的项目</h3><p>' + esc(person.project) + '</p><h3>可以和你聊聊</h3><p>' + esc(person.detail) + '</p>' + tagRow(person.topics) + '<h3>从这句话开始</h3><p>“' + esc(person.opening) + '”</p><div class="product-dialog-footer"><span>示例人物，不代表真实任职经历。</span><button type="button" class="product-button" data-product-invite="' + person.id + '">' + icon('messages-square') + '体验约聊</button></div>');
  }
  function inviteDialog(id) {
    const person = data.people.find(item => item.id === id);
    if (!person) return;
    const question = demand.question.trim() || person.opening;
    openDialog('<span class="product-eyebrow">一对一交流 <span class="product-example-label">Demo</span></span><h2 id="productPersonTitle">和' + esc(person.name) + '打个招呼</h2><form id="productInviteForm" class="product-invite"><label for="productInviteMessage">你的第一句话</label><textarea id="productInviteMessage" rows="5" maxlength="1600">' + esc('你好，看到你做过' + person.field + '的项目，想请教一下：' + question + '\n方便的时候，想和你线上聊聊。') + '</textarea><p id="productInviteError" class="product-inline-error" role="alert"></p><p class="product-invite-note">这是一条演示邀请，不会发送给真实用户。</p><button class="product-button" type="submit">' + icon('send') + '发送演示邀请</button></form>');
    $('#productInviteForm').onsubmit = event => {
      event.preventDefault();
      if ($('#productInviteMessage').value.trim().length < 5) {
        $('#productInviteError').textContent = '写一句具体的问题再发送吧。';
        $('#productInviteMessage').focus(); return;
      }
      invited.add(id); save();
      if (!$('#demoResultsView').classList.contains('is-hidden') && ready) results();
      openDialog('<div class="product-invite-success"><span class="product-success-mark">' + icon('check') + '</span><span class="product-eyebrow">Demo 体验完成</span><h2 id="productPersonTitle">第一句话，已经准备好了。</h2><p>你已体验和' + esc(person.name) + '约聊的流程。<br>真实邀请需要对方回应，可在“我的搭子”继续交流。</p><p class="product-invite-note">本次未发送消息，也未创建真实对话。</p><button type="button" class="product-button" data-product-close>继续看看搭子' + icon('arrow-right') + '</button></div>');
    };
  }
  function hide() {
    clearTimeout(timer); revision++;
    closePerson();
    views.forEach(selector => $(selector).classList.add('is-hidden'));
    document.body.classList.remove('product-active');
  }
  function show(next) {
    document.body.classList.add('product-active');
    const selector = next === 'home' ? '#landingView' : next === 'request' ? '#requestView' : '#demoResultsView';
    $(selector).classList.remove('is-hidden');
    if (next === 'home') landingPeople();
    if (next === 'request') fillForm();
    if (next === 'demo-results') renderResults();
    if (!$(selector).classList.contains('is-hidden')) {
      window.scrollTo({top: 0, behavior: 'instant'});
      $(selector).querySelector('h1').focus({preventScroll: true});
    }
    icons();
  }
  document.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.hasAttribute('data-product-demo')) chooseScenario('product');
    if (button.dataset.productScenario) chooseScenario(button.dataset.productScenario);
    if (button.dataset.productDirection) {
      readForm(); demand.direction = button.dataset.productDirection;
      demand.topics = []; ready = false; save(); renderChoices();
      $('#productDirections [data-product-direction="' + demand.direction + '"]').focus();
    }
    if (button.dataset.productTopic) {
      const topic = button.dataset.productTopic;
      demand.topics = demand.topics.includes(topic) ? demand.topics.filter(value => value !== topic) : [...demand.topics, topic];
      ready = false; save(); renderChoices();
      [...$('#productTopics').querySelectorAll('button')].find(item => item.dataset.productTopic === topic)?.focus();
    }
    if (button.dataset.productPerson) personDialog(button.dataset.productPerson);
    if (button.dataset.productInvite) inviteDialog(button.dataset.productInvite);
    if (button.hasAttribute('data-product-close')) closePerson();
    if (button.dataset.productInterest) {
      const id = button.dataset.productInterest;
      if (interested.has(id)) interested.delete(id); else interested.add(id);
      save();
      document.querySelectorAll('[data-product-interest="' + id + '"]').forEach(item => {
        const person = data.people.find(person => person.id === id);
        item.setAttribute('aria-pressed', String(interested.has(id)));
        item.setAttribute('aria-label', (interested.has(id) ? '取消' : '标记') + '对' + person.name + '感兴趣（Demo）');
        item.title = (interested.has(id) ? '取消感兴趣' : '感兴趣') + '（Demo）';
      });
    }
  });
  form.addEventListener('input', () => {
    readForm(); ready = false; save();
    $('#productQuestionCount').textContent = demand.question.length + ' / 600';
    if (demand.question.trim().length >= 5) {
      $('#productQuestionError').textContent = '';
      form.elements.question.removeAttribute('aria-invalid');
    }
  });
  form.onsubmit = event => {
    event.preventDefault(); readForm();
    if (demand.question.trim().length < 5) {
      $('#productQuestionError').textContent = '写下至少 5 个字的问题，让搭子知道你想聊什么。';
      form.elements.question.setAttribute('aria-invalid', 'true');
      form.elements.question.focus(); return;
    }
    matchDemo();
  };
  $('#productRematch').onclick = matchDemo;
  $('#productRealMatch').onclick = () => {
    const directionTags = {product: ['产品', '设计'], engineering: ['研发'], growth: ['数据分析', '运营']};
    const topics = [...new Set([...directionTags[demand.direction], ...demand.topics.map(topic => data.tagMap[topic]).filter(Boolean)])];
    window.PingoMatchPreview.start({tags: [], learn_tags: topics, target_mode: 'tags', intro: demand.experience.trim(), experience: demand.experience.trim(), looking_for: demand.question.trim(), ask_scope: 'matches', content_confirmed: false}, {notes: Boolean(demand.experience), question: true});
  };
  $('#productPersonClose').onclick = closePerson;
  dialog.addEventListener('cancel', event => { event.preventDefault(); closePerson(); });
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) closePerson();
  });
  window.addEventListener('popstate', () => {
    const params = new URLSearchParams(location.search);
    const next = params.has('job') ? 'discover' : params.has('ask') ? 'community' : params.has('demo') ? 'request' : params.get('view') || 'home';
    historyRestore = true;
    window.PingoJobs.navigate(['home', 'request', 'demo-results', 'community', 'discover', 'matches', 'talks', 'saved'].includes(next) ? next : 'home');
    historyRestore = false;
  });
  if (new URLSearchParams(location.search).has('demo') && !demand.question) {
    demand = {...data.scenarios.product, topics: [...data.scenarios.product.topics]}; save();
  }
  window.PingoProduct = {show, hide, restoringHistory: () => historyRestore};
  landingPeople();
})();
