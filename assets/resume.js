/* A file only becomes draft experience after the owner reviews and confirms it. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  let active;
  function discard() {
    if (!active) return;
    active.controller.abort();
    active.root.remove();
    active = null;
  }
  function open(button) {
    discard();
    const archive = button.closest('form') === archiveForm;
    const picker = archive ? archiveTags : onboardingTags;
    openSheet('<section id="resumeImport"><h2 id="sheetTitle">从简历提取经历</h2>' +
      '<p>提取项目摘要和技能标签。你确认后才填入“我做过的项目”，可以继续修改。</p>' +
      '<form id="resumeSelect"><label for="resumeFile">选择一份简历</label><input id="resumeFile" type="file" accept=".pdf,.docx,.pptx,.txt,.jpg,.jpeg,.png" required>' +
      '<small>支持 PDF、DOCX、PPTX、TXT、JPG 和 PNG，最大 6 MB。扫描 PDF 可用 AI 识别前三页。</small>' +
      '<fieldset><legend>识别方式</legend><label><input type="radio" name="engine" value="basic" checked>基础提取</label>' +
      '<label><input type="radio" name="engine" value="ai" disabled>豆包 AI 识别</label></fieldset>' +
      '<p id="resumePrivacy" class="sheet-note">基础提取在本站服务端完成，不调用外部 AI。本站不保存原文件。</p>' +
      '<small id="resumeAvailability" role="status"></small><button type="submit" id="resumeRead" class="match-start">生成预览</button></form>' +
      '<div id="resumeReview" hidden></div><p id="resumeState" role="status" aria-live="polite"></p></section>');
    const root = $('#resumeImport'), form = $('#resumeSelect',root), selector = $('#resumeFile',root),
      review = $('#resumeReview',root), state = $('#resumeState',root), go = $('#resumeRead',root);
    const controller = new AbortController(); active = {controller,root};
    const valid = () => active?.root === root && root.isConnected && !controller.signal.aborted;
    const ai = form.querySelector('[value="ai"]');
    let choseEngine = false;
    api('/api/resume/options', {signal:controller.signal}).then(opts => {
      if (!valid()) return;
      ai.disabled = !opts.ai_available;
      if (opts.ai_available && !choseEngine) { ai.checked = true; choice(); }
      $('#resumeAvailability').textContent = opts.ai_available ? '' : '本环境仅启用基础提取。';
    }).catch(() => {if (valid()) $('#resumeAvailability').textContent = 'AI 状态暂不可用，仍可基础提取。';});
    function choice() {
      const using = form.elements.engine.value === 'ai';
      $('#resumePrivacy').textContent = using ? '点下方按钮即同意将内容发送给火山方舟的豆包模型。文字会先过滤常见联系方式，图片和扫描 PDF 页面会整张发送，请先遮盖姓名、电话等隐私。本站不保存原件。' :
        '基础提取在本站服务端完成，不调用外部 AI。本站不保存原文件。';
      go.textContent = using ? '同意并用豆包识别' : '生成预览';
    }
    form.addEventListener('change', event => { if (event.target.name === 'engine') choseEngine = true; state.textContent = ''; choice(); });
    form.onsubmit = async event => {
      event.preventDefault();
      const file = selector.files[0], mode = form.elements.engine.value;
      if (!file || go.disabled) return;
      const fmt = file.name.split('.').pop().toLowerCase();
      if (!['pdf','docx','pptx','txt','jpg','jpeg','png'].includes(fmt) || file.size > 6291456 || !file.size) {
        state.textContent = '请选择支持的文件格式，大小应在 6 MB 以内。'; return;
      }
      if (['png','jpg','jpeg'].includes(fmt) && mode !== 'ai') {
        state.textContent = ai.disabled ? '本环境无法识别图片，请上传文字版。' : '图片需要豆包识别。请先遮盖隐私，再选择 AI。';
        return;
      }
      go.disabled = true; state.textContent = '正在整理项目经历…';
      try {
        const data = await api('/api/resume/preview?fmt=' + fmt + '&mode=' + mode, {
          method:'POST', body:file, headers:{'Content-Type':'application/octet-stream'}, signal:controller.signal});
        if (!valid()) return;
        form.hidden = true;
        review.hidden = false; state.textContent = data.notice || '';
        review.innerHTML = '<h3 tabindex="-1">核对提取结果</h3><p class="sheet-note">' + (data.processor === 'ai' ? '豆包 AI' : '基础提取') +
          '生成。去掉不准确的标签，删掉不想分享的细节。</p>' + data.fields.map(group =>
            '<fieldset><legend>' + escapeHtml(group.name) + '</legend><div class="resume-chips">' + group.tags.map(tag =>
              '<button type="button" class="filter-chip" aria-pressed="true" data-resume-tag="' + escapeHtml(tag) + '">' + escapeHtml(tag) + '</button>').join('') +
            '</div></fieldset>').join('') + (!data.tags.length ? '<small>未识别到确定的标签，稍后可手动选。</small>' : '') +
          '<label for="resumeSummary">项目摘要</label><textarea id="resumeSummary" rows="3" maxlength="600"></textarea>' +
          '<p class="sheet-note">保留已经填写的内容，只补充本次确认的摘要和标签。</p>' +
          '<div class="resume-actions"><button type="button" id="resumeReplace" class="talk-link">重新选择</button>' +
          '<button type="button" id="resumeApply" class="match-start">填入我的经历</button></div>';
        const summary = $('#resumeSummary',review); summary.value = data.summary;
        review.querySelector('h3').focus();
        review.querySelectorAll('[data-resume-tag]').forEach(b => b.onclick = () => b.setAttribute('aria-pressed', String(b.getAttribute('aria-pressed') !== 'true')));
        $('#resumeReplace').onclick = () => { review.replaceChildren(); review.hidden = true; form.hidden = false; state.textContent = ''; selector.focus(); };
        $('#resumeApply').onclick = () => {
          const field = $(archive ? '#archiveExperience' : '#offerReview');
          const existing = field.value.trim() || (!archive && !$('#introStep').classList.contains('is-hidden') ? $('#profileIntro').value.trim() : '');
          const addition = summary.value.trim();
          const tags = [...review.querySelectorAll('[data-resume-tag][aria-pressed="true"]')].map(b => b.dataset.resumeTag);
          if (!addition && !tags.length) { state.textContent = '请保留至少一个标签或一句经历。'; return; }
          const merged = existing && addition && !existing.includes(addition) ? existing + '\n' + addition : existing || addition;
          if (merged.length > field.maxLength) { state.textContent = '合并后超过长度限制，请缩短本次摘要。'; return; }
          tags.forEach(t => picker.offer.add(t)); picker.updateSelection();
          if (addition) {
            if (archive) field.value = merged; else reviewProfileText(merged, '');
            $(archive ? '#archiveNotes' : '#profileNotes').open = true;
          }
          closeSheet(); showToast('已填入经历草稿，可继续修改');
        };
      } catch (error) { if (valid()) state.textContent = error.message || '读取失败，请再试一次。'; }
      finally { if (valid()) go.disabled = false; }
    };
  }
  window.PingoResume = {discard};
  document.querySelectorAll('[data-resume-keywords]').forEach(button => button.onclick = () => open(button));
})();
