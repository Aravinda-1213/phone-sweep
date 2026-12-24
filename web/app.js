const KINDS = ['Photos', 'Recorded videos', 'Downloaded videos', 'Documents', 'Other files'];
const $ = id => document.getElementById(id);
const library = $('library');
let files = new Map(), picked = new Set(), jobs = [], groups = null;
const view = { month: '', kind: '', sort: 'new' };

/* ---------- helpers ---------- */
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.ceil(n / 1e3) + ' KB';
const bytes = list => list.reduce((s, f) => s + f.size, 0);
const count = n => n.toLocaleString() + (n === 1 ? ' file' : ' files');
const isVideo = f => f.kind.includes('videos');
const type = f => f.name.split('.').pop().toUpperCase();
const day = (d, options) => new Date(d + 'T12:00').toLocaleDateString('en-GB', options);
const LOST = { error: 'Phone Sweep is not answering. Check that its black window is still open.' };
const get = url => fetch(url).then(r => r.json()).catch(() => LOST);
const post = (url, body) => fetch(url, { method: 'POST', body: JSON.stringify(body) }).then(r => r.json()).catch(() => LOST);
function toast(text) {
  const t = el('div', { textContent: text });
  $('toasts').append(t);
  setTimeout(() => t.remove(), 7000);
}

/* ---------- what is on screen ---------- */
const free = () => [...files.values()].filter(f => !f.busy);
const inMonth = f => !view.month || f.day.startsWith(view.month);
const ofKind = f => !view.kind || f.kind === view.kind;

function sections() {
  if (groups) {
    return groups.map(g => g.map(i => files.get(i)).filter(f => f && !f.busy)).filter(g => g.length > 1 && ofKind(g[0]))
      .map(g => ({ title: g.length + ' identical copies', files: g, notes: g.map((f, n) => n ? 'Extra copy' : 'Keep this one') }));
  }
  const list = free().filter(f => inMonth(f) && ofKind(f));
  if (view.sort === 'big' || view.sort === 'small') {
    list.sort((a, b) => view.sort === 'big' ? b.size - a.size : a.size - b.size);
    return list.length ? [{ day: view.sort === 'big' ? 'Largest first' : 'Smallest first', dayFiles: list, title: count(list.length) + ', ' + size(bytes(list)), files: list }] : [];
  }
  const days = Map.groupBy(list, f => f.day), out = [];
  const order = [...days.keys()].sort();
  if (view.sort === 'new') order.reverse();
  for (const d of order) {
    let heading = day(d, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    for (const kind of KINDS) {
      const some = days.get(d).filter(f => f.kind === kind);
      if (!some.length) continue;
      out.push({ day: heading, dayFiles: days.get(d), title: `${kind}: ${some.length} (${size(bytes(some))})`, files: some });
      heading = '';
    }
  }
  return out;
}

/* ---------- tiles; kept between redraws so previews do not reload ---------- */
const tiles = new Map();
function tile(f, note) {
  let t = tiles.get(f.id);
  if (!t) {
    const frame = el('button', { className: 'frame', ariaLabel: 'Preview ' + f.name, onclick: () => openViewer(f.id) });
    const sheet = () => el('span', { className: 'sheet', textContent: type(f) });
    if (f.kind === 'Photos') {
      const img = el('img', { loading: 'lazy', alt: '', draggable: false, src: 'thumb/' + f.id });
      img.onerror = () => img.replaceWith(sheet());
      frame.append(img);
    } else frame.append(sheet());
    frame.append(el('span', { className: 'size', textContent: size(f.size) }));
    const box = el('input', { type: 'checkbox', ariaLabel: 'Select ' + f.name, onchange: () => { mark(f.id, box.checked); sync(); } });
    t = el('div', { className: 'tile', title: f.path }, el('label', { className: 'tick' }, box), frame, el('div', { className: 'name' }));
    t.id_ = f.id;
    tiles.set(f.id, t);
    if (isVideo(f)) posters.observe(t);
  }
  const badges = [];
  if (note) badges.push(el('span', { className: 'badge', textContent: note }));
  if (f.saved) badges.push(el('span', { className: 'badge good', textContent: f.saved === 'drive' ? 'In Drive' : 'On laptop' }));
  if (f.error) badges.push(el('span', { className: 'badge bad', textContent: 'Not saved: ' + f.error }));
  t.lastChild.replaceChildren(...badges, f.name);
  return t;
}

/* A still frame for each video. Two at a time, and the player is dropped after, because browsers cap how many can exist. */
const wanted = [];
let loading = 0;
const posters = new IntersectionObserver(es => {
  for (const e of es) {
    const at = wanted.indexOf(e.target);
    if (e.isIntersecting && at < 0) wanted.push(e.target);
    if (!e.isIntersecting && at >= 0) wanted.splice(at, 1);
  }
  nextPoster();
}, { root: library, rootMargin: '300px' });
function nextPoster() {
  while (loading < 2 && wanted.length) {
    const t = wanted.shift();
    posters.unobserve(t);
    loading++;
    const v = el('video', { muted: true, preload: 'auto' });
    const finish = () => { clearTimeout(timer); v.onseeked = v.onerror = null; v.removeAttribute('src'); v.load(); loading--; nextPoster(); };
    const timer = setTimeout(finish, 15000);
    v.onerror = finish;
    v.onloadedmetadata = () => { v.currentTime = Math.min(1, v.duration / 2 || 0); };
    v.onseeked = () => {
      if (v.videoWidth) {
        const c = el('canvas', { width: 400, height: Math.round(400 * v.videoHeight / v.videoWidth) });
        c.getContext('2d').drawImage(v, 0, 0, c.width, c.height);
        t.querySelector('.sheet').replaceWith(c);
      }
      if (isFinite(v.duration)) {
        const s = Math.round(v.duration);
        t.querySelector('.frame').append(el('span', { className: 'len', textContent: '▶ ' + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0') }));
      }
      finish();
    };
    v.src = 'file/' + t.id_;
  }
}

/* ---------- drawing the library, a screenful at a time ---------- */
let drawn = [], order = [], heads = [], source = null;
function allBox(list, text) {
  const box = el('input', { type: 'checkbox', onchange: () => { list.forEach(f => mark(f.id, box.checked)); sync(); } });
  heads.push({ box, ids: list.map(f => f.id) });
  return el('label', { className: 'all' }, text, box);
}
function* draw(list) {
  for (const s of list) {
    if (s.day) library.append(el('div', { className: 'day' }, el('h2', { textContent: s.day }), allBox(s.dayFiles, s.files === s.dayFiles ? 'Select all' : 'Select whole day')));
    const head = el('div', { className: 'group' }, el('h3', { textContent: s.title }));
    if (s.files !== s.dayFiles && !groups) head.append(allBox(s.files, 'Select all'));
    const grid = el('div', { className: 'grid' });
    library.append(head, grid);
    for (const [n, f] of s.files.entries()) {
      const t = tile(f, s.notes?.[n]);
      paint(t);
      grid.append(t);
      drawn.push(t);
      yield;
    }
  }
}
function fill(atLeast = 0) {
  while (source && (drawn.length < atLeast || library.scrollHeight - library.scrollTop - library.clientHeight < 1500)) {
    for (let n = 0; n < 60 && source; n++) if (source.next().done) source = null;
    syncHeads();
  }
}
library.addEventListener('scroll', () => fill());
new ResizeObserver(() => fill()).observe(library);

let redrawLater = false;
function render(stay = false) {
  if (drag?.live) { redrawLater = true; return; }
  const top = library.scrollTop, had = drawn.length, list = sections();
  library.replaceChildren();
  drawn = []; heads = [];
  order = list.flatMap(s => s.files.map(f => f.id));
  source = draw(list);
  if (groups && list.length) library.append(el('div', { className: 'day' }, el('h2', { textContent: 'Duplicates' }), el('span', { className: 'hint', textContent: 'The extra copies are ticked for you. The copy to keep is not.' })));
  if (!list.length) library.append(el('div', { className: 'empty' }, el('b', { textContent: groups ? 'No duplicates here' : 'Nothing here' }), groups ? 'Every file left is one of a kind.' : 'Try another month or show all files.'));
  fill(stay ? had : 0);
  library.scrollTop = stay ? top : 0;
  renderChrome();
  sync();
}
function renderChrome() {
  const all = free(), here = groups ? groups.flat().map(i => files.get(i)).filter(f => f && !f.busy) : all.filter(inMonth);
  $('kinds').replaceChildren(...['', ...KINDS].map(k => el('button', {
    ariaPressed: String(view.kind === k), onclick: () => { view.kind = k; render(); },
  }, k || 'All', el('small', { textContent: here.filter(f => !k || f.kind === k).length.toLocaleString() }))));
  const shown = all.filter(ofKind), months = Map.groupBy(shown, f => f.day.slice(0, 7));
  const most = Math.max(1, ...[...months.values()].map(bytes));
  const row = (month, name, list) => {
    const bar = el('i');
    bar.style.width = (month ? 100 * bytes(list) / most : 100) + '%';
    const b = el('button', { onclick: () => { view.month = month; groups = null; render(); } }, name, el('span', { textContent: size(bytes(list)) }), bar);
    if (!groups && view.month === month) b.setAttribute('aria-current', 'true');
    return b;
  };
  const nodes = [row('', 'All months', shown)];
  let year = '';
  for (const m of [...months.keys()].sort().reverse()) {
    if (m.slice(0, 4) !== year) nodes.push(el('h2', { textContent: year = m.slice(0, 4) }));
    nodes.push(row(m, day(m + '-01', { month: 'long' }), months.get(m)));
  }
  const top = $('months').scrollTop;
  $('months').replaceChildren(...nodes);
  $('months').scrollTop = top;
  $('dups').textContent = groups ? 'Back to all files' : 'Find duplicates';
  $('sort').disabled = !!groups;
}

/* ---------- selection ---------- */
function paint(t) { const on = picked.has(t.id_); t.classList.toggle('on', on); t.querySelector('input').checked = on; }
function mark(id, on) {
  if (on) picked.add(id); else picked.delete(id);
  const t = tiles.get(id);
  if (t) paint(t);
}
function syncHeads() {
  for (const h of heads) {
    const n = h.ids.reduce((s, i) => s + picked.has(i), 0);
    h.box.checked = n === h.ids.length;
    h.box.indeterminate = n > 0 && n < h.ids.length;
  }
}
const chosen = () => [...picked].map(i => files.get(i));
function sync() {
  syncHeads();
  const list = chosen(), seen = new Set(order), hidden = list.filter(f => !seen.has(f.id)).length;
  $('bar').hidden = !list.length;
  $('count').replaceChildren(el('b', { textContent: list.length.toLocaleString() }), ' selected, ' + size(bytes(list)),
    el('small', { textContent: hidden ? hidden + ' of them not in this view' : '' }));
}
function clearPicked() { const old = [...picked]; picked.clear(); old.forEach(i => tiles.has(i) && paint(tiles.get(i))); sync(); }
$('untick').onclick = clearPicked;

/* Drag from a photo or from empty space to select everything the box touches. */
let drag = null;
const place = e => { const r = library.getBoundingClientRect(); return { x: e.clientX - r.left + library.scrollLeft, y: e.clientY - r.top + library.scrollTop }; };
library.addEventListener('dragstart', e => e.preventDefault());
library.addEventListener('pointerdown', e => {
  if (e.button || e.pointerType === 'touch' || e.target.closest('label') || e.clientX - library.getBoundingClientRect().left > library.clientWidth) return;
  drag = { from: place(e), last: e, base: new Set(picked), rects: [] };
});
addEventListener('pointermove', e => {
  if (!drag) return;
  if (!(e.buttons & 1)) return endDrag();
  drag.last = e;
  const p = place(e);
  if (!drag.live) {
    if (Math.hypot(p.x - drag.from.x, p.y - drag.from.y) < 6) return;
    drag.live = true;
    drag.box = el('div', { id: 'lasso' });
    library.append(drag.box);
    requestAnimationFrame(autoScroll);
  }
  stretch();
});
function stretch() {
  const p = place(drag.last), f = drag.from;
  const l = Math.max(0, Math.min(p.x, f.x)), r = Math.min(library.clientWidth, Math.max(p.x, f.x));
  const t = Math.max(0, Math.min(p.y, f.y)), b = Math.min(library.scrollHeight, Math.max(p.y, f.y));
  Object.assign(drag.box.style, { left: l + 'px', top: t + 'px', width: r - l + 'px', height: b - t + 'px' });
  const o = library.getBoundingClientRect();
  while (drag.rects.length < drawn.length) {
    const q = drawn[drag.rects.length].getBoundingClientRect(), x = q.left - o.left, y = q.top - o.top + library.scrollTop;
    drag.rects.push([x, y, x + q.width, y + q.height]);
  }
  drag.rects.forEach((q, n) => {
    const id = drawn[n].id_, on = drag.base.has(id) || (q[0] < r && q[2] > l && q[1] < b && q[3] > t);
    if (on !== picked.has(id)) mark(id, on);
  });
  sync();
}
function autoScroll() {
  if (!drag?.live) return;
  const r = library.getBoundingClientRect(), y = drag.last.clientY, edge = 60;
  const by = y < r.top + edge ? y - r.top - edge : y > r.bottom - edge ? y - r.bottom + edge : 0;
  if (by) { const was = library.scrollTop; library.scrollTop += Math.max(-40, Math.min(40, by / 2)); if (library.scrollTop !== was) stretch(); }
  requestAnimationFrame(autoScroll);
}
function endDrag() {
  if (!drag) return;
  const live = drag.live;
  drag.box?.remove();
  drag = null;
  if (live) {
    // The click that ends a drag must not open a preview.
    const stop = e => { e.stopPropagation(); e.preventDefault(); };
    addEventListener('click', stop, { capture: true, once: true });
    setTimeout(() => removeEventListener('click', stop, { capture: true }));
  }
  if (redrawLater) { redrawLater = false; render(true); }
}
addEventListener('pointerup', endDrag);
addEventListener('pointercancel', endDrag);
addEventListener('blur', endDrag);

/* ---------- toolbar ---------- */
$('sort').onchange = () => {
  const bySize = s => s === 'big' || s === 'small';
  if (bySize($('sort').value) && !bySize(view.sort)) view.month = '';  // the largest files on the whole phone
  view.sort = $('sort').value;
  render();
};
$('dups').onclick = async () => {
  if (groups) { groups = null; return render(); }
  $('dups').disabled = true;
  $('dups').textContent = 'Comparing files…';
  toast('Comparing files on the phone. This can take a few minutes; you can keep working.');
  const res = await get('duplicates');
  $('dups').disabled = false;
  if (res.error) { toast(res.error); return renderChrome(); }
  clearPicked();
  groups = res;
  view.kind = '';
  groups.forEach(g => g.filter(i => files.has(i) && !files.get(i).busy).slice(1).forEach(i => picked.add(i)));
  render();
};

/* ---------- preview ---------- */
let viewing = 0;
function show(id) {
  const f = files.get(id);
  viewing = id;
  const none = () => el('p', {}, el('b', { textContent: type(f) }), 'No preview here. Use "Open on laptop".');
  let node;
  if (f.kind === 'Photos') node = el('img', { src: 'file/' + id, alt: f.name });
  else if (isVideo(f)) node = el('video', { src: 'file/' + id, controls: true, autoplay: true });
  else node = none();
  node.onerror = () => node.replaceWith(none());
  $('stage').replaceChildren(node);
  $('viewName').textContent = f.name;
  $('viewMeta').textContent = [day(f.day, { day: 'numeric', month: 'long', year: 'numeric' }), size(f.size), f.path].join(' · ');
  $('viewPick').textContent = picked.has(id) ? 'Unselect' : 'Select';
  const at = order.indexOf(id);
  $('prev').disabled = at <= 0;
  $('next').disabled = at < 0 || at >= order.length - 1;
}
function step(by) { const id = order[order.indexOf(viewing) + by]; if (files.has(id)) show(id); }
function openViewer(id) { show(id); $('viewer').showModal(); }
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('viewer').onkeydown = e => { if (e.target.tagName !== 'VIDEO' && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) step(e.key === 'ArrowLeft' ? -1 : 1); };
$('viewer').onclose = () => $('stage').replaceChildren();
$('viewPick').onclick = () => { mark(viewing, !picked.has(viewing)); sync(); $('viewPick').textContent = picked.has(viewing) ? 'Unselect' : 'Select'; };
$('viewOpen').onclick = async () => {
  $('viewOpen').disabled = true;
  const res = await post('open/' + viewing);
  $('viewOpen').disabled = false;
  if (res.error) toast(res.error);
};
document.querySelectorAll('[data-close]').forEach(b => { b.onclick = () => b.closest('dialog').close(); });

/* ---------- jobs ---------- */
const active = j => ['waiting', 'running', 'stopping'].includes(j.state);
let polling = false;
async function load() {
  const res = await get('list');
  if (res.error) return toast(res.error);
  files = new Map(res.files.map(f => [f.id, f]));
  for (const i of [...picked]) if (!files.has(i) || files.get(i).busy) picked.delete(i);
  for (const i of tiles.keys()) if (!files.has(i)) tiles.delete(i);
  if (res.storage) {
    $('storage').hidden = false;
    $('free').textContent = size(res.storage.free);
    $('capacity').textContent = size(res.storage.total);
    $('used').style.width = 100 * (1 - res.storage.free / res.storage.total) + '%';
  }
}
function drawJobs() {
  const live = jobs.filter(active).length;
  $('activityToggle').textContent = live ? `Activity (${live})` : 'Activity';
  $('activityToggle').classList.toggle('live', live > 0);
  const open = new Set([...document.querySelectorAll('.job details[open]')].map(d => d.dataset.id));
  $('jobs').replaceChildren(...[...jobs].reverse().map(j => {
    const verb = j.kind === 'drive' ? ['Upload', 'Uploading'] : ['Save', 'Saving'];
    const node = el('div', { className: 'job' }, el('b', { textContent: active(j) ? `${verb[j.state === 'waiting' ? 0 : 1]} ${count(j.total)}` : `${j.saved} of ${count(j.total)} saved` }),
      el('p', { className: 'hint where', textContent: 'To ' + j.label }));
    const at = j.done + j.failed.length;
    if (active(j)) {
      const fill = el('i');
      fill.style.width = 100 * j.done_bytes / (j.bytes || 1) + '%';
      const text = j.state === 'waiting' ? 'Waiting for its turn' : j.state === 'stopping' ? 'Stopping after the files in progress'
        : at >= j.total ? 'Checking the saved files' : `${at} of ${j.total} · ${size(j.done_bytes)} of ${size(j.bytes)}`;
      node.append(el('div', { className: 'meter' }, fill), el('p', { className: 'hint', textContent: text }),
        el('p', { className: 'hint', textContent: j.remove ? 'Then deletes them from the phone' : 'Keeps them on the phone' }));
      if (j.state !== 'stopping') node.append(el('button', { textContent: j.state === 'waiting' ? 'Remove from queue' : 'Stop', onclick: async () => { await post('stop', { id: j.id }); poll(); } }));
    } else {
      const left = j.saved - j.deleted;
      node.append(el('p', { className: 'hint', textContent: (j.state === 'stopped' ? 'Stopped. ' : '') + (j.remove ? `${j.deleted} deleted from the phone.` + (left ? ` ${left} saved but still on the phone.` : '') : 'Kept on the phone.') }));
      if (j.error) node.append(el('p', { className: 'badge bad', textContent: j.error }));
    }
    if (j.failed.length) {
      const d = el('details', { open: open.has(String(j.id)) }, el('summary', { textContent: `${count(j.failed.length)} not saved, still on the phone` }),
        el('ul', {}, ...j.failed.map(f => el('li', { textContent: `${f.name}: ${f.error}` }))));
      d.dataset.id = j.id;
      node.append(d);
    }
    return node;
  }));
  if (!jobs.length) $('jobs').replaceChildren(el('p', { className: 'job hint', textContent: 'Nothing yet. Uploads and saves appear here.' }));
}
async function poll() {
  const res = await get('jobs');
  if (!res.error) {
    const ended = res.filter(j => !active(j) && jobs.some(o => o.id === j.id && active(o)));
    jobs = res;
    drawJobs();
    if (ended.length) {
      await load();
      render(true);
      for (const j of ended) toast(`${j.saved} of ${count(j.total)} saved to ${j.label}.` + (j.deleted ? ` ${j.deleted} deleted from the phone.` : '') + (j.saved < j.total ? ' See Activity for the rest.' : ''));
    }
  }
  if (!polling && jobs.some(active)) {
    polling = true;
    setTimeout(() => { polling = false; poll(); }, 1000);
  }
}
function panel(open) { $('activity').hidden = !open; $('activityToggle').ariaExpanded = String(open); }
$('activityToggle').onclick = () => panel($('activity').hidden);

/* Queued files leave the library at once, so the next choice starts from zero. */
function setAside(ids) { ids.forEach(i => { files.get(i).busy = true; picked.delete(i); }); render(true); }
async function queue(body, message) {
  const ids = [...picked];
  const res = await post('jobs', { ...body, ids });
  if (res.error) { say(message, res.error); return false; }
  setAside(ids);
  ids.forEach(i => tiles.has(i) && paint(tiles.get(i)));
  panel(true);
  poll();
  return true;
}
function say(node, text = '', bad = true) { node.textContent = text; node.classList.toggle('bad', bad && !!text); }
const after = name => document.querySelector(`[name=${name}]:checked`).value === 'remove';
const setAfter = (name, remove) => { document.querySelector(`[name=${name}][value=${remove ? 'remove' : 'keep'}]`).checked = true; nameButtons(); };
function nameButtons() {
  $('driveGo').textContent = after('driveAfter') ? 'Upload, then delete from phone' : 'Upload';
  $('laptopGo').textContent = after('laptopAfter') ? 'Save, then delete from phone' : 'Save';
}
document.querySelectorAll('.after input').forEach(i => { i.onchange = nameButtons; });

/* ---------- laptop ---------- */
$('toLaptop').onclick = async () => {
  $('laptopTitle').textContent = `Save ${count(picked.size)} to this laptop`;
  say($('laptopMsg'));
  const res = await get('laptop');
  if (res.error) return toast(res.error);
  $('laptopFolder').textContent = res.ok.folder;
  setAfter('laptopAfter', res.ok.remove);
  $('laptopDlg').showModal();
};
$('chooseFolder').onclick = async () => {
  $('chooseFolder').disabled = $('laptopGo').disabled = true;
  say($('laptopMsg'), 'Choose a folder in the window that just opened.', false);
  const res = await post('choose-folder');
  $('chooseFolder').disabled = $('laptopGo').disabled = false;
  say($('laptopMsg'), res.error);
  if (res.ok) $('laptopFolder').textContent = res.ok;
};
$('laptopGo').onclick = async () => { if (await queue({ kind: 'laptop', remove: after('laptopAfter') }, $('laptopMsg'))) $('laptopDlg').close(); };

/* ---------- Google Drive ---------- */
let path = [], hasClient = false;
const drive = () => $('drive').value;
async function working(text, work) {
  const parts = [...$('driveDlg').querySelectorAll('button:not([data-close]), select, input:not([type=radio])')];
  say($('driveMsg'), text, false);
  parts.forEach(p => { p.disabled = true; });
  const res = await work();
  parts.forEach(p => { p.disabled = false; });
  say($('driveMsg'), res.error && (res.login ? 'This login has expired. Click "Log in again".' : res.error));
  return res;
}
async function openFolder(p) {
  path = p;
  $('folders').replaceChildren();
  $('crumbs').replaceChildren(...['My Drive', ...p].flatMap((n, i) => [i ? '/' : '', el('button', { textContent: n, onclick: () => openFolder(p.slice(0, i)) })]));
  const res = await working('Opening folder…', () => post('folders', { drive: drive(), path: p }));
  $('driveGo').disabled = !res.ok;
  $('mkForm').querySelectorAll('*').forEach(e => { e.disabled = !res.ok; });
  if (res.ok) $('folders').replaceChildren(...res.ok.length ? res.ok.map(n => el('button', { textContent: n, onclick: () => openFolder([...p, n]) })) : [el('p', { textContent: 'No folders inside this one.' })]);
  return res;
}
async function openDrive(p) {
  const name = drive();
  $('email').textContent = '';
  const res = await openFolder(p);
  if (res.ok) { const mail = await post('email', { name }); if (mail.ok && drive() === name) $('email').textContent = 'Signed in as ' + mail.ok; }
  return res;
}
function loginForm(open) {
  $('loginForm').hidden = !open;
  $('browser').hidden = open;
  $('driveGo').hidden = $('driveDlg').querySelector('.after').hidden = open;
  $('clientFields').hidden = hasClient;
  $('loginForm').querySelectorAll('#clientFields input').forEach(i => { i.required = !hasClient; });
  if (open) $('loginForm').elements.name.focus();
}
async function loadDrives(choose, p) {
  const res = await working('Loading accounts…', () => get('drives').then(r => r.error ? r : r.ok ? r : { error: 'Could not read the accounts.' }));
  if (res.error) { $('driveGo').disabled = true; return; }
  const { names, client, drive: last, path: lastPath, remove } = res.ok;
  hasClient = client;
  $('drive').replaceChildren(...names.map(n => el('option', { textContent: n })));
  setAfter('driveAfter', remove);
  loginForm(!names.length);
  if (!names.length) return;
  $('drive').value = names.includes(choose) ? choose : names.includes(last) ? last : names[0];
  const want = p || (drive() === last ? lastPath : []) || [];
  const opened = await openDrive(want);
  if (!opened.ok && !opened.login && want.length) await openDrive([]);  // the remembered folder is gone
}
async function logIn(body) {
  const res = await working('Finish signing in with Google in the new browser tab, then come back here.', () => post('login', body));
  if (!res.error) await loadDrives(body.name, []);
}
$('toDrive').onclick = () => {
  setAfter('driveAfter', false);
  $('driveTitle').textContent = `Upload ${count(picked.size)} to Google Drive`;
  $('driveDlg').showModal();
  loadDrives();
};
$('drive').onchange = () => openDrive([]);
$('relogin').onclick = () => logIn({ name: drive() });
$('addDrive').onclick = () => loginForm(true);
$('loginCancel').onclick = () => loginForm(false);
$('loginForm').onsubmit = e => { e.preventDefault(); logIn(Object.fromEntries([...new FormData(e.target)].map(([k, v]) => [k, v.trim()]))); };
$('mkForm').onsubmit = async e => {
  e.preventDefault();
  const input = e.target.elements.name, name = input.value.trim();
  if (!name) return;
  const res = await working('Creating folder…', () => post('mkdir', { drive: drive(), path, name }));
  if (res.ok) { input.value = ''; openFolder([...path, res.ok]); }
};
$('driveGo').onclick = async () => {
  if (!path.length && !$('driveGo').dataset.sure) {
    $('driveGo').dataset.sure = 1;
    return say($('driveMsg'), 'No folder chosen, so these go to the top of your Drive. Click Upload again to go ahead.');
  }
  delete $('driveGo').dataset.sure;
  if (await queue({ kind: 'drive', drive: drive(), path, remove: after('driveAfter') }, $('driveMsg'))) $('driveDlg').close();
};
$('driveDlg').onclose = () => { delete $('driveGo').dataset.sure; };

/* ---------- delete ---------- */
$('del').onclick = () => {
  const list = chosen(), seen = new Set(order), hidden = list.filter(f => !seen.has(f.id)).length, unsaved = list.filter(f => !f.saved).length;
  $('deleteTitle').textContent = `Delete ${count(list.length)} (${size(bytes(list))}) from the phone?`;
  $('deleteList').replaceChildren(...KINDS.map(k => [k, list.filter(f => f.kind === k).length]).filter(x => x[1]).map(([k, n]) => el('li', { textContent: `${n} ${k.toLowerCase()}` })));
  $('deleteWarn').textContent = (hidden ? `${hidden} of them are not in the view you are looking at. ` : '') +
    (unsaved ? `${unsaved === list.length ? 'None' : unsaved + ' of them'} ${unsaved === list.length ? 'have been' : 'have not been'} uploaded or saved since you opened Phone Sweep. ` : '') + 'There is no undo.';
  $('deleteDlg').showModal();
};
$('deleteGo').onclick = async () => {
  const ids = [...picked], freed = new Map(ids.map(i => [i, files.get(i).size]));
  $('deleteDlg').close();
  setAside(ids);
  const res = await post('delete', ids);
  await load();
  render(true);
  if (res.error) return toast(res.error);
  toast(`${count(res.ok.length)} deleted, ${size(res.ok.reduce((s, i) => s + freed.get(i), 0))} freed.` + (res.ok.length < ids.length ? ' The rest could not be deleted. Check the cable and try again.' : ''));
};

(async () => {
  await load();
  view.month = free().reduce((m, f) => f.day > m ? f.day : m, '').slice(0, 7);
  render();
  await poll();
  if (jobs.some(active)) panel(true);
})();
