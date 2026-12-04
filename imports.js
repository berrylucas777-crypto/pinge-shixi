const sourceName = document.querySelector('#sourceName');
const sourceFormat = document.querySelector('#sourceFormat');
const sourceContent = document.querySelector('#sourceContent');
const importError = document.querySelector('#importError');
const importPreview = document.querySelector('#importPreview');
const normalizedRows = document.querySelector('#normalizedRows');
const previewCount = document.querySelector('#previewCount');
const previewSkipped = document.querySelector('#previewSkipped');
const batchRows = document.querySelector('#batchRows');

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[char]));
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || '请求失败，请稍后重试');
  return data;
}

async function loadBatches() {
  try {
    const data = await request('/api/admin/imports/batches');
    const batches = data.batches || [];
    batchRows.innerHTML = batches.length ? batches.map((batch) => `
      <article class="import-batch"><strong>${escapeHtml(batch.source_name)}</strong><span>${escapeHtml(batch.source_format)} · 写入 ${batch.imported_count} 条${batch.skipped_count ? `，跳过 ${batch.skipped_count} 条` : ''}</span><small>${escapeHtml(batch.imported_by)} · ${escapeHtml(batch.created_at)} UTC</small></article>
    `).join('') : '<p class="review-empty">还没有同步记录。</p>';
  } catch (error) {
    batchRows.innerHTML = `<p class="form-error">${escapeHtml(error.message === '请先登录' ? '请先在产品首页登录资料管理员账号。' : error.message)}</p>`;
  }
}

document.querySelector('#previewImport').addEventListener('click', async () => {
  importError.textContent = '';
  try {
    const data = await request('/api/admin/imports/preview', {
      method: 'POST',
      body: JSON.stringify({ source_name: sourceName.value.trim(), source_format: sourceFormat.value, content: sourceContent.value }),
    });
    normalizedRows.value = JSON.stringify(data.rows, null, 2);
    previewCount.textContent = `${data.rows.length} 条待导入`;
    previewSkipped.textContent = data.skipped_count ? `已跳过 ${data.skipped_count} 条空白或不完整资料` : '';
    importPreview.classList.remove('is-hidden');
  } catch (error) {
    importError.textContent = error.message;
  }
});

document.querySelector('#commitImport').addEventListener('click', async (event) => {
  importError.textContent = '';
  if (!document.querySelector('#importConsent').checked) {
    importError.textContent = '请先确认资料的授权状态';
    return;
  }
  let rows;
  try {
    rows = JSON.parse(normalizedRows.value);
  } catch (_) {
    importError.textContent = '确认资料不是有效 JSON，请检查后再提交';
    return;
  }
  event.currentTarget.disabled = true;
  try {
    const data = await request('/api/admin/imports/commit', {
      method: 'POST',
      body: JSON.stringify({ source_name: sourceName.value.trim(), source_format: sourceFormat.value, consent_confirmed: true, rows }),
    });
    importError.textContent = `已写入 ${data.imported_count} 条资料${data.skipped_count ? `，跳过 ${data.skipped_count} 条` : ''}`;
    importPreview.classList.add('is-hidden');
    sourceContent.value = '';
    await loadBatches();
  } catch (error) {
    importError.textContent = error.message;
  } finally {
    event.currentTarget.disabled = false;
  }
});

document.querySelector('#refreshBatches').addEventListener('click', loadBatches);
loadBatches();

async function loadExperiences() {
  const region = document.querySelector('#experienceReviewRows');
  try {
    const status = document.querySelector('#experienceStatus').value;
    const data = await request('/api/admin/job-experiences?status=' + encodeURIComponent(status));
    region.innerHTML = data.experiences.length ? data.experiences.map(row =>
      '<article class="experience-entry"><div class="experience-meta"><strong>' + escapeHtml((row.kind === 'interview' ? '面经' : '工作经历') + ' · ' + row.company + ' · ' + row.role_title) + '</strong><span>' + row.year + ' 年 · ' + escapeHtml(row.category) + '</span></div>' +
      '<p class="experience-body">' + escapeHtml(row.body) + '</p>' +
      '<p class="experience-muted">' + row.reports.map(r => escapeHtml(r.reason) + ' × ' + r.n).join('；') + '</p>' +
      '<button class="text-button" data-review-id="' + row.id + '" data-status="published">通过并公开</button> ' +
      '<button class="text-button" data-review-id="' + row.id + '" data-status="rejected">不公开 / 下架</button></article>'
    ).join('') : '<p class="experience-muted">没有此状态的经历。</p>';
    region.querySelectorAll('[data-review-id]').forEach(button => button.onclick = async () => {
      if (!window.confirm(button.dataset.status === 'published' ? '确认内容适合公开？这不代表已核验任职。' : '确认不公开或下架这条内容？')) return;
      button.disabled = true;
      try {
        await request('/api/admin/job-experiences/' + button.dataset.reviewId, {method:'PATCH', body:JSON.stringify({status:button.dataset.status})});
        await loadExperiences();
      } catch (error) { button.disabled = false; region.insertAdjacentHTML('afterbegin', '<p role="alert">' + escapeHtml(error.message) + '</p>'); }
    });
  } catch (error) {
    region.innerHTML = '<p class="form-error">' + escapeHtml(error.message === '请先登录' ? '请先在产品首页登录资料管理员账号。' : error.message) + '</p>';
  }
}
document.querySelector('#experienceStatus').onchange = loadExperiences;
document.querySelector('#refreshExperiences').onclick = loadExperiences;
loadExperiences();

async function loadArchiveFlags() {
  const box = document.querySelector('#archiveFlags');
  try {
    const {cards} = await request('/api/admin/archive-cards');
    box.innerHTML = cards.map(c => '<article class="experience-entry"><strong>' + escapeHtml(c.offer || c.seek) +
      '</strong><p>' + (c.hidden ? '已撤下' : '待复核') + '</p>' + c.flags.map(f => '<p>' + escapeHtml(f.reason) + ' ' + escapeHtml(f.note) + '</p>').join('') +
      (c.hidden ? '<button data-hide="0">恢复公开</button>' : '<button data-hide="1">撤下此卡</button> <button data-hide="0">保留并结案</button>')
        .replaceAll('data-hide=', 'data-card="' + c.id + '" data-hide=') + '</article>').join('') || '<p>暂无待处理或已撤下的群友卡。</p>';
    box.querySelectorAll('[data-card]').forEach(b => b.onclick = async () => {
      if (!confirm('确认' + b.textContent + '？')) return;
      b.disabled = true;
      try { await request('/api/admin/archive-cards/' + b.dataset.card,{method:'PATCH',body:JSON.stringify({hidden:b.dataset.hide==='1'})}); await loadArchiveFlags(); }
      catch(e) { b.disabled = false; box.insertAdjacentHTML('afterbegin','<p role="alert">' + escapeHtml(e.message) + '</p>'); }
    });
  } catch(e) { box.textContent = e.message; }
}
document.querySelector('#refreshArchiveFlags').onclick = loadArchiveFlags;
loadArchiveFlags();

async function loadPersonRequests() {
  const box = document.querySelector('#personContactRequests');
  box.textContent = '正在读取申请…';
  try {
    const data = await request('/api/admin/person-contact-requests?status=' + document.querySelector('#personContactStatus').value);
    box.innerHTML = data.requests.map(r => '<article class="experience-entry"><h3>' + escapeHtml(r.name) + '</h3><p>' +
      escapeHtml(r.positions.map(p => p.company + ' ' + p.role).join('、')) + '</p><p>申请人 ' + escapeHtml(r.requester_name || r.requester_email) +
      '</p><p>' + escapeHtml(r.message) + '</p><form data-person-request="' + r.id + '">' +
      '<label>处理结果<select name="status"><option value="pending">等待人工获取</option><option value="provided">已取得，提供给申请人</option><option value="unavailable">暂未取得</option></select></label>' +
      '<label>联系渠道<select name="channel"><option value="">请选择</option><option>微信</option><option>邮箱</option><option>小红书</option><option>其他</option></select></label>' +
      '<label>联系方式<input name="contact" maxlength="160"></label><label>给申请人的回复（选填）<textarea name="reply" rows="2" maxlength="400"></textarea></label>' +
      '<label><input type="checkbox" name="consent_confirmed">本人同意把此联系方式提供给这位申请人</label>' +
      '<p role="status"></p><button type="submit">保存并更新申请人可见结果</button></form></article>').join('') || '<p>没有此状态的申请。</p>';
    data.requests.forEach(r => {
      const form = box.querySelector('[data-person-request="' + r.id + '"]');
      if (r.status === 'cancelled') {form.replaceChildren(document.createTextNode('申请已撤回'));return;}
      for(const key of ['status','channel','contact','reply']) form.elements[key].value = r[key];
      form.onsubmit = async e => {
        e.preventDefault(); const submit = form.querySelector('button');
        submit.disabled = true;
        try {
          const values=Object.fromEntries(new FormData(form));
          values.consent_confirmed=form.elements.consent_confirmed.checked;
          await request('/api/admin/person-contact-requests/' + r.id, {method:'PATCH',body:JSON.stringify(values)});
          await loadPersonRequests();
        } catch(error) {form.querySelector('[role=status]').textContent=error.message;submit.disabled=false;}
      };
    });
  } catch(error) {box.textContent=error.message;}
}
document.querySelector('#refreshPersonRequests').onclick=loadPersonRequests;
document.querySelector('#personContactStatus').onchange=loadPersonRequests;
loadPersonRequests();
