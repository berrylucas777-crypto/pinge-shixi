/* Two steps share the same project vocabulary and keep independent answers. */
(() => {
  const groupIcons = new Map([
    ['岗位方向', 'briefcase-business'], ['业务对象', 'users-round'], ['工作重点', 'target'],
    ['技能工具', 'wrench'], ['业务场景', 'layout-grid'], ['项目阶段', 'milestone'],
  ]);
  let catalogRequest;
  function catalog() {
    if (!catalogRequest) {
      catalogRequest = api('/api/talk/project-tags').catch(error => {
        catalogRequest = null;
        throw error;
      });
    }
    return catalogRequest;
  }

  class ProjectTagPicker {
    constructor(root) {
      this.root = root;
      this.form = root.closest('form');
      this.scroller = this.form.querySelector('.survey-scroll');
      this.submit = this.form.querySelector('[type="submit"]');
      this.title = this.form.querySelector('[data-survey-title]');
      root.addEventListener('click', event => this.click(event));
      this.form.querySelector('[data-survey-back]').onclick = () => {
        if (!this.submit.disabled) this.go('offer');
      };
    }

    set(profile = {}, step = 'offer', offsets = {}) {
      this.offer = new Set(profile.tags || []);
      this.seek = new Set(profile.learn_tags || []);
      this.mode = profile.target_mode || 'topics';
      this.step = step;
      this.offsets = {offer: 0, seek: 0, ...offsets};
      this.drawPage();
      if (!this.catalog && !this.loading) this.loadCatalog();
    }

    async loadCatalog() {
      this.loading = true;
      this.loadFailed = false;
      this.drawGroups();
      try {
        this.catalog = await catalog();
      } catch {
        this.loadFailed = true;
      } finally {
        this.loading = false;
      }
      this.drawGroups();
    }

    value() {
      return {tags: [...this.offer], learn_tags: [...this.seek], target_mode: this.mode};
    }

    scrollPositions() {
      return {...this.offsets, [this.step]: this.scroller.scrollTop};
    }

    go(step) {
      this.offsets = this.scrollPositions();
      this.step = step;
      this.form.querySelector('.form-error').textContent = '';
      this.drawPage();
      this.title.focus({preventScroll: true});
    }

    drawPage() {
      const seeking = this.step === 'seek';
      this.form.dataset.step = this.step;
      this.form.querySelectorAll('[data-page]').forEach(el => { el.hidden = el.dataset.page !== this.step; });
      this.title.textContent = seeking ? '我想找的人' : '我做过的项目';
      const page = seeking ? 2 : 1;
      const progress = this.form.querySelector('[role="progressbar"]');
      progress.setAttribute('aria-valuenow', page);
      progress.setAttribute('aria-valuetext', '第 ' + page + ' 步，共 2 步');
      progress.querySelector('[data-survey-progress]').textContent = page + ' / 2';
      this.form.querySelector('[data-survey-prompt]').textContent = seeking
        ? '选你想向对方请教的项目经验，可多选。'
        : '选你愿意分享的经历，可多选，也可直接下一步。';
      this.submit.querySelector('[data-action-label]').textContent = seeking ? this.submit.dataset.finish : '下一步';
      this.drawGroups();
    }

    drawGroups() {
      const open = this.step === 'seek'
        ? '<button type="button" class="survey-any" data-open aria-pressed="false" aria-label="都可以" aria-describedby="' + this.root.id + '-any-hint">' +
          '<strong>都可以</strong><span id="' + this.root.id + '-any-hint">不限对方的项目类型</span><span class="toggle-track" aria-hidden="true"></span></button>'
        : '';
      if (!this.catalog) {
        const status = this.loadFailed
          ? '项目标签暂时无法加载。 <button type="button" class="talk-link" data-retry>重新读取</button>'
          : '正在读取项目标签…';
        this.root.innerHTML = open + '<p role="status">' + status + '</p>';
        this.updateSelection();
        this.scroller.scrollTop = this.offsets[this.step];
        return;
      }
      const selected = this[this.step];
      for (const tag of [...selected]) {
        if (Object.hasOwn(this.catalog.legacy, tag)) {
          selected.delete(tag);
          selected.add(this.catalog.legacy[tag]);
        }
      }
      const groups = this.catalog.groups;
      const offered = new Set(groups.flatMap(group => group.options));
      const saved = [...selected].filter(tag => !offered.has(tag));
      const sections = saved.length ? [...groups, {name: '其他已保存标签', options: saved}] : groups;
      this.root.innerHTML = open + sections.map((group, index) => {
        const name = escapeHtml(group.name);
        const mark = '<span class="survey-group-mark" aria-hidden="true"><i data-survey-icon="' +
          (groupIcons.get(group.name) || 'tag') + '"></i></span>';
        const id = this.root.id + '-group-' + index;
        const clear = this.step === 'seek' && index < groups.length
          ? '<button type="button" class="clear-group" data-clear="' + index + '" aria-label="不限' + name + '" hidden>不限此项</button>'
          : '';
        const chips = group.options.map(tag => {
          const label = escapeHtml(tag);
          return '<button type="button" class="filter-chip project-chip" data-tag="' + label + '" aria-pressed="false"><span>' + label + '</span></button>';
        }).join('');
        return '<section class="survey-group" role="group" aria-labelledby="' + id + '"><div class="group-heading"><h2 id="' +
          id + '">' + mark + name + '</h2>' + clear + '</div><div class="project-options">' + chips + '</div></section>';
      }).join('');
      window.lucide?.createIcons({nameAttr: 'data-survey-icon'});
      this.updateSelection();
      this.scroller.scrollTop = this.offsets[this.step];
    }

    updateSelection() {
      const selected = this[this.step];
      const open = this.step === 'seek' && this.mode === 'open';
      this.root.querySelectorAll('[data-tag]').forEach(b => b.setAttribute('aria-pressed', String(selected.has(b.dataset.tag))));
      this.root.querySelector('[data-open]')?.setAttribute('aria-pressed', String(open));
      this.root.querySelectorAll('[data-clear]').forEach(button => {
        button.hidden = !this.catalog.groups[Number(button.dataset.clear)].options.some(tag => selected.has(tag));
      });
      this.form.querySelector('[data-survey-count]').textContent = open ? '不限方向' : '已选 ' + selected.size + ' 项';
    }

    click(event) {
      const button = event.target.closest('button');
      if (!button || !this.root.contains(button)) return;
      if (button.hasAttribute('data-retry')) {
        this.loadCatalog();
        return;
      }
      const selected = this[this.step];
      if (button.hasAttribute('data-open')) {
        this.mode = this.mode === 'open' ? 'topics' : 'open';
        this.seek.clear();
      } else if (button.hasAttribute('data-clear')) {
        this.catalog.groups[Number(button.dataset.clear)].options.forEach(tag => selected.delete(tag));
        this.mode = selected.size ? 'tags' : 'open';
        button.closest('.survey-group').querySelector('[data-tag]').focus({preventScroll: true});
      } else if (button.hasAttribute('data-tag')) {
        const tag = button.dataset.tag;
        if (selected.has(tag)) selected.delete(tag); else selected.add(tag);
        if (this.step === 'seek') this.mode = selected.size ? 'tags' : 'topics';
      }
      this.updateSelection();
    }
  }

  window.ProjectTagPicker = ProjectTagPicker;
})();
