const CATALOG_URL =
  'https://raw.githubusercontent.com/techmaster2013/nexHTML/main/store/catalog.json';

const grid = document.querySelector('#grid');
const statusEl = document.querySelector('#status');
const search = document.querySelector('#search');
const refreshBtn = document.querySelector('#refreshBtn');
const template = document.querySelector('#cardTemplate');

let packages = [];
const installed = new Set();


function setStatus(text, state = '') {
  statusEl.textContent = text;
  statusEl.className = state;
}


function render() {
  const q = search.value.trim().toLowerCase();

  const visible = packages.filter(app => {
    return [
      app.name,
      app.id,
      app.description,
    ]
      .filter(Boolean)
      .some(value =>
        String(value)
          .toLowerCase()
          .includes(q)
      );
  });

  grid.innerHTML = '';

  if (!visible.length) {
    const empty = document.createElement('div');

    empty.className = 'empty';
    empty.textContent = q
      ? 'no apps found.'
      : 'no apps in the catalog.';

    grid.appendChild(empty);
    return;
  }

  visible.forEach(app => {
    const node =
      template.content.cloneNode(true);

    const card =
      node.querySelector('.card');

    const icon =
      node.querySelector('.icon');

    const title =
      node.querySelector('h2');

    const version =
      node.querySelector('.version');

    const description =
      node.querySelector('.description');

    const action =
      node.querySelector('.action');

    card.dataset.id = app.id;

    icon.textContent =
      app.icon || '◈';

    title.textContent =
      app.name || app.id;

    version.textContent =
      app.version || '';

    description.textContent =
      app.description ||
      'HTML app for nexOS.';

    const isInstalled =
      installed.has(app.id);

    action.textContent =
      isInstalled
        ? 'open'
        : 'install';

    action.classList.toggle(
      'installed',
      isInstalled
    );

    action.addEventListener(
      'click',
      () => {
        if (installed.has(app.id)) {
          location.href =
            `nexstore://open?id=${encodeURIComponent(app.id)}`;
        } else {
          setStatus(
            `installing ${app.name || app.id}…`
          );

          location.href =
            `nexstore://install?id=${encodeURIComponent(app.id)}`;
        }
      }
    );

    if (isInstalled) {
      const uninstall =
        document.createElement('button');

      uninstall.className =
        'ghost uninstall';

      uninstall.textContent =
        'uninstall';

      uninstall.addEventListener(
        'click',
        event => {
          event.stopPropagation();

          setStatus(
            `uninstalling ${app.name || app.id}…`
          );

          location.href =
            `nexstore://uninstall?id=${encodeURIComponent(app.id)}`;
        }
      );

      card.appendChild(uninstall);
    }

    grid.appendChild(node);
  });
}


async function loadCatalog() {
  setStatus('loading catalog…');

  try {
    const response = await fetch(
      `${CATALOG_URL}?t=${Date.now()}`,
      {
        cache: 'no-store',
      }
    );

    if (!response.ok) {
      throw new Error(
        `HTTP ${response.status}`
      );
    }

    const catalog =
      await response.json();

    packages =
      Array.isArray(catalog.packages)
        ? catalog.packages
        : [];

    setStatus(
      `${packages.length} HTML apps`,
      'ok'
    );

    location.href =
      'nexstore://installed';

    render();

  } catch (error) {
    packages = [];

    setStatus(
      `catalog failed: ${error.message}`,
      'bad'
    );

    render();
  }
}


window.nexStoreStatus =
  (message, ok = true) => {
    setStatus(
      message,
      ok ? 'ok' : 'bad'
    );
  };


window.nexStoreSetInstalled =
  ids => {
    installed.clear();

    for (const id of ids || []) {
      installed.add(id);
    }

    render();
  };


search.addEventListener(
  'input',
  render
);


refreshBtn.addEventListener(
  'click',
  () => {
    location.href =
      'nexstore://refresh';
  }
);


loadCatalog();
