/* The same two-sided selector is used on first match and when editing a saved profile. */
(() => {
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
      this.groupIndex = 0;
      this.expanded = false;
      this.showPicked = {offer:false, seek:false};
      root.addEventListener('click', event => this.click(event));
    }

    async set(profile = {}, groupIndex = 0, expanded = false) {
      this.offer = new Set(profile.tags || []);
      this.seek = new Set(profile.learn_tags || []);
      this.mode = profile.target_mode || 'topics';
      this.showPicked = {offer:false, seek:false};
      this.groupIndex = groupIndex;
      this.expanded = expanded;
      if (!this.catalog) {
        this.root.textContent = '正在读取项目标签…';
        try { this.catalog = await catalog(); }
        catch {
          this.root.innerHTML = '<p class="tag-load-error" role="status">标签暂时没有加载出来。 <button type="button" class="talk-link" data-action="retry">重新读取</button></p>';
          return;
        }
      }
      for (const side of ['offer','seek']) {
        this[side] = new Set([...this[side]].map(tag => Object.hasOwn(this.catalog.legacy, tag) ? this.catalog.legacy[tag] : tag));
      }
      this.render();
    }

    value() {
      return {tags:[...this.offer], learn_tags:[...this.seek], target_mode:this.mode};
    }

    click(event) {
      const b = event.target.closest('button');
      if (!b || !this.root.contains(b)) return;
      const {action, side, tag} = b.dataset;
      switch (action) {
        case 'retry': this.set(this.value()); return;
        case 'group': this.groupIndex = Number(b.dataset.index); this.expanded = false; break;
        case 'more': this.expanded = !this.expanded; break;
        case 'picked': this.showPicked[side] = !this.showPicked[side]; break;
        case 'clear-group':
          this.catalog.groups[this.groupIndex].options.forEach(tag => this.seek.delete(tag));
          this.mode = this.seek.size ? 'tags' : 'open';
          break;
        case 'open':
          this.mode = this.mode === 'open' ? 'topics' : 'open';
          this.seek.clear();
          break;
        case 'tag':
        case 'remove': {
          const tags = this[side];
          if (action === 'remove' || tags.has(tag)) tags.delete(tag); else tags.add(tag);
          if (side === 'seek') this.mode = tags.size ? 'tags' : 'topics';
          break;
        }
        default: return;
      }
      this.render(b);
    }

    column(side, name, choices) {
      const selected = this[side];
      const esc = escapeHtml;
      const chips = choices.map(tag => '<button type="button" class="project-chip" data-action="tag" data-side="' + side +
        '" data-tag="' + esc(tag) + '" aria-pressed="' + selected.has(tag) + '">' + esc(tag) + '</button>').join('');
      let summary = '';
      if (selected.size) {
        summary = '<button type="button" class="picked-toggle" data-action="picked" data-side="' + side +
          '" aria-expanded="' + this.showPicked[side] + '">已选 ' + selected.size + ' 项 <span aria-hidden="true">' +
          (this.showPicked[side] ? '▴' : '▾') + '</span></button>';
        if (!this.showPicked[side]) {
          const preview = [...selected].slice(0, 4).join('、');
          summary += '<p class="picked-preview">' + esc(preview) + (selected.size > 4 ? '…' : '') + '</p>';
        }
        if (this.showPicked[side]) summary += '<div class="picked-chips">' + [...selected].map(tag =>
          '<button type="button" data-action="remove" data-side="' + side + '" data-tag="' + esc(tag) +
          '" aria-label="移除' + esc(tag) + '">' + esc(tag) + ' ×</button>').join('') + '</div>';
      }
      const group = this.catalog.groups[this.groupIndex];
      const selectedHere = side === 'seek' && group.options.some(tag => selected.has(tag));
      const clearGroup = selectedHere ? '<button type="button" class="clear-facet" data-action="clear-group" data-side="seek">不限' +
        esc(group.name) + '</button>' : '';
      const open = side === 'seek' ? '<div class="open-row"><button type="button" class="open-preference" data-action="open" aria-pressed="' +
        (this.mode === 'open') + '">都可以</button><small>不限全部分类</small></div>' : '';
      return '<section class="project-side ' + side + '" role="group" aria-label="' + name + '"><h3>' + name + '</h3>' +
        '<div class="project-options">' + chips + '</div>' + clearGroup + open + summary + '</section>';
    }

    render(previous) {
      const groups = this.catalog.groups;
      const group = groups[this.groupIndex];
      const tabs = groups.map((g, index) => {
        const used = g.options.some(tag => this.offer.has(tag) || this.seek.has(tag));
        return '<button type="button" class="facet-button" data-action="group" data-index="' + index +
          '" aria-pressed="' + (this.groupIndex === index) + '">' + escapeHtml(g.name) +
          (used ? '<span class="facet-dot" aria-label="已选"></span>' : '') + '</button>';
      }).join('');
      const choices = this.expanded ? group.options : group.options.filter((tag, i) => i < 6 || this.offer.has(tag) || this.seek.has(tag));
      const more = choices.length < group.options.length || this.expanded;
      this.root.innerHTML = '<div class="project-facets" role="group" aria-label="标签分类">' + tabs + '</div>' +
        '<div class="project-columns">' + this.column('offer','我做过的项目', choices) + this.column('seek','我想找的人', choices) + '</div>' +
        (more ? '<button type="button" class="more-project-tags" data-action="more" aria-expanded="' + this.expanded + '">' +
          (this.expanded ? '收起' : '展开全部 ' + group.options.length + ' 个') + group.name + '标签</button>' : '');
      if (!previous) return;
      const buttons = [...this.root.querySelectorAll('button')];
      const next = buttons.find(b => ['action','tag','side','index'].every(key => b.dataset[key] === previous.dataset[key])) ||
        buttons.find(b => b.dataset.action === 'tag' && b.dataset.side === previous.dataset.side);
      next?.focus({preventScroll:true});
    }
  }
  window.ProjectTagPicker = ProjectTagPicker;
})();
