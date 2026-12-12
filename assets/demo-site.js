/* Standalone navigation for the public demo; no account or matching API calls. */
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[char]));
}

(() => {
  const views = new Set(['home', 'request', 'demo-results']);
  const info = document.querySelector('#demoSiteInfo');
  let infoTrigger;

  function navigate(next) {
    const destination = views.has(next) ? next : 'home';
    const restoring = window.PingoProduct?.restoringHistory();
    if (!restoring) {
      const url = new URL(location.href);
      url.searchParams.delete('demo');
      if (destination === 'home') url.searchParams.delete('view');
      else url.searchParams.set('view', destination);
      if (url.href !== location.href) history.pushState(null, '', url);
    }
    window.PingoProduct.hide();
    document.querySelectorAll('.workspace-nav [data-destination]').forEach(button => {
      const active = button.dataset.destination === destination;
      button.classList.toggle('is-active', active);
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    window.PingoProduct.show(destination);
  }

  function closeInfo() {
    info.close();
    if (infoTrigger?.isConnected) infoTrigger.focus({preventScroll: true});
  }

  window.PingoJobs = {navigate};
  window.PingoMatchPreview = {
    start() { location.assign('https://shixi.seu-link.fit/?view=matches'); },
  };
  document.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.destination) navigate(button.dataset.destination);
    if (button.id === 'brandButton') navigate('home');
    if (button.id === 'aboutButton') location.assign('about.html');
    if (button.id === 'privacyButton') {
      infoTrigger = button;
      info.showModal();
    }
    if (button.hasAttribute('data-demo-info-close')) closeInfo();
  });
  info.addEventListener('cancel', event => { event.preventDefault(); closeInfo(); });
  info.addEventListener('click', event => {
    if (event.target !== info) return;
    const box = info.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) closeInfo();
  });
  document.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(location.search);
    const destination = params.has('demo') ? 'request' : params.get('view') || 'home';
    // Keep ?demo=1 on the initial page; product.js uses it to prefill a scenario.
    if (params.has('demo')) {
      window.PingoProduct.hide();
      window.PingoProduct.show('request');
      document.querySelectorAll('.workspace-nav [data-destination]').forEach(button => {
        const active = button.dataset.destination === 'request';
        button.classList.toggle('is-active', active);
        if (active) button.setAttribute('aria-current', 'page');
        else button.removeAttribute('aria-current');
      });
    } else navigate(destination);
  });
})();
