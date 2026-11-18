// nexStore page. Python owns network, files, packages and state; this file
// renders window.nexStore.render(state) and sends user actions back. Catalog
// and Flathub text is always inserted with textContent, never as HTML.
'use strict';

const content = document.querySelector('#content');
const search = document.querySelector('#search');
const banner = document.querySelector('#banner');
const toast = document.querySelector('#toast');
const back = document.querySelector('#back');
const badge = document.querySelector('#updateBadge');
const lightbox = document.querySelector('#lightbox');

const SOURCE_LABEL = {flatpak: 'Flathub', deb: 'Debian', web: 'nex web app'};

let state = {status: 'loading', apps: [], categories: [], featured: [], collections: [], busy: {}, progress: {}, web: {}};
let byId = new Map();
let view = {name: 'home'};
let history = [];
let heroIndex = 0;
let heroTimer = null;
let toastTimer = null;
let signature = '';
let actionSlots = [];

function post(type, id) {
  const handler = window.webkit?.messageHandlers?.nexstore;
  if (handler) handler.postMessage(JSON.stringify({type, id}));
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function button(label, onClick, kind = '') {
  const node = el('button', `button ${kind}`.trim(), label);
  node.type = 'button';
  node.addEventListener('click', event => {
    event.stopPropagation();
    onClick();
  });
  return node;
}

// --- icons and actions ---------------------------------------------------------

function icon(app, size = 'md') {
  const box = el('div', `app-icon ${size}`);
  const fallback = () => {
    box.replaceChildren(el('span', 'emoji', app.emoji || app.name.slice(0, 1).toUpperCase()));
    box.classList.add('tile');
  };
  if (app.icon) {
    const img = el('img');
    img.alt = '';
    img.loading = 'lazy';
    img.src = app.icon;
    img.addEventListener('error', fallback, {once: true});
    box.append(img);
  } else {
    fallback();
  }
  return box;
}

function fillActions(slot, app, detail) {
  slot.replaceChildren();
  const busy = state.busy[app.id];
  if (busy) {
    const percent = state.progress[app.id];
    const wrap = el('div', 'progress');
    wrap.append(el('span', 'progress-label', percent !== undefined ? `${busy} ${percent}%` : `${busy}…`));
    const bar = el('div', 'bar');
    const fill = el('div', percent !== undefined ? 'fill' : 'fill indeterminate');
    if (percent !== undefined) fill.style.width = `${percent}%`;
    bar.append(fill);
    wrap.append(bar);
    slot.append(wrap);
    return;
  }
  if (app.installed) {
    if (app.update) slot.append(button('Update', () => post('update', app.id), 'accent'));
    slot.append(button('Open', () => post('open', app.id), app.update ? '' : 'accent'));
    if (detail) {
      slot.append(button('Remove', () => {
        const note = app.source === 'web' ? 'Its saved data will be deleted too.'
          : app.source === 'deb' ? 'This removes the Debian package from the whole system; nexOS asks for your password.'
            : 'Your settings for it stay in your home folder.';
        ask(`Remove ${app.name}?`, note, 'Remove').then(ok => { if (ok) post('uninstall', app.id); });
      }, 'quiet'));
    }
  } else {
    slot.append(button(app.source === 'deb' ? 'Install' : 'Get', () => post('install', app.id), 'accent'));
  }
}

function actionSlot(app, detail = false) {
  const slot = el('div', detail ? 'actions big' : 'actions');
  fillActions(slot, app, detail);
  actionSlots.push({slot, id: app.id, detail});
  return slot;
}

function sourceBadge(app) {
  return el('span', `source ${app.source}`, SOURCE_LABEL[app.source] || app.source);
}

// --- building blocks ------------------------------------------------------------

function card(app) {
  const node = el('article', 'card');
  node.tabIndex = 0;
  node.setAttribute('role', 'button');
  node.setAttribute('aria-label', app.name);
  node.append(icon(app));
  const text = el('div', 'card-text');
  text.append(el('h3', '', app.name));
  text.append(el('p', 'summary', app.summary || ''));
  node.append(text);
  const foot = el('div', 'card-foot');
  foot.append(sourceBadge(app));
  foot.append(actionSlot(app));
  node.append(foot);
  const openDetail = () => go({name: 'detail', id: app.id});
  node.addEventListener('click', openDetail);
  node.addEventListener('keydown', event => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      openDetail();
    }
  });
  return node;
}

function grid(apps) {
  const wrap = el('div', 'grid');
  apps.forEach(app => wrap.append(card(app)));
  return wrap;
}

function row(title, subtitle, apps, more) {
  if (!apps.length) return null;
  const section = el('section', 'row');
  const head = el('div', 'row-head');
  const titles = el('div');
  titles.append(el('h2', '', title));
  if (subtitle) titles.append(el('p', 'muted', subtitle));
  head.append(titles);
  if (more) {
    const link = button('See all  ›', more, 'link');
    head.append(link);
  }
  section.append(head);
  const scroller = el('div', 'scroller');
  scroller.dataset.key = title;
  apps.forEach(app => scroller.append(card(app)));
  section.append(scroller);
  return section;
}

function pageTitle(title, subtitle) {
  const head = el('div', 'page-head');
  head.append(el('h1', '', title));
  if (subtitle) head.append(el('p', 'muted', subtitle));
  return head;
}

function message(title, detail, retry) {
  const box = el('div', 'message');
  box.append(el('h2', '', title));
  if (detail) box.append(el('p', '', detail));
  if (retry) box.append(button('Try again', () => post('refresh'), 'accent'));
  return box;
}

function categoryApps(id) {
  return state.apps.filter(app => app.category === id).sort((a, b) => a.name.localeCompare(b.name));
}

function categoryName(id) {
  return state.categories.find(c => c.id === id)?.name || id;
}

// --- views ---------------------------------------------------------------------------

function hero() {
  const featured = state.featured.map(id => byId.get(id)).filter(Boolean);
  if (!featured.length) return null;
  heroIndex %= featured.length;
  const app = featured[heroIndex];
  const node = el('section', 'hero');
  const shot = app.screenshots?.[0];
  if (shot) node.style.backgroundImage = `linear-gradient(90deg, rgba(18,16,30,0.97) 0%, rgba(18,16,30,0.86) 42%, rgba(18,16,30,0.25) 100%), url("${shot.full}")`;
  const body = el('div', 'hero-body');
  body.append(icon(app, 'lg'));
  body.append(el('span', 'eyebrow', 'Featured'));
  body.append(el('h1', '', app.name));
  body.append(el('p', '', app.summary));
  const buttons = el('div', 'hero-buttons');
  buttons.append(actionSlot(app));
  buttons.append(button('Details', () => go({name: 'detail', id: app.id}), 'ghost'));
  body.append(buttons);
  node.append(body);
  const dots = el('div', 'dots');
  featured.forEach((_, index) => {
    const dot = button('', () => { heroIndex = index; render(true); restartHero(); }, index === heroIndex ? 'dot on' : 'dot');
    dot.setAttribute('aria-label', `Featured ${index + 1}`);
    dots.append(dot);
  });
  node.append(dots);
  node.addEventListener('click', () => go({name: 'detail', id: app.id}));
  return node;
}

function restartHero() {
  clearInterval(heroTimer);
  heroTimer = setInterval(() => {
    if (view.name === 'home' && !search.value.trim()) {
      heroIndex += 1;
      render(true);
    }
  }, 8000);
}

function homeView() {
  const parts = [hero()];
  for (const collection of state.collections) {
    let apps = [];
    let more = null;
    if (collection.apps) apps = collection.apps.map(id => byId.get(id)).filter(Boolean);
    if (collection.category) {
      apps = categoryApps(collection.category);
      more = () => go(collection.category === 'web' ? {name: 'web'} : {name: 'category', id: collection.category});
    }
    parts.push(row(collection.title, collection.subtitle, apps, more));
  }
  return parts;
}

function categoryView(id) {
  return [pageTitle(categoryName(id)), grid(categoryApps(id))];
}

function appsView() {
  const parts = [pageTitle('Apps', 'Everything in nexStore, by category')];
  const chips = el('div', 'chips');
  for (const category of state.categories) {
    if (category.id === 'games') continue;
    const count = categoryApps(category.id).length;
    if (!count) continue;
    const chip = button(`${category.emoji || ''} ${category.name}`.trim(),
      () => go(category.id === 'web' ? {name: 'web'} : {name: 'category', id: category.id}), 'chip');
    chips.append(chip);
  }
  parts.push(chips);
  for (const category of state.categories) {
    if (category.id === 'games' || category.id === 'web') continue;
    parts.push(row(category.name, null, categoryApps(category.id), () => go({name: 'category', id: category.id})));
  }
  return parts;
}

function webView() {
  const parts = [pageTitle('nex Web Apps', 'Small apps from the nexHTML catalog. They open in their own window and work offline.')];
  const web = state.web || {};
  if (web.status === 'loading') parts.push(message('Loading the web app catalog…'));
  if (web.status === 'error') parts.push(message("Can't load the web app catalog", web.error, true));
  parts.push(grid(categoryApps('web')));
  return parts;
}

function libraryView() {
  const installed = state.apps.filter(app => app.installed).sort((a, b) => a.name.localeCompare(b.name));
  const updates = installed.filter(app => app.update);
  const parts = [pageTitle('Library', 'Apps you installed from nexStore')];
  if (updates.length) {
    const head = el('div', 'row-head');
    head.append(el('h2', '', `Updates (${updates.length})`));
    head.append(button('Update all', () => post('updateAll'), 'accent'));
    parts.push(head, grid(updates));
  }
  const system = el('div', 'notice');
  system.append(el('span', '', 'System updates for nexOS (Debian packages and firmware) are installed by Software.'));
  system.append(button('Check for system updates', () => post('systemUpdates')));
  parts.push(system);
  parts.push(el('h2', 'section-title', 'Installed'));
  parts.push(installed.length ? grid(installed) : message('Nothing installed from nexStore yet', 'Apps you get will show up here.'));
  return parts;
}

function detailView(id) {
  const app = byId.get(id);
  if (!app) return [message('This app is no longer available')];
  const parts = [];
  const head = el('section', 'detail-head');
  head.append(icon(app, 'xl'));
  const info = el('div', 'detail-info');
  info.append(el('h1', '', app.name));
  const meta = el('div', 'detail-meta');
  if (app.developer) meta.append(el('span', '', app.developer));
  meta.append(sourceBadge(app));
  if (app.license) meta.append(el('span', 'pill', app.license));
  info.append(meta);
  info.append(el('p', 'detail-summary', app.summary || ''));
  info.append(actionSlot(app, true));
  if (app.source === 'deb' && !app.installed) {
    info.append(el('p', 'hint', 'A Debian package for the whole system: nexOS asks for your password to install it.'));
  }
  if (app.removedFromCatalog) {
    info.append(el('p', 'hint', 'No longer in the catalog; it keeps working but won’t get updates.'));
  }
  head.append(info);
  parts.push(head);

  if (app.screenshots?.length) {
    const shots = el('div', 'shots');
    app.screenshots.forEach(shot => {
      const img = el('img', 'shot');
      img.src = shot.thumb;
      img.alt = shot.caption || `${app.name} screenshot`;
      img.loading = 'lazy';
      img.addEventListener('click', () => openLightbox(shot.full));
      shots.append(img);
    });
    parts.push(shots);
  }

  const about = el('section', 'about');
  about.append(el('h2', '', 'About'));
  if (app.description?.length) {
    let list = null;
    for (const block of app.description) {
      if (block.type === 'li') {
        if (!list) { list = el('ul'); about.append(list); }
        list.append(el('li', '', block.text));
      } else {
        list = null;
        about.append(el('p', '', block.text));
      }
    }
  } else {
    about.append(el('p', 'muted', app.summary || 'No description yet.'));
  }
  parts.push(about);

  const facts = el('dl', 'facts');
  const fact = (label, value) => {
    if (!value) return;
    facts.append(el('dt', '', label));
    const dd = el('dd');
    if (value instanceof Node) dd.append(value); else dd.textContent = value;
    facts.append(dd);
  };
  fact('Source', SOURCE_LABEL[app.source]);
  fact('Category', categoryName(app.category));
  fact('Developer', app.developer);
  fact('License', app.license);
  if (app.homepage) {
    const link = el('a', '', app.homepage.replace(/^https:\/\//, '').replace(/\/$/, ''));
    link.href = app.homepage;
    fact('Website', link);
  }
  if (app.version) fact('Version', app.version);
  parts.push(facts);
  return parts;
}

function searchView(query) {
  const needle = query.toLowerCase();
  const scored = state.apps.map(app => {
    const name = app.name.toLowerCase();
    let score = -1;
    if (name.startsWith(needle)) score = 0;
    else if (name.split(/\s+/).some(word => word.startsWith(needle))) score = 1;
    else if (name.includes(needle)) score = 2;
    else if (`${app.summary} ${app.developer} ${categoryName(app.category)}`.toLowerCase().includes(needle)) score = 3;
    return {app, score};
  }).filter(item => item.score >= 0).sort((a, b) => a.score - b.score || a.app.name.localeCompare(b.app.name));
  const parts = [pageTitle(`Results for “${query}”`)];
  parts.push(scored.length ? grid(scored.map(item => item.app)) : message('No apps found', 'Try another name, or look through the categories.'));
  return parts;
}

// --- rendering ----------------------------------------------------------------------

function currentParts() {
  const query = search.value.trim();
  if (query) return searchView(query);
  switch (view.name) {
    case 'games': return categoryView('games');
    case 'apps': return appsView();
    case 'web': return webView();
    case 'library': return libraryView();
    case 'category': return categoryView(view.id);
    case 'detail': return detailView(view.id);
    default: return homeView();
  }
}

function layoutSignature() {
  // Everything that changes which cards exist or what they show, but not
  // busy/progress/installed state: those are patched in place.
  return JSON.stringify([view, search.value.trim(), heroIndex, state.status, state.web?.status,
    state.apps.map(app => [app.id, app.icon, app.screenshots?.length, app.description?.length, app.summary, app.installed, app.update])]);
}

function render(force = false) {
  byId = new Map(state.apps.map(app => [app.id, app]));
  updateChrome();
  const next = layoutSignature();
  if (!force && next === signature) {
    actionSlots.forEach(({slot, id, detail}) => {
      const app = byId.get(id);
      if (app) fillActions(slot, app, detail);
    });
    return;
  }
  signature = next;
  const scrolls = new Map([...content.querySelectorAll('.scroller')].map(node => [node.dataset.key, node.scrollLeft]));
  actionSlots = [];
  content.replaceChildren();
  if (state.error) content.append(message('Something is wrong with nexStore', state.error));
  if (state.status === 'loading' && !state.apps.length) {
    content.append(message('Loading nexStore…'));
    return;
  }
  content.append(...currentParts().filter(Boolean));
  content.querySelectorAll('.scroller').forEach(node => {
    if (scrolls.has(node.dataset.key)) node.scrollLeft = scrolls.get(node.dataset.key);
  });
}

function updateChrome() {
  const active = search.value.trim() ? '' : (view.name === 'category' ? (view.id === 'games' ? 'games' : 'apps') :
    view.name === 'detail' ? '' : view.name);
  document.querySelectorAll('.nav').forEach(node => node.classList.toggle('active', node.dataset.view === active));
  back.hidden = !history.length;
  const updates = state.apps.filter(app => app.installed && app.update).length;
  badge.hidden = !updates;
  badge.textContent = updates;
  const web = state.web || {};
  const offline = web.status === 'ready' && web.source === 'cache';
  const notes = [];
  if (state.live) notes.push('You are trying nexOS live: apps you get here run from memory and are gone after a restart, and large apps may not fit. Install nexOS to keep them.');
  if (offline) notes.push('Offline: web apps come from the last saved catalog. Flathub and Debian apps need the internet to install.');
  banner.hidden = !notes.length;
  banner.textContent = notes.join(' ');
}

function go(next) {
  history.push({view, query: search.value});
  view = next;
  search.value = '';
  render(true);
  window.scrollTo(0, 0);
}

function goBack() {
  const previous = history.pop();
  if (!previous) return;
  view = previous.view;
  search.value = previous.query || '';
  render(true);
}

// A themed replacement for confirm(), whose WebKit dialog shows the page's file URL.
function ask(title, body, okLabel) {
  const dialog = document.querySelector('#dialog');
  const ok = document.querySelector('#dialogOk');
  const cancel = document.querySelector('#dialogCancel');
  document.querySelector('#dialogTitle').textContent = title;
  document.querySelector('#dialogBody').textContent = body;
  ok.textContent = okLabel;
  dialog.hidden = false;
  cancel.focus();
  return new Promise(resolve => {
    const finish = answer => {
      dialog.hidden = true;
      ok.onclick = cancel.onclick = dialog.onclick = dialog.onkeydown = null;
      resolve(answer);
    };
    ok.onclick = () => finish(true);
    cancel.onclick = () => finish(false);
    dialog.onclick = event => { if (event.target === dialog) finish(false); };
    dialog.onkeydown = event => {
      if (event.key === 'Escape') { event.stopPropagation(); finish(false); }
    };
  });
}

function openLightbox(src) {
  lightbox.querySelector('img').src = src;
  lightbox.hidden = false;
}

window.nexStore = {
  render(next) {
    state = Object.assign({apps: [], categories: [], featured: [], collections: [], busy: {}, progress: {}, web: {}}, next);
    render();
  },
  notify({message: text, ok}) {
    toast.textContent = text;
    toast.classList.toggle('bad', !ok);
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, ok ? 3500 : 9000);
  },
};

document.querySelectorAll('.nav').forEach(node => node.addEventListener('click', () => {
  history = [];
  view = {name: node.dataset.view};
  search.value = '';
  render(true);
  window.scrollTo(0, 0);
}));
back.addEventListener('click', goBack);
search.addEventListener('input', () => render(true));
document.querySelector('#refresh').addEventListener('click', () => post('refresh'));
lightbox.addEventListener('click', () => { lightbox.hidden = true; });
document.addEventListener('keydown', event => {
  if ((event.ctrlKey && event.key === 'f') || (event.key === '/' && document.activeElement !== search)) {
    event.preventDefault();
    search.focus();
  } else if (event.key === 'Escape') {
    if (!document.querySelector('#dialog').hidden) return;
    if (!lightbox.hidden) lightbox.hidden = true;
    else if (search.value) { search.value = ''; render(true); }
    else goBack();
  } else if (event.altKey && event.key === 'ArrowLeft') {
    goBack();
  }
});

restartHero();
render(true);
post('ready');
