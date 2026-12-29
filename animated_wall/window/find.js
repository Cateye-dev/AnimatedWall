'use strict';
/* Лист «Взять готовую»: картинки из открытых собраний. Ищет программа (gallery.py), сюда приходят карточки и их маленькие
   картинки. Нажал на картинку, потом «Оживить», и дальше всё так же, как со своей. */

const FEW = 700;                                       // столько точек осталось до низа: пора искать дальше
const find = {
  topic: '', alive: new Set(), turn: 0, fresh: true,   // fresh: лист ещё не открывали
  cards: new Map(), chosen: '', from: 'chat',          // карточки по ключу и выбранная. from: с какой вкладки пришли
  busy: false, rest: false, empty: 0,                  // rest: есть ли что искать дальше. empty: сколько страниц подряд пришли пустыми
  taken: false,                                        // выбранную картинку как раз оживляют

  open() {
    preview.shut();
    sound(false);
    sheet('find');
    $('aura').classList.remove('on');
    $('title').textContent = words.fTitle;
    $('next').textContent = words.animate;
    $('f-what').placeholder = words.fWhat;
    $('f-wipe').title = $('f-wipe').ariaLabel = words.fWipe;
    $('f-free').parentElement.title = words.fFreeMore;
    this.chips();
    this.key();
    for (const card of this.cards.values()) { this.sign(card); }
    this.choose(this.chosen);
    if (this.fresh) { this.search(); } else { this.watch(); }
    $('f-what').focus();
  },
  leave() {                                            // модели на карточки смотреть больше не нужно
    clearTimeout(this.timer);
    this.see([]);
  },
  see(keys) { ask('visible', keys).catch(() => null); },                   // не вышло: спросим, когда список сдвинут
  close() {
    this.leave();
    turn(this.from);
  },

  chips() {                                            // темы (одиночный сегмент) и что должно ожить (множественные чипы)
    const chip = (id, name, press, glyph = '') => {
      const button = make('button', { className: 'topic' }, ...(glyph ? [icon(glyph)] : []), name);
      button.dataset.id = id;
      button.onclick = () => { press(); this.mark(); this.search(); };
      return button;
    };
    const icons = { water: 'water', sky: 'sky', stars: 'stars', fire: 'fire' };
    $('topics').replaceChildren(
      make('div', { className: 'topics-seg' }, ...Object.entries(words.fTopics).map(([id, name]) => chip(id, name, () => { this.topic = this.topic === id ? '' : id; }))),
      make('div', { className: 'topics-alive' }, words.fAlive, ...Object.entries(words.fKinds).map(([id, name]) => chip(id, name, () => { if (!this.alive.delete(id)) { this.alive.add(id); } }, icons[id]))));
    this.mark();
  },
  mark() {
    for (const chip of $('topics').querySelectorAll('button')) { chip.setAttribute('aria-pressed', chip.dataset.id === this.topic || this.alive.has(chip.dataset.id)); }
  },

  search() {
    const free = $('f-free').checked;
    this.fresh = false;
    this.cards.clear();
    this.eye.disconnect();
    this.near.clear();
    this.empty = 0;
    this.turn += 1;
    $('finds').className = '';
    $('finds').scrollTop = 0;
    $('finds').replaceChildren();
    $('f-wipe').hidden = !$('f-what').value;
    $('pixabay').hidden = free;
    this.choose('');
    this.rest = this.busy = false;
    if (this.topic === 'anime' && free) {              // рисуют его люди, и отдавать всем не обещали
      this.none(words.fAnime, words.fShow, () => { $('f-free').checked = false; this.search(); });
      return;
    }
    this.wait(12);
    ask('find', this.turn, $('f-what').value.trim(), this.topic, [...this.alive], free);
  },
  wait(many) {                                         // места для карточек, которые вот-вот придут
    this.busy = true;
    $('finds').append(...Array.from({ length: many }, () => make('span', { className: 'shot' }, make('i'))));
  },
  none(text, name = words.fAgain, press = () => this.search()) {      // вместо картинок одна строка и, если есть что нажать, кнопка
    hint('');
    $('finds').className = 'none';
    $('finds').replaceChildren(make('p', { textContent: text }), ...(name ? [make('button', { className: 'plain', textContent: name, onclick: press })] : []));
  },

  take({ turn, cards, more, done, trouble }) {         // нашлись ещё картинки
    if (turn !== this.turn) { return; }
    const waiting = $('finds').querySelectorAll('span.shot');
    cards.forEach((about, i) => { const card = this.card(about); if (waiting[i]) { waiting[i].replaceWith(card); } else { $('finds').append(card); } });
    if (cards.length) { this.empty = -1; }
    if (!done) { return; }
    for (const place of $('finds').querySelectorAll('span.shot')) { place.remove(); }
    this.empty += 1;
    this.busy = false;
    this.rest = more && this.empty < 4;                // четыре страницы подряд без новых картинок: хватит
    if (this.cards.size || this.rest) { this.further(); } else { this.none(...{ net: [words.fNoNet], busy: [words.fBusy] }[trouble] || [words.fNothing, '']); }
  },
  fell() {                                             // просьба сорвалась: больше её не ждём
    if (this.taken) { this.taken = false; this.watch(); }
    if (!this.busy) { return; }
    this.busy = this.rest = false;
    for (const place of $('finds').querySelectorAll('span.shot')) { place.remove(); }
    if (!this.cards.size) { this.none(words.failed); }
  },
  further() {                                          // до низа недалеко: ищем следующие
    const box = $('finds');
    if (!on('find') || this.busy || !this.rest || box.scrollHeight - box.scrollTop - box.clientHeight > FEW) { return; }
    this.wait(this.cards.size ? 4 : 12);
    ask('more');
  },

  card(about) {
    const image = make('img', { alt: '', draggable: false }), by = [about.author, about.licence].filter(Boolean).join(', ');
    const quick = make('span', { className: 'shot-go', textContent: words.fQuickGo });
    quick.onclick = e => { e.stopPropagation(); this.choose(about.key); this.go(); };
    const button = make('button', { className: 'shot', title: about.title }, make('i', {}, image, quick), make('b', { textContent: about.title }), make('span', { textContent: by }));
    if (about.small) { button.firstElementChild.append(make('em', { className: 'small', textContent: about.size })); }
    button.dataset.key = about.key;
    button.onclick = () => this.choose(about.key);
    button.ondblclick = () => this.go();
    button.onkeydown = e => { if (e.key === 'Enter' && this.chosen === about.key) { e.preventDefault(); this.go(); } };
    this.cards.set(about.key, { ...about, by, button, image });
    this.eye.observe(button);
    return button;
  },
  preview({ key, good }) {                             // маленькая картинка пришла. Не пришла: выбирать не из чего
    const card = this.cards.get(key);
    if (!card) { return; }
    if (good) { card.image.src = `/find/${key}.jpg`; this.watch(); return; }
    this.eye.unobserve(card.button);
    this.near.delete(key);
    card.button.remove();
    this.cards.delete(key);
    if (this.chosen === key) { this.choose(''); }
    this.further();
  },
  live({ key, kinds }) {                               // на этой картинке само оживёт вот что
    const card = this.cards.get(key);
    if (card) { card.kinds = kinds; this.sign(card); }
  },
  sign({ kinds, button }) {
    if (!kinds || !kinds.length) { return; }
    button.querySelector('.alive')?.remove();
    button.firstElementChild.append(make('em', { className: 'alive', title: words.fWill }, ...kinds.flatMap(kind => [icon(kind), words.fSees[kind]])));
  },

  // Какие карточки сейчас видны: только на них и смотрит модель
  near: new Set(),
  eye: new IntersectionObserver(all => {
    for (const { target, isIntersecting } of all) { if (isIntersecting) { find.near.add(target.dataset.key); } else { find.near.delete(target.dataset.key); } }
    find.watch();
  }, { root: $('finds') }),
  watch() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => { if (on('find') && this.near.size) { this.see([...this.near]); } }, 300);
  },

  choose(key) {
    const card = this.cards.get(key);
    this.chosen = card ? key : '';
    for (const { button } of this.cards.values()) { button.setAttribute('aria-pressed', button.dataset.key === this.chosen); }
    $('next').disabled = !card;
    if (!card) { hint(words.fHint); return; }
    hint([words.fName.replace('{name}', card.title), card.by, card.size].filter(Boolean).join(', ') + '. ' + (card.free ? '' : words.fMine + ' '));
    $('hint').append(make('button', { className: 'link', textContent: words.fPage, onclick: () => ask('origin', key) }));
  },
  go() {
    if (!this.chosen || on('work')) { return; }
    this.leave();
    now.seen = `/find/${this.chosen}.jpg`;             // её видно за шагами, пока качается большая
    this.taken = true;
    ask('take', this.chosen);
  },

  /* --- свой ключ Pixabay --- */
  has: false,                                          // ключ уже вписан
  key() {
    const field = make('input', { type: 'text', placeholder: words.fKey, ariaLabel: words.fKey, spellcheck: false, autocomplete: 'off' });
    const put = async text => {
      const good = await ask('pixabay', text);
      if (!good) { field.classList.add('wrong'); field.title = words.fBadKey; return; }
      this.has = !!text;
      menu.open(false);
      this.key();
      this.search();
    };
    field.oninput = () => { field.classList.remove('wrong'); field.title = ''; };
    field.onkeydown = e => { if (e.key === 'Enter' && field.value.trim()) { put(field.value.trim()); } };
    $('pixabay').lastElementChild.replaceChildren(...this.has
      ? [make('p', { textContent: words.fHasKey }), make('button', { className: 'plain', textContent: words.fDropKey, onclick: () => put('') })]
      : [make('p', { textContent: words.fNoKey }), make('button', { className: 'plain', textContent: words.fGetKey, onclick: () => ask('pixabay_page') }), field]);
  },
};

$('ready').onclick = () => { find.from = tab; find.open(); };
$('f-what').onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { find.search(); } };
$('f-wipe').onclick = () => { $('f-what').value = ''; $('f-what').focus(); find.search(); };
$('f-free').onchange = () => find.search();
$('finds').onscroll = () => find.further();
new ResizeObserver(() => find.further()).observe($('finds'));
news.finds = found => find.take(found);
news.preview = shot => find.preview(shot);
news.alive = seen => find.live(seen);
