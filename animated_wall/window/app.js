'use strict';
/* Страница окна. Что показать, говорит программа (app.py), что изменил человек, сразу узнаёт она: страница сама ничего
   не хранит. Чужой текст вставляем только через textContent. */

const $ = id => document.getElementById(id);
let words = WORDS.ru;

function make(tag, about = {}, ...inside) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(about)) {
    if (name in node && name !== 'role') { node[name] = value; } else { node.setAttribute(name, value); }
  }
  node.append(...inside);
  return node;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', '#i-' + name);
  svg.append(use);
  return svg;
}

/* --- связь с программой --- */

const link = chrome.webview, waiting = new Map(), news = {};
let last = 0;
function ask(name, ...args) { return send(name, args); }
function send(name, args, files = null) {              // files: вместе с просьбой уходят сами файлы
  return new Promise((done, fail) => {
    waiting.set(++last, [done, fail]);
    if (files) { link.postMessageWithAdditionalObjects({ id: last, name, args }, files); } else { link.postMessage({ id: last, name, args }); }
  });
}
link.addEventListener('message', ({ data }) => {
  if (!data.id) { news[data.news](data.value); return; }
  const [done, fail] = waiting.get(data.id);
  waiting.delete(data.id);
  if (data.error) { fail(new Error(data.error)); } else { done(data.value); }
});
// Просьба сорвалась. Подробности программа уже записала в log.txt, а здесь говорим об этом и отпираем то, что ждало ответа
addEventListener('unhandledrejection', () => {
  if (meet.page === 'b' && meet.is === 'open') { meet.hear({ is: 'trouble', why: words.failed }); return; }
  if (on('post')) { post.check(); } else if (on('export') && !on('work') && share.found) { share.draw(); } else if (on('find')) { find.fell(); }
  hint(words.failed, true);
});

/* --- просмотр --- */

const preview = {
  wall: null, frame: null, ready: false, paused: false,

  // soft: в те же обои добавили движение. Прежние видны, пока новые не готовы, и просмотр не моргает
  open(wall, soft = false) {
    const old = soft && this.ready ? this.frame : null;
    if (old) { this.frame = null; }
    this.shut();
    this.old = old;
    this.wall = wall;
    $('cover').src = wall.cover;
    $('cover').hidden = false;
    // Код от чата заперт так же, как в готовых обоях: ему можно только рисовать. Нашему движку нужна ещё сама картинка,
    // а чужому адресу браузер её точки не отдаёт. До окна и программы не дотянуться ни тому, ни другому
    this.frame = make('iframe', { sandbox: wall.own ? 'allow-scripts allow-same-origin' : 'allow-scripts', tabIndex: -1 });
    this.frame.src = `${wall.page}?${screen.width}`;
    $('screen').insertBefore(this.frame, $('shield'));
    this.fit();
  },
  shut() {
    for (const frame of [this.frame, this.old]) { if (frame) { frame.remove(); } }
    this.wall = this.frame = this.old = null;
    this.ready = false;
    $('cover').hidden = true;
  },
  fall() {                                             // обои упали: вместо них остаётся их снимок
    if (this.frame) { this.frame.remove(); }
    this.ready = false;
  },
  send(...message) { if (this.ready) { this.frame.contentWindow.postMessage(message, '*'); } },

  // Код от чата рассчитан на весь экран. Пусть думает, что он на нём и есть, просто точки крупные: тогда звёзды и буквы
  // в маленьком окне такие же, как будут на рабочем столе, а рисует он меньше. Наш движок подстраивается сам
  fit() {
    if (!this.frame || this.wall.own) { return; }
    const box = $('screen'), k = box.clientWidth / screen.width;
    Object.assign(this.frame.style, { width: screen.width + 'px', height: box.clientHeight / k + 'px', zoom: k });
  },
  hear(e) {
    if (!this.frame || e.source !== this.frame.contentWindow) { return; }
    if (Array.isArray(e.data) && e.data[0] === 'shot' && this.wall.own && this.shot) { this.shot(String(e.data[1])); }
    if (e.data !== 'ready') { return; }
    this.ready = true;
    for (const s of this.wall.settings) { this.send('property', s.name, s.now); }
    this.play(true);
    if (this.paused) { this.rest(); }
    const { frame, wall } = this;
    setTimeout(() => frame.classList.add('seen'), 250);
    setTimeout(() => { if (this.frame === frame && this.old) { this.old.remove(); this.old = null; } }, 800);
    if (wall.raw) { setTimeout(() => { if (this.frame === frame) { this.shoot(6000); } }, 1500); }      // на слабом компьютере первые кадры идут долго, а снимка здесь никто не ждёт
  },
  // Снимок с движением и с тем, что настроил человек: он станет обложкой обоев
  async shoot(patience = 800) {
    const { wall, frame } = this;
    if (!this.ready || !wall.own) { return; }
    const shot = await new Promise(done => { this.shot = done; this.send('shot'); setTimeout(done, patience, ''); });
    if (this.frame !== frame || !shot) { return; }
    const got = await ask('snap', wall.page, shot).catch(() => null);       // останется прежняя обложка: экспорту это не мешает
    if (!got || now.wall !== wall) { return; }
    Object.assign(wall, got);
    glow(wall);
    const mine = $('slots').querySelector('[aria-current] img');
    if (mine) { mine.src = wall.cover; }
  },
  play(on) { this.send('playback', JSON.stringify({ IsPaused: !on })); },
  change(name, value) {
    this.send('property', name, value);
    this.wake();
  },
  // На паузе обои ненадолго оживают, когда двигают ползунок: иначе перемену не увидеть. И когда меняется размер: он стирает холст
  wake() {
    if (this.paused) { this.play(true); this.rest(); }
  },
  rest() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => { if (this.paused) { this.play(false); } }, 300);
  },
  pause(on) {
    this.paused = on;
    this.play(!on);
    $('pause').setAttribute('aria-pressed', on);
    $('pause').querySelector('use').setAttribute('href', on ? '#i-play' : '#i-pause');
    $('pause').querySelector('span').textContent = on ? words.play : words.pause;
  },
};
addEventListener('message', e => preview.hear(e));
// Мышка на ползунке, а персонаж всё равно должен за ней смотреть: иначе не видно, что настраиваешь
addEventListener('pointermove', e => {
  if (!preview.ready) { return; }
  const r = preview.frame.getBoundingClientRect(), k = preview.wall.own ? 1 : screen.width / r.width;
  const put = (at, size) => Math.round(Math.min(size - 1, Math.max(0, at)) * k);
  preview.send('mouse', put(e.clientX - r.left, r.width), put(e.clientY - r.top, r.height));
});
new ResizeObserver(() => { preview.fit(); preview.wake(); }).observe($('screen'));

function sound(on) {
  $('sound').setAttribute('aria-pressed', on);
  music.stop();
  if (on) { music.start(bands => preview.send('audio', bands)); } else { preview.send('audio', new Array(128).fill(0)); }
}

let full = false;
function wide(on) {
  if (full === on) { return; }
  full = on;
  document.body.classList.toggle('wide', on);
  document.body.classList.toggle('fresh', on);
  if (on) { setTimeout(() => document.body.classList.remove('fresh'), 2500); }
  ask('fullscreen', on);
}

let origOn = false;
function showZoneTag(text) {
  $('zone-tag').textContent = text;
  $('zone-tag').hidden = !text;
}
function setOrig(showOrig) {
  const can = !!showOrig && !!now.wall && !!now.wall.background && !on('work');
  if (origOn === can) { return; }
  origOn = can;
  $('orig-img').hidden = !can;
  $('orig').setAttribute('aria-pressed', can);
  showZoneTag(can ? words.orig : '');
}
$('orig').onpointerdown = e => { if (e.button === 0) { setOrig(true); } };
addEventListener('pointerup', () => setOrig(false));
addEventListener('pointercancel', () => setOrig(false));
$('orig').onpointerleave = () => setOrig(false);
$('orig').onkeydown = e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); setOrig(true); } };
$('orig').onkeyup = e => { if (e.key === ' ' || e.key === 'Enter') { setOrig(false); } };

/* --- настройки --- */

// Место на картинке: небо, вода, лампа. Его выключают одним нажатием, а под мышкой вся карточка слоя подсвечивает область на просмотре
function spot(s, row, label, show) {
  const box = make('input', { type: 'checkbox', id: 'spot-' + s.name });
  label.htmlFor = box.id;
  row.onpointerenter = () => { preview.send('show', s.place); if (!origOn) { showZoneTag(words.zoneTag + s.text); } };
  row.onpointerleave = () => { preview.send('show', -1); if (!origOn) { showZoneTag(''); } };
  if (!s.sure) { label.append(make('small', { textContent: words.unsure })); }
  row.classList.add('spot');
  row.prepend(box);
  box.onchange = () => {
    if (!box.checked) { s.last = s.now; }
    show(box.checked ? s.last || 1 : 0);
  };
  return value => { box.checked = value > 0; row.classList.toggle('off', !value); };
}

const say = (s, value) => s.percent ? +(value * 100).toFixed(1) + '%' : String(+value.toFixed(4)).replace('.', words.comma).replace('-', '\u2212');
const number = text => /\d/.test(text) ? Number(text.replace(/[\s%\u00a0]/g, '').replace(',', '.').replace('\u2212', '-')) : NaN;

// Пресеты темпа: масштабируют от умной базы категории (s.base), не включают вручную снятые галочки и не трогают сочность/музыку
const PRESET_ROLES = new Set(['speed', 'fx', 'gaze', 'blink', 'lightning', 'chest', 'arms', 'hips', 'legs']);
function presetTarget(s, mode) {
  if (s.type !== 'slider' || !PRESET_ROLES.has(s.role)) { return null; }
  const b = s.base > 0 ? s.base : (s.role === 'speed' ? 0.35 : 0.25);
  let v = b;
  if (mode === 'calm') {
    v = s.role === 'speed' ? Math.max(0.20, Math.min(0.35, b * 0.68))
      : s.role === 'gaze' ? b * 0.72
      : s.role === 'blink' ? b * 0.70
      : s.role === 'lightning' ? 0.65
      : b * 0.65;
  } else if (mode === 'lively') {
    v = s.role === 'speed' ? Math.min(1.2, Math.max(0.75, b * 1.9))
      : s.role === 'gaze' ? Math.min(1.15, Math.max(0.95, b * 1.35))
      : s.role === 'blink' ? Math.min(1.0, Math.max(0.75, b * 1.5))
      : s.role === 'lightning' ? 1.25
      : Math.min(1.1, Math.max(0.50, b * 2.2));
  }
  const step = s.step || 0.05;
  return +Math.min(s.max, Math.max(s.min, Math.round(v / step) * step)).toFixed(6);
}
function syncPresets() {
  const bar = $('presets');
  if (!bar || bar.hidden || !now.wall) { return; }
  const active = now.wall.settings.filter(s => s.type === 'slider' && PRESET_ROLES.has(s.role) && (s.role === 'speed' || s.now > 0));
  for (const btn of bar.querySelectorAll('button[data-preset]')) {
    const mode = btn.dataset.preset;
    const match = active.length > 0 && active.every(s => Math.abs(s.now - presetTarget(s, mode)) <= (s.step || 0.05) * 0.55);
    btn.setAttribute('aria-pressed', match);
  }
}
$('presets').onclick = e => {
  const btn = e.target.closest('button[data-preset]');
  if (!btn || !now.wall) { return; }
  const mode = btn.dataset.preset;
  for (const s of now.wall.settings) {
    if (s.type !== 'slider' || !PRESET_ROLES.has(s.role)) { continue; }
    if (s.role !== 'speed' && s.now <= 0) { continue; }
    const v = presetTarget(s, mode);
    if (v !== null && s.apply) { s.apply(v); }
  }
  syncPresets();
};

function knob(s) {
  const id = 'knob-' + s.name;
  let timer = 0;
  // Обои слушаются сразу, а на диск пишем, когда рука остановилась
  const change = (value, wait) => {
    s.now = value;
    preview.change(s.name, value);
    syncPresets();
    clearTimeout(timer);
    timer = setTimeout(() => ask('put', s.name, value), wait);
  };
  const label = make('label', { htmlFor: id, textContent: s.text, title: s.text });

  if (s.type === 'checkbox') {
    const box = make('input', { type: 'checkbox', id, checked: s.now });
    box.onchange = () => change(box.checked, 0);
    s.apply = value => { box.checked = !!value; change(!!value, 0); };
    return make('div', { className: 'knob' }, label, box);
  }

  const field = make('input', { type: 'text', id, spellcheck: false, autocomplete: 'off' });
  const read = s.type === 'color'
    ? text => { const m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(text.trim()); return m ? '#' + (m[1].length === 3 ? m[1].replace(/./g, '$&$&') : m[1]).toUpperCase() : null; }
    : text => { const n = number(text) / (s.percent ? 100 : 1); return Number.isFinite(n) ? +Math.min(s.max, Math.max(s.min, n)).toFixed(6) : null; };
  const write = s.type === 'color' ? value => value : value => say(s, value);
  const other = s.type === 'color' ? make('input', { type: 'color', title: s.text, ariaLabel: s.text })
    : make('input', { type: 'range', min: s.min, max: s.max, step: s.step, ariaLabel: s.text });
  let lit = () => {};
  const show = value => {
    other.value = value;
    other.style.setProperty('--at', (value - s.min) / (s.max - s.min) * 100 + '%');
    lit(value);
  };
  field.value = write(s.now);

  const row = make('div', { className: 'knob' }, label, ...(s.type === 'color' ? [other, field] : [field, other]));
  if (s.place >= 0) {
    lit = spot(s, row, label, value => { show(value); field.value = write(value); change(value, 0); hint(words.hintReady); });
  }
  s.apply = value => { show(value); field.value = write(value); field.classList.remove('wrong'); change(value, 0); };
  show(s.now);

  other.oninput = () => {
    const value = s.type === 'color' ? other.value.toUpperCase() : Number(other.value);
    show(value);
    field.value = write(value);
    field.classList.remove('wrong');
    change(value, 250);
  };
  field.oninput = () => {
    const value = read(field.value);
    field.classList.toggle('wrong', value === null);
    if (value !== null) { show(value); change(value, 400); }
  };
  field.onblur = field.onchange = () => { field.value = write(s.now); field.classList.remove('wrong'); };
  field.onfocus = () => field.select();
  field.onkeydown = e => {
    if (e.key === 'Enter') { field.blur(); }
    const way = { ArrowUp: 1, ArrowDown: -1 }[e.key];
    if (way && s.type === 'slider') {
      e.preventDefault();
      const value = +Math.min(s.max, Math.max(s.min, s.now + way * s.step)).toFixed(6);
      show(value);
      field.value = write(value);
      change(value, 250);
    }
  };
  if (s.type === 'color') { field.className = 'hex'; }
  return row;
}

$('reset').onclick = () => {
  if (!now.wall) { return; }
  for (const s of now.wall.settings) {
    if (s.apply) { s.apply(s.base); }
  }
  syncPresets();
};

function spares(wall) {                                // в правой колонке: что ещё можно добавить
  $('spares').hidden = !wall.spares.length;
  $('spares').lastElementChild.classList.toggle('many', wall.spares.length > 6);      // длинный список в два-три столбца
  $('spares').lastElementChild.style.setProperty('--rows', Math.ceil(wall.spares.length / 2));
  $('spares').lastElementChild.replaceChildren(...wall.spares.map(name => {
    const button = make('button', { role: 'menuitem', textContent: name });
    button.onclick = async () => {
      menu.open(false);
      show({ ...await ask('add', name), soft: true });
      [...$('knobs').querySelectorAll('.spot')].pop()?.scrollIntoView({ block: 'nearest' });
    };
    return button;
  }));
}

function fillQuickWishes() {                           // быстрые подсказки появляются только при фокусе поля «Что изменить?»
  $('quick-wishes').replaceChildren(...words.quickWishes.map(([label, phrase]) => {
    const button = make('button', { className: 'qwish', type: 'button', textContent: label });
    button.onpointerdown = e => {
      e.preventDefault();
      $('wish').value = phrase;
      $('quick-wishes').hidden = true;
      $('send').click();
    };
    return button;
  }));
}
function syncQuickWishes(focused) {
  const showQuick = focused && menu.local && !!now.wall && !!now.wall.own && !on('work');
  $('quick-wishes').hidden = !showQuick;
}
$('wish').onfocus = () => syncQuickWishes(true);
$('wish').onblur = () => setTimeout(() => syncQuickWishes(false), 120);
$('mode-chip').onclick = () => {
  if (!now.wall || !now.wall.own) { return; }
  menu.turn(!menu.local);
  syncQuickWishes(document.activeElement === $('wish'));
};

/* --- листы --- */

let tab = 'chat', now = {};                            // из чего делаем: chat из слов, web из картинки через чат, own из неё же без интернета. И что на листе
const texts = { chat: '', own: '' };                   // у слов и у картинки своё описание
const side = () => tab === 'chat' ? 'chat' : 'own';
const draft = () => now.drafts[side()];

// what: что здесь удаляют крестиком (wall, version, variant), all: что стирает «Очистить»
function slots(title, items, press, what, all = '') {
  $('strip').querySelector('h2').textContent = title;
  $('slots').replaceChildren(...items.map(x => {
    const button = make('button', { className: 'pick', title: x.title || '' }, make('img', { src: x.cover, alt: x.title || '', draggable: false }));
    const cross = make('button', { className: 'cross', title: words.erase[what], ariaLabel: words.erase[what] }, icon('cross'));
    if (x.n) { button.append(make('b', { textContent: x.n })); }
    if (what === 'wall' && x.title) { button.append(make('span', { className: 'slot-name', textContent: x.title })); }
    if (what === 'version' && x.title) { button.append(make('span', { className: 'ver-note', textContent: x.title })); }
    if (x.current) { button.setAttribute('aria-current', true); }
    button.onclick = () => press(x);
    button.onkeydown = e => { if (e.key === 'Delete') { cross.click(); } };
    cross.onclick = () => erase(what, x.n || x.id);
    return make('div', { className: 'slot' }, button, cross);
  }), ...(what === 'wall' ? [] : Array.from({ length: Math.max(0, 4 - items.length) }, () => make('span', { className: 'slot' }))));
  $('wipe').hidden = !all;
  $('wipe').title = all && words.erase[all];
  $('wipe').onclick = () => erase(all);
  const chosen = $('slots').querySelector('[aria-current]');
  if (chosen) { chosen.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } else { $('slots').scrollLeft = 0; }
  more();
}
function more() {                                      // справа есть ещё: край тает
  const box = $('slots');
  box.classList.toggle('more', box.scrollLeft + box.clientWidth < box.scrollWidth - 8);
}
$('slots').onscroll = more;
$('slots').onwheel = e => { $('slots').scrollLeft += e.deltaY || e.deltaX; };
new ResizeObserver(more).observe($('slots'));

// Удаляем сразу и без вопросов, но рядом появляется «Вернуть»
async function erase(what, which = null) {
  const state = await ask('erase', what, which);
  if (!state) { return; }
  show({ ...state, tab, at: on('export') ? 'export' : '' });
  hint(words.gone[state.gone[0]].replace('{name}', state.gone[1]));
  $('undo').hidden = false;
}

function sheet(name, working = false) {
  document.body.classList.remove('start', 'tune', 'draft', 'asks', 'export', 'first', 'post', 'find');
  document.body.classList.add(name);
  document.body.classList.toggle('work', working);
  document.documentElement.removeAttribute('data-turn');
  for (const part of ['tools', 'tuning', 'export', 'strip', 'begin', 'change', 'chat']) { $(part).inert = working; }
  choosing(false);
  setOrig(false);
  showZoneTag('');
  if (working) { menu.open(false); $('quick-wishes').hidden = true; }
  $('next').disabled = false;
  $('tip').hidden = $('undo').hidden = $('keep-chat').hidden = $('work-badge').hidden = $('work-autoclose').hidden = true;
  $('keep-chat').disabled = false;
  $('keep-chat').textContent = words.keepChat;
  $('screen').title = '';
  dots(-1);
  hint('');
  syncChatDock();
}
const on = name => document.body.classList.contains(name);
function hint(text, trouble = false) {
  $('hint').textContent = text;
  $('hint').title = '';
  $('hint').classList.toggle('trouble', trouble);
}
function picture(cover, chip = '') {                   // неподвижная картинка вместо просмотра
  $('cover').hidden = !cover;
  if (cover) { $('cover').src = cover; }
  $('chip').hidden = !chip;
  $('chip').textContent = chip;
}
function later() {                                     // настроек ещё нет
  $('presets').hidden = true;
  $('knobs').className = 'none';
  $('knobs').replaceChildren(make('p', { textContent: words.settingsLater }));
}

let chatLinked = false, keptThisRun = false;
function syncChatDock() {
  const showDock = chatLinked && !meet.page;
  document.documentElement.toggleAttribute('data-chat', showDock);
  $('chat-dock').hidden = !showDock;
  if (showDock && menu.chats.length) { $('chat-dock-name').textContent = '\u21c4 ' + menu.name(); }
  $('drop-chat').hidden = on('work');
  $('reopen-chat').hidden = showDock || !now.wall || !now.wall.has_talk || on('work') || on('export') || on('post') || on('find') || !!meet.page;
}

const failed = why => hint(words.trouble + why, true);
function show(state) {
  now = state;
  find.taken = false;
  if ('chat_open' in state) { chatLinked = !!state.chat_open; }
  if (state.done) {                                    // просьба выполнена: поле для следующей пустое
    $('wish').value = '';
    if (state.wall) { texts.chat = texts.own = ''; }
  }
  if (state.wall) { tune(state.wall, state.soft); } else if (state.at === 'find' && !state.done) { find.open(); } else { start(state.tab); }
  if (state.done && state.wall && state.wall.looked) { found(state.wall, state.left); }
  if (state.wall && state.doubt) { unclear(state.doubt); }
  if (state.wall && state.at === 'export') { share.open(state.exported); }
  if (state.trouble) { failed(state.trouble); }
  syncChatDock();
}

function start(which) {                                // лист 1, а с картинкой 2 или 3
  tab = which;
  const mine = tab !== 'chat', picked = draft();
  preview.shut();
  sound(false);
  sheet('start');
  menu.turn(tab === 'own');
  document.body.classList.toggle('draft', !!picked);
  $('aura').classList.remove('on');
  $('screen').style.removeProperty('--glow');
  $('title').textContent = '';
  later();
  for (const [id, way] of [['scratch', 'chat'], ['picture', 'web'], ['local', 'own'], ['ready', 'find']]) { $(id).setAttribute('aria-selected', (find.taken ? 'find' : tab) === way); }
  $('what').value = texts[side()] = texts[side()] || (picked ? picked.what : '');
  $('what').placeholder = mine ? words.whatPicture : words.whatScratch;
  $('clip').hidden = !mine;                            // словами: картинка тут ни при чём
  $('empty').querySelector('p').textContent = mine ? words.emptyPicture : words.empty;
  picture(picked && picked.picture, picked && (mine ? picked.name : words.downloaded));
  $('screen').title = !picked || mine ? words.choose : '';
  if (picked && !mine) {
    slots(words.variants, picked.pictures, x => { if (!x.current) { ask('variant', x.n).then(show); } }, 'variant');
  } else {
    slots(now.recent.length ? words.recent : words.versions, now.recent, x => ask('open', x.id).then(show), 'wall', now.recent.length && 'walls');
  }
  const blind = !!picked && picked.blind && tab === 'web';
  hint(blind ? words.hintOwn : words.starts[tab][picked ? 1 : 0].replace('{name}', menu.name()), blind);
  $('another').hidden = !picked || mine;
  $('next').textContent = picked ? words.animate : mine ? words.choose : words.create;
  if (!now.recent.length && !picked) { first(); }
}
function turn(which) {                                 // человек сам выбрал, из чего делать: программа это запомнит
  ask('turn', which);
  start(which);
}

function first() {                                     // лист Г: своих обоев ещё нет, помогаем сделать первые
  if (meet.fresh) { dots(3); }
  if (tab !== 'chat') { return; }
  document.body.classList.add('first');
  if (!texts.chat && meet.fresh) { $('what').value = texts.chat = words.ready[0].what; }
  $('strip').querySelector('h2').textContent = words.examples;
  $('slots').replaceChildren(...words.ready.map(x => {
    const button = make('button', { className: 'plain', textContent: x.name });
    button.onclick = () => { $('what').value = texts.chat = x.what; tell(); };
    return button;
  }));
  hint(words.dHint);
  tell();
}
const example = what => words.ready.some(x => x.what === what);
function tell() {                                      // какой пример взят и пора ли нажать «Создать»
  const what = $('what').value.trim();
  words.ready.forEach((x, i) => $('slots').children[i].setAttribute('aria-pressed', x.what === what));
  $('tip').hidden = !what;
}

// Программа сама посмотрела картинку: говорим, что ожило. left: слова человека, с которыми справится только чат
function found(wall, left) {
  const spots = wall.settings.filter(s => s.place >= 0), alive = spots.filter(s => s.now > 0).map(s => menu.language === 'de' ? s.text : s.text.toLocaleLowerCase(menu.language));
  if (left) { $('wish').value = left; }
  hint(alive.length ? words.alive.replace('{list}', alive.join(', ')) + ' ' + (left ? words.aliveLeft : words.aliveOff) : spots.length ? words.doubt : words.nothing);
}

// Просьбу программа поняла неуверенно и предлагает похожее. Нажал, и оно уже на обоях. Не то: можно нажать на другое
function about(text, said) {                           // подсказка с кусочком просьбы
  hint(text.replace('{what}', () => said.length > 40 ? said.slice(0, 40).trim() + '…' : said));
}
function unclear({ words: said, kinds }) {
  if (kinds.some(k => k.on)) { hint(words.meant); } else { about(words.unclear, said); }
  $('choice').replaceChildren(...kinds.map(k => {
    const button = make('button', { className: 'plain', textContent: k.name });
    button.setAttribute('aria-pressed', k.on);
    button.onclick = () => ask('meant', k.id).then(state => { show({ ...state, soft: true, at: '' }); $('wish').value = ''; });
    return button;
  }));
  $('choice').hidden = false;
}

function glow(wall) {                                  // свет обоев вокруг просмотра
  const aura = typeof wall.aura === 'string' && /^https:\/\/animated-wall\.example\/[\w./?-]+$/.test(wall.aura) ? wall.aura : '';
  const color = typeof wall.glow === 'string' && /^#[0-9a-f]{6}$/i.test(wall.glow) ? wall.glow : '#4A3F33';
  $('aura').style.backgroundImage = aura ? `url("${aura}")` : 'none';
  $('screen').style.setProperty('--glow', color);
}

function tune(wall, soft = false) {                    // лист 5
  sheet('tune');
  picture('');
  if (menu.wall !== wall.id + wall.local) {            // эти обои сделаны без чата: и просить дальше можно без него
    menu.wall = wall.id + wall.local;
    menu.local = wall.local;
  }
  menu.turn(menu.local && wall.own);
  $('another').hidden = true;
  $('title').textContent = wall.title;
  glow(wall);
  $('aura').classList.add('on');
  $('orig').hidden = !wall.background;
  $('orig-img').src = wall.background || '';
  $('orig-img').hidden = true;
  $('reset').hidden = !wall.settings.length;
  $('knobs').className = '';
  $('knobs').replaceChildren(...wall.settings.map(knob));
  $('presets').hidden = !wall.own || !wall.settings.some(s => s.type === 'slider' && PRESET_ROLES.has(s.role));
  syncPresets();
  spares(wall);
  $('origin').hidden = !wall.origin;
  $('origin').textContent = $('origin').title = words.origin + wall.origin;
  $('mark').hidden = !wall.looked;
  $('mark').textContent = words.askChat;
  // Поля для чисел одной ширины: такой, чтобы влезло самое длинное число
  const sliders = wall.settings.filter(s => s.type === 'slider');
  $('knobs').style.setProperty('--signs', Math.max(4, ...sliders.flatMap(s => [s.min, s.max, s.now, s.min + s.step].map(v => say(s, v).length))));
  $('knobs').scrollTop = 0;
  slots(words.versions, wall.versions, x => {
    if (!x.current) { ask('pick', x.n).then(state => show({ ...state, at: on('export') ? 'export' : '' })); }
  }, 'version', wall.versions.length > 1 && 'versions');
  hint(words.hintReady);
  $('next').textContent = words.export;
  syncChatDock();
  preview.open(wall, soft);
}

/* --- лист 6: какие программы для обоев есть на этом компьютере --- */

const share = {
  to: null, found: null, result: null,                 // какие программы отмечены, что нашлось, чем кончился экспорт

  open(result = null) {
    this.result = result;
    this.found = this.to = null;                       // отметит программа: как в прошлый раз
    document.body.classList.add('export');
    $('next').disabled = true;
    this.look();
  },
  close() {
    document.body.classList.remove('export');
    $('next').disabled = false;
    $('next').textContent = words.export;
    hint(words.hintReady);
  },
  // Программу могут поставить или открыть, пока лист на экране: смотрим каждые две секунды
  async look() {
    clearTimeout(this.timer);
    const mine = this.last = {}, found = await ask('places', this.to).catch(() => null);
    if (mine !== this.last || !on('export') || on('work')) { return; }      // пока ждали, спросили ещё раз: этот ответ устарел
    this.timer = setTimeout(() => this.look(), 2000);
    if (!found) { if (!this.found) { hint(words.failed, true); } return; }
    if (this.found && found.places.length !== this.found.places.length) {
      this.found = this.to = this.result = null;       // поставили или убрали программу: отмечаем заново
      this.look();
      return;
    }
    this.to = found.to;
    if (JSON.stringify(found) !== JSON.stringify(this.found)) { this.found = found; this.draw(); }
  },
  draw() {
    const { places, on: here, choice } = this.found, chosen = this.chosen();
    $('places').className = places.length ? '' : 'none';
    $('places').replaceChildren(...places.map(p => this.row(p, here, choice && chosen.length > 1)), ...(places.length ? [] : this.offers()));
    $('workshop').disabled = !now.wall.free || !places.some(p => p.id === 'engine');
    $('workshop').title = $('workshop').disabled && now.wall.free ? words.needsEngine : '';
    $('ws-ready').hidden = $('workshop').disabled;
    $('rights').hidden = now.wall.free;                // картинка чужая, и всем её раздавать нельзя
    $('next').disabled = !chosen.length;
    this.say(chosen, places);
  },
  chosen() { return this.found.places.filter(p => this.to.includes(p.id)); },
  say(chosen, places) {                                // подсказка и главная кнопка
    const one = text => text.replace('{name}', chosen[0].name);
    if (this.result) {
      hint(this.result.shown ? words.exported : words.added);
      $('next').textContent = this.result.shown ? words.look : words.exportNone;
    } else {
      hint(!places.length ? words.installLater : !chosen.length ? words.toNone : chosen.length > 1 ? words.toBoth : one(words.toOne));
      $('next').textContent = !chosen.length ? words.exportNone : chosen.length > 1 ? words.exportBoth : one(words.exportOne);
    }
  },
  row(p, here, choice) {
    const box = make('input', { type: 'checkbox', id: 'place-' + p.id, checked: this.to.includes(p.id) });
    box.onchange = () => {
      this.to = this.to.filter(id => id !== p.id).concat(box.checked ? p.id : []);
      this.result = null;
      ask('choose', 'to', this.to);
      this.look();
    };
    const about = make('span', {}, p.running ? words.running : p.ready ? words.installed : words.unopened);
    const row = make('div', { className: p.running ? 'place running' : 'place' }, box, make('label', { htmlFor: box.id }, make('b', { textContent: p.name }), about));
    if (here === p.id) { row.append(make('em', { textContent: words.turnHere })); } else if (here && choice && p.ready) {
      const button = make('button', { className: 'link', textContent: words.turnThere });
      button.onclick = () => ask('choose', 'show_in', p.id).then(() => { this.result = null; this.look(); });
      row.append(button);
    }
    return row;
  },
  offers() {                                           // ни одной программы нет: где их взять
    return [make('p', { textContent: words.noPlace }), ...['lively', 'engine'].map(id => {
      const button = make('button', { className: 'plain', textContent: id === 'lively' ? words.install : words.steam });
      button.onclick = () => ask('get', id);
      return make('div', {}, make('b', { textContent: id === 'lively' ? 'Lively' : 'Wallpaper Engine' }), make('span', { textContent: words[id] }), button);
    })];
  },
  // Главная кнопка: положить в отмеченные программы. Где включать, если непонятно, спрашиваем один раз
  async go() {
    if (this.result && this.result.shown) { ask('look'); return; }
    $('next').disabled = true;                         // пока снимаем обложку, второе нажатие лишнее
    await preview.shoot();                             // обложка в программе для обоев будет такой, какими обои стали сейчас
    if (!on('export') || on('work')) { return; }       // пока снимали, человек вернулся назад
    const chosen = this.chosen(), ids = chosen.map(p => p.id);
    if (!this.found.choice || this.found.on || chosen.length < 2) { ask('export', ids); return; }
    hint(words.whichTurn);
    $('choice').replaceChildren(...chosen.map(p => {
      const button = make('button', { className: 'plain', textContent: p.name });
      button.onclick = () => ask('choose', 'show_in', p.id).then(() => ask('export', ids));
      return button;
    }));
    choosing(true);
  },
};
function choosing(yes) {                               // вместо главной кнопки вопрос с двумя ответами
  $('choice').hidden = !yes;
  $('next').hidden = yes;
}

function work({ steps, at, hint: name, more: why, question }) {        // лист 4: что программа уже сделала и чего ждёт
  if (!on('work')) {
    const picked = !now.wall && draft(), sharing = on('export');
    keptThisRun = false;
    preview.shut();
    sound(false);
    sheet(now.wall ? 'tune' : 'start', true);
    document.body.classList.toggle('export', sharing);
    choosing(false);
    if (!now.wall) { later(); }
    picture(now.wall ? now.wall.cover : now.seen || picked && picked.picture);
  }
  $('work-dots').replaceChildren(...steps.map((_, i) => make('span', { className: i < at ? 'done' : i === at ? 'now' : '' })));
  const current = steps[at] || '';
  const yourTurn = !question && (['press', 'copy', 'picture', 'both'].includes(current) || name === 'login');
  document.documentElement.toggleAttribute('data-turn', yourTurn);
  $('work-badge').hidden = !yourTurn;
  $('work-badge').textContent = words.yourTurn;
  const autoBox = document.querySelector('.autoclose');
  const willClose = !question && chatLinked && autoBox && autoBox.checked && !keptThisRun && ['check', 'try', 'fit'].includes(current);
  $('work-autoclose').hidden = !willClose;
  $('work-autoclose').textContent = words.autoClosing;
  $('keep-chat').hidden = !willClose && !keptThisRun;
  $('steps').replaceChildren(...steps.map((step, i) => {
    const how = i < at ? 2 : i === at ? 1 : 0;
    let text = words.steps[step][how];
    if (!how && ['copy', 'both'].includes(steps[i - 1])) { text = words.take + text[0].toLowerCase() + text.slice(1); }
    const li = make('li', { className: ['', 'now', 'done'][how] }, icon(['later', 'dots', 'check'][how]), text);
    if (how === 1) { li.setAttribute('aria-current', 'step'); }
    return li;
  }));
  document.body.classList.toggle('asks', !!question);
  hint(question || [words.hints[name], words.hints[why]].filter(Boolean).join(' '));
  $('hint').title = words.hints[why] ? '' : why;       // что именно сломано, покажем, если навести мышь
  if (question) { $('next').textContent = words.yes; }
}

function next() {                                      // главная кнопка: на каждом листе свой следующий шаг
  if (meet.page) { meet.next(); return; }
  if (on('post')) { post.go(); return; }
  if (on('find')) { find.go(); return; }
  if (on('work')) { ask('again'); return; }
  if (now.wall) { if (on('export')) { share.go(); } else { share.open(); } return; }
  const what = $('what').value.trim();
  if (draft()) { ask('animate', tab, what); } else if (tab !== 'chat') { $('file').click(); } else if (what) { ask('create', what, on('first') && example(what)); } else {
    hint(words.hintEmpty);
    $('what').focus();
  }
}

/* --- кнопки --- */

$('again').onclick = () => ask('leave').then(show);
$('stop').onclick = () => ask('stop');
$('keep-chat').onclick = () => {
  keptThisRun = true;
  $('keep-chat').disabled = true;
  $('keep-chat').textContent = words.keptChat;
  $('work-autoclose').hidden = true;
  ask('keep_chat');
};
$('drop-chat').onclick = () => ask('close_chat').then(open => { chatLinked = !!open; syncChatDock(); });
$('reopen-chat').onclick = () => ask('reopen_chat').then(chats => { if (chats) { menu.take(chats); menu.back(); } });
$('undo').onclick = async () => {
  const state = await ask('undo');
  show({ ...state, tab, at: on('export') ? 'export' : '' });
  if (state.held) {                                    // не отдала другая программа: можно нажать ещё раз
    hint(words.held, true);
    $('undo').hidden = false;
  }
};
$('clear').onclick = () => erase('picture');
$('scratch').onclick = () => turn('chat');
$('picture').onclick = () => turn('web');
$('local').onclick = () => turn('own');
$('next').onclick = next;
$('another').onclick = () => ask('another', $('what').value);
$('back').onclick = () => { if (meet.page) { meet.back(); } else if (on('post')) { post.close(); } else if (on('find')) { find.close(); } else if ($('choice').hidden) { share.close(); } else { choosing(false); share.draw(); } };
$('empty').onclick = $('clip').onclick = () => $('file').click();
$('cover').onclick = () => { if (on('draft') && tab !== 'chat' && !on('work')) { $('file').click(); } };
$('file').onchange = e => { give(e.target.files); e.target.value = ''; };
$('what').oninput = () => { texts[side()] = $('what').value; if (on('first')) { tell(); } };
$('mark').onclick = () => ask('mark');
$('origin').onclick = () => ask('origin');
$('send').onclick = () => {
  const what = $('wish').value.trim();
  if (!what) { $('wish').focus(); } else if (!menu.local) { ask('edit', what); } else {
    const wait = setTimeout(() => hint(words.think), 300);
    ask('tweak', what).finally(() => clearTimeout(wait)).then(state => {       // без интернета понимаем не всё
      choosing(false);
      if (state.tweaked) {
        show({ ...state, soft: true, at: '' });
        $('wish').value = '';
      }
      if (state.doubt) { unclear(state.doubt); } else if (!state.tweaked && state.nowhere.length) { about(words.nowhere, state.nowhere[0]); } else { hint(!state.tweaked ? words.plain : state.rest ? words.partly : words.tweaked); }
    });
  }
};
// Enter отправляет, новая строка через Shift+Enter: как в самих чатах
for (const [field, button] of [['what', 'next'], ['wish', 'send']]) {
  $(field).onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $(button).click(); } };
}
$('sound').onclick = () => sound($('sound').getAttribute('aria-pressed') !== 'true');
$('pause').onclick = () => preview.pause(!preview.paused);
$('full').onclick = () => wide(true);
$('shield').onclick = () => wide(false);
for (const name of ['minimize', 'maximize', 'close']) { $(name).onclick = () => ask(name); }

// Подписи и коды для поиска в списке языков (поддерживают и будущие языки без правок UI)
const LANG_META = {
  en: ['English', 'EN', 'английский englisch'], ru: ['Russian', 'RU', 'русский russisch'], uk: ['Ukrainian', 'UK', 'украинский ukrainisch'],
  de: ['German', 'DE', 'немецкий'], fr: ['French', 'FR', 'французский französisch'], es: ['Spanish', 'ES', 'испанский spanisch'],
  pt: ['Portuguese', 'PT', 'португальский portugiesisch'], 'pt-BR': ['Portuguese (Brazil)', 'PT', 'португальский бразилия portugiesisch brasilien'],
  it: ['Italian', 'IT', 'итальянский italienisch'], pl: ['Polish', 'PL', 'польский polnisch'], tr: ['Turkish', 'TR', 'турецкий türkisch'],
  nl: ['Dutch', 'NL', 'нидерландский голландский niederländisch holländisch'], cs: ['Czech', 'CS', 'чешский tschechisch'], sv: ['Swedish', 'SV', 'шведский schwedisch'],
  vi: ['Vietnamese', 'VI', 'вьетнамский vietnamesisch'], id: ['Indonesian', 'ID', 'индонезийский indonesisch'], th: ['Thai', 'TH', 'тайский thailändisch'],
  zh: ['Chinese', 'ZH', 'китайский chinesisch'], 'zh-CN': ['Chinese (Simplified)', 'ZH', 'китайский упрощённый chinesisch vereinfacht'],
  'zh-TW': ['Chinese (Traditional)', 'TW', 'китайский традиционный chinesisch traditionell'], ja: ['Japanese', 'JA', 'японский japanisch'],
  ko: ['Korean', 'KO', 'корейский koreanisch'], ar: ['Arabic', 'AR', 'арабский arabisch'], hi: ['Hindi', 'HI', 'хинди'],
};
function langInfo(entry) {
  const [id, native, enArg, codeArg] = entry;
  const known = LANG_META[id] || LANG_META[id.split('-')[0]] || [];
  const en = enArg || known[0] || '';
  const code = codeArg || known[1] || id.split('-')[0].toUpperCase().slice(0, 3);
  const extra = known[2] || '';
  return { id, native, en, code, hay: `${id} ${native} ${en} ${code} ${extra}`.toLowerCase() };
}

// Списки в шапке: язык и чат
const menu = {
  chats: [], chat: '', site: '', languages: [], language: '',
  local: false, wall: '',                              // работаем без интернета. И для каких обоев это решили

  open(on, which = null) {
    for (const box of document.querySelectorAll('.menu')) {
      const now = on && box === which;
      box.lastElementChild.hidden = !now;
      box.firstElementChild.setAttribute('aria-expanded', now);
    }
    if (on && which === $('tongue')) {
      $('lang-filter').value = '';
      this.drawLanguages();
      $('lang-list').querySelector('[aria-checked=true]')?.scrollIntoView({ block: 'center' });      // языков больше, чем помещается: свой должно быть видно
      $('lang-filter').focus();
    }
  },
  name() { return this.chats.find(c => c.id === this.chat).name; },
  turn(local) {
    this.local = local;
    this.fill();
  },
  item(text, chosen, press, more = '') {
    const button = make('button', { role: 'menuitemradio' }, icon('check'), make('span', { textContent: text }), ...(more ? [make('small', { textContent: more })] : []));
    button.setAttribute('aria-checked', chosen);
    button.onclick = press;
    return button;
  },
  langItem(info) {
    // Английская подпись и код выводятся через CSS ::after, поэтому textContent кнопки остаётся чистым родным именем
    const main = make('span', { className: 'l-main' }, make('span', { className: 'l-native', textContent: info.native }));
    if (info.en && info.en !== info.native) { main.dataset.sub = info.en; }
    const code = make('span', { className: 'l-code' });
    code.dataset.code = info.code;
    const button = make('button', { type: 'button', role: 'menuitemradio' }, icon('check'), main, code);
    button.setAttribute('aria-checked', info.id === this.language);
    button.dataset.lang = info.id;
    button.onclick = () => { this.open(false); speak(info.id); };
    return button;
  },
  drawLanguages() {
    const q = $('lang-filter').value.trim().toLowerCase();
    $('lang-wipe').hidden = !q;
    const items = this.languages.map(langInfo).filter(info => !q || info.hay.includes(q));
    $('lang-list').replaceChildren(...items.map(info => this.langItem(info)));
    $('lang-empty').hidden = items.length > 0;
  },
  take({ chats, chat, site }) {                        // чаты и какой из них выбран
    Object.assign(this, { chats, chat, site });
    this.fill();
  },
  fill() {
    const own = this.chats.find(c => c.id === 'other');
    const currentLang = langInfo(this.languages.find(l => l[0] === this.language) || this.languages[0] || [this.language, this.language]);
    $('chat').querySelector('span').textContent = this.local ? words.offline : words.chat + this.name();
    for (const by of document.querySelectorAll('.by')) { by.textContent = words.by.replace('{name}', this.name()); }
    const alone = this.item(words.offline, this.local, () => this.leave(), words.offlineMore);
    alone.id = 'alone';
    alone.disabled = !!now.wall && !now.wall.own;      // обои из кода переделать может только чат
    $('chats').firstElementChild.replaceChildren(...this.chats.map(c => this.item(c.name, !this.local && c.id === this.chat, () => {
      this.open(false);
      ask('choose', 'chat', c.id).then(chats => { this.take(chats); this.back(); });
    })), this.address(own), alone);
    $('tongue').querySelector('.lang-full').textContent = currentLang.native;
    $('tongue').querySelector('.lang-code').textContent = currentLang.code;
    $('tongue').firstElementChild.title = words.language;
    $('lang-filter').placeholder = $('lang-filter').ariaLabel = words.langSearch;
    $('lang-wipe').title = $('lang-wipe').ariaLabel = words.fWipe;
    $('lang-empty').textContent = words.langEmpty;
    this.drawLanguages();
    $('wish').placeholder = this.local ? words.wishPlain : words.wish;
    const chip = $('mode-chip');
    chip.hidden = !now.wall || !now.wall.own;
    chip.textContent = this.local ? words.offline : this.name();
    chip.classList.toggle('ai', !this.local);
    syncChatDock();
  },
  leave() {                                            // «Без интернета»
    this.open(false);
    if (now.wall) { this.turn(true); } else { turn('own'); }
  },
  back() {                                             // выбрали чат: дальше работает он
    if (now.wall) { this.turn(false); } else if (on('start') && !on('work')) { if (tab === 'own') { turn('web'); } else { start(tab); } }
  },
  address(own) {                                       // «Другой»: поле для адреса своего чата
    const button = this.item(words.other, false, () => {
      const field = make('input', { type: 'text', value: this.site, placeholder: 'https://', spellcheck: false, autocomplete: 'off', ariaLabel: words.bAddress });
      field.oninput = () => { field.classList.remove('wrong'); field.title = ''; };
      field.onkeydown = e => {
        if (e.key === 'Enter') {
          ask('site', field.value).then(chats => {       // null: на адрес не похоже, false: там никто не отвечает
            if (chats) { this.open(false); this.take(chats); this.back(); } else { field.classList.add('wrong'); field.title = chats === false ? words.bSilent : words.bWrong; }
          });
        }
      };
      button.replaceWith(field);
      field.focus();
    }, own ? words.otherAgain : words.otherMore);
    button.id = 'other';
    return button;
  },
};
for (const box of document.querySelectorAll('.menu')) {
  box.firstElementChild.onclick = () => { const on = box.lastElementChild.hidden; menu.fill(); menu.open(on, box); };
}
$('lang-filter').oninput = () => menu.drawLanguages();
$('lang-filter').onkeydown = e => {
  const first = $('lang-list').querySelector('[role=menuitemradio]');
  if (e.key === 'Enter' && first) { e.preventDefault(); first.click(); } else if (e.key === 'ArrowDown' && first) { e.preventDefault(); first.focus(); }
};
$('lang-wipe').onclick = () => { $('lang-filter').value = ''; menu.drawLanguages(); $('lang-filter').focus(); };
$('lang-list').onkeydown = e => {
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') { return; }
  const items = [...$('lang-list').querySelectorAll('[role=menuitemradio]')], i = items.indexOf(document.activeElement);
  if (i < 0) { return; }
  e.preventDefault();
  if (e.key === 'ArrowDown' && i + 1 < items.length) { items[i + 1].focus(); } else if (e.key === 'ArrowUp') { (i > 0 ? items[i - 1] : $('lang-filter')).focus(); }
};
for (const box of document.querySelectorAll('.claude')) {
  box.onchange = () => ask('choose', 'claude_sends', box.checked).then(chats => {
    for (const other of document.querySelectorAll('.claude')) { other.checked = box.checked; }
    menu.take(chats);
    if (meet.page === 'b') { meet.chats(); }
  });
}
for (const box of document.querySelectorAll('.autoclose')) {
  box.onchange = () => ask('choose', 'auto_close_chat', box.checked);
}

// Ручная проверка обновлений и текущая версия внизу меню чата
const updatesUi = {
  version: '', portable: false, state: { status: 'idle', latest: '', url: '' },

  draw() {
    const btn = $('check-updates');
    if (!btn) { return; }
    const { status, latest } = this.state;
    const map = {
      idle: [words.updCheck, '', '', 'reset', ''],
      checking: [words.updChecking, '', '', 'reset', 'is-checking'],
      latest: [words.updLatest, words.updLatestSub, '', 'check', 'is-latest'],
      available: [words.updNew.replace('{v}', latest), words.updNewSub, '↗', 'download', 'is-new'],
      error: [words.updError, words.updErrorSub, '', 'warn', 'is-error'],
    };
    const [title, sub, arrow, ic, cls] = map[status] || map.idle;
    btn.className = cls ? `upd-btn ${cls}` : 'upd-btn';
    btn.disabled = status === 'checking';
    btn.querySelector('use').setAttribute('href', `#i-${ic}`);
    btn.querySelector('.upd-title').textContent = title;
    btn.querySelector('.upd-sub').textContent = sub;
    btn.querySelector('.upd-arrow').textContent = arrow;
    $('app-version').textContent = this.version ? words.version.replace('{v}', this.version) : '';
    $('portable-badge').hidden = !this.portable;
  },
  apply(result) {
    this.state = { status: result && result.status || 'error', latest: result && result.latest || '', url: result && result.url || '' };
    this.draw();
  },
  click() {
    if (this.state.status === 'checking') { return; }
    if (this.state.status === 'available' && this.state.url) {
      menu.open(false);
      ask('open_updates', this.state.url);
      return;
    }
    this.state = { status: 'checking', latest: '', url: '' };
    this.draw();
    ask('check_updates').catch(() => this.apply({ status: 'error' }));
  },
};
$('check-updates').onclick = () => updatesUi.click();
$('open-github').onclick = () => { menu.open(false); ask('open_updates'); };
addEventListener('pointerdown', e => { if (!e.target.closest('.menu')) { menu.open(false); } });
addEventListener('blur', () => menu.open(false));
addEventListener('keydown', e => { if (e.key === 'Escape') { menu.open(false); wide(false); } });

// Файл, который уронили на окно, браузер открыл бы вместо программы
function give(files) {
  if (!files.length || meet.page || on('post')) { return; }
  const way = on('find') ? 'own' : !on('start') ? menu.local ? 'own' : 'web' : tab === 'own' ? 'own' : 'web';
  if (on('start') && tab === 'chat' && !on('work') && !example(texts.chat)) { texts.own = texts.chat || texts.own; }     // слова уже написаны: они о картинке
  send('drop', [on('start') ? texts.own : '', way], files);
}
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); give(e.dataTransfer.files); });
addEventListener('contextmenu', e => { if (!e.target.matches('textarea, input[type=text]')) { e.preventDefault(); } });

/* --- новости от программы --- */

news.window = state => {
  document.body.classList.toggle('big', state.big);
  $('maximize').title = state.big ? words.restore : words.maximize;
  if ('chat' in state) { chatLinked = !!state.chat; syncChatDock(); }
};
news.sheet = show;
news.fell = why => { preview.fall(); failed(why); };
news.work = work;
news.picture = cover => { now = { ...now, wall: null, seen: find.taken && now.seen || cover }; start('own'); };      // картинка легла на место: её видно за шагами. Готовую и так видно, большая ещё не открылась

news.chat = state => meet.hear(state);
news.updates = state => updatesUi.apply(state);

function say_all(language) {                           // все постоянные надписи на этом языке
  words = WORDS[language];
  menu.language = language;
  document.documentElement.lang = language;
  for (const node of document.querySelectorAll('[data-word]')) { node.textContent = words[node.dataset.word]; }
  for (const name of ['minimize', 'maximize', 'close']) { $(name).title = words[name]; }
  $('leave').textContent = words.leave;
  $('clip').title = $('clip').ariaLabel = words.clip;
  $('clear').title = $('clear').ariaLabel = words.erase.picture;
  $('orig').title = words.origHint;
  $('reset').title = $('reset').ariaLabel = words.reset;
  $('drop-chat').title = $('drop-chat').ariaLabel = words.closeChat;
  fillQuickWishes();
  preview.pause(preview.paused);
  menu.fill();
  updatesUi.draw();
}
const learn = (language, own) => { if (own) { WORDS[language] = own; } };      // слова этого языка лежат у программы, а не на странице
async function speak(language) {                       // язык сменил человек: лист рисуем заново
  if (language === menu.language) { return; }
  const sample = words.ready.findIndex(x => x.what === texts.chat);
  learn(language, (await ask('choose', 'language', language)).words);
  if (sample >= 0) { texts.chat = WORDS[language].ready[sample].what; }
  say_all(language);
  if (meet.page) { meet.draw(); } else if (on('post')) { post.open(); } else if (on('find')) { find.open(); } else if (!on('work')) { const at = on('export') ? 'export' : ''; show({ ...await ask('begin'), at }); }
}

addEventListener('DOMContentLoaded', async () => {      // остальные файлы страницы уже на месте
  try {
    const { language, words: own, languages, met, version, portable, claude_sends, auto_close_chat, pixabay, chats, chat, site, ...state } = await ask('begin');
    Object.assign(menu, { chats, chat, site, languages });
    Object.assign(updatesUi, { version: version || '', portable: !!portable });
    find.has = pixabay;
    learn(language, own);
    say_all(language);
    document.documentElement.style.setProperty('--shape', Math.min(2.4, Math.max(1.33, screen.width / screen.height)));
    for (const box of document.querySelectorAll('.claude')) { box.checked = claude_sends; }
    for (const box of document.querySelectorAll('.autoclose')) { box.checked = auto_close_chat !== false; }
    now = state;
    if (met) { show(state); } else { meet.open('a'); }
  } finally { ask('shown'); }                          // и когда что-то сорвалось: невидимое окно человеку не закрыть
});
