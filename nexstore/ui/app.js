// nexStore page. Python owns network, files and state; this file only renders
// window.nexStore.render(state) and sends user actions back. Remote catalog
// text is always inserted with textContent, never as HTML.
'use strict';

const content = document.querySelector('#content');
const search = document.querySelector('#search');
const banner = document.querySelector('#banner');
const bannerText = document.querySelector('#bannerText');
const toast = document.querySelector('#toast');
const rowTemplate = document.querySelector('#rowTemplate');

let state = {status: 'loading', apps: [], busy: {}};
let toastTimer = null;

function post(type, id) {
  const handler = window.webkit?.messageHandlers?.nexstore;
  if (handler) {
    handler.postMessage(JSON.stringify({type, id}));
  }
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(label, onClick, kind = '') {
  const node = el('button', `button ${kind}`.trim(), label);
  node.type = 'button';
  node.addEventListener('click', onClick);
  return node;
}

function formatAge(seconds) {
  if (!seconds) return 'an earlier session';
  const minutes = Math.round((Date.now() / 1000 - seconds) / 60);
  if (minutes < 2) return 'just now';
  if (minutes < 90) return `${minutes} minutes ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 36) return `${hours} hours ago`;
  return new Date(seconds * 1000).toLocaleDateString();
}

function renderBanner() {
  let text = '';
  if (state.status === 'ready' && state.source === 'cache') {
    text = `Offline — showing the catalog from ${formatAge(state.fetchedAt)}. ${state.error || ''}`;
  }
  banner.hidden = !text;
  bannerText.textContent = text.trim();
}

function row(app) {
  const node = rowTemplate.content.firstElementChild.cloneNode(true);
  node.querySelector('.icon').textContent = app.icon || app.name.slice(0, 1).toUpperCase();
  node.querySelector('h3').textContent = app.name;
  const version = app.update && app.installedVersion && app.installedVersion !== app.version
    ? `${app.installedVersion} → ${app.version}` : (app.version || '');
  node.querySelector('.version').textContent = version;
  const description = app.removedFromCatalog
    ? `${app.description || ''} No longer in the catalog; it keeps working but won't get updates.`.trim()
    : (app.description || 'A web app for nexOS.');
  node.querySelector('.description').textContent = description;

  const actions = node.querySelector('.actions');
  const busy = state.busy[app.id];
  if (busy) {
    actions.append(el('span', 'busy', `${busy[0].toUpperCase()}${busy.slice(1)}…`));
    return node;
  }
  if (app.installed) {
    if (app.update) actions.append(button('Update', () => post('update', app.id), 'accent'));
    actions.append(button('Open', () => post('open', app.id), app.update ? '' : 'accent'));
    actions.append(button('Remove', () => {
      if (confirm(`Remove ${app.name}? Its saved data will be deleted.`)) post('uninstall', app.id);
    }, 'quiet'));
  } else {
    actions.append(button('Install', () => post('install', app.id), 'accent'));
  }
  return node;
}

function section(title, apps) {
  if (!apps.length) return null;
  const wrapper = el('section', 'group');
  wrapper.append(el('h2', '', title));
  const list = el('div', 'list');
  apps.forEach(app => list.append(row(app)));
  wrapper.append(list);
  return wrapper;
}

function message(title, detail, retry) {
  const box = el('div', 'message');
  box.append(el('h2', '', title));
  if (detail) box.append(el('p', '', detail));
  if (retry) box.append(button('Try again', () => post('refresh'), 'accent'));
  return box;
}

function render() {
  renderBanner();
  content.replaceChildren();
  if (state.status === 'loading' && !state.apps.length) {
    content.append(message('Loading the catalog…'));
    return;
  }
  if (state.status === 'error') {
    content.append(message("Can't load the nexStore catalog", state.error, true));
    // Installed apps still open without the network.
  }
  const query = search.value.trim().toLowerCase();
  const apps = state.apps.filter(app =>
    !query || [app.name, app.id, app.description].some(v => (v || '').toLowerCase().includes(query)));
  const groups = [
    section('Updates', apps.filter(a => a.installed && a.update)),
    section('Installed', apps.filter(a => a.installed && !a.update)),
    section('Available', apps.filter(a => !a.installed)),
  ].filter(Boolean);
  if (groups.length) {
    content.append(...groups);
  } else if (state.status === 'ready') {
    content.append(message(query ? `No apps match “${search.value.trim()}”` : 'The catalog is empty'));
  }
  if (state.skipped?.length) {
    content.append(el('p', 'note', `${state.skipped.length} catalog entr${state.skipped.length === 1 ? 'y was' : 'ies were'} skipped because they are malformed.`));
  }
}

window.nexStore = {
  render(next) {
    state = Object.assign({apps: [], busy: {}}, next);
    render();
  },
  notify({message: text, ok}) {
    toast.textContent = text;
    toast.classList.toggle('bad', !ok);
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, ok ? 3500 : 8000);
  },
};

search.addEventListener('input', render);
document.querySelector('#refresh').addEventListener('click', () => post('refresh'));
document.querySelector('#bannerRetry').addEventListener('click', () => post('refresh'));
document.addEventListener('keydown', event => {
  if ((event.ctrlKey && event.key === 'f') || (event.key === '/' && document.activeElement !== search)) {
    event.preventDefault();
    search.focus();
  }
});

render();
post('ready');
