'use strict';
/* Первый запуск: листы А (вся программа в трёх картинках), Б (чат) и В (куда ставить обои). Лист Г это обычный первый
   лист с примерами, он в app.js. */

const meet = {
  page: '',                                            // a, b или c. Пусто: знакомство позади
  fresh: false,                                        // оно было только что: внизу ещё видны точки
  alone: false,                                        // выбрали «Без интернета»: начнём со своей картинки, чат ей не нужен
  picked: '', is: '', why: '',                         // на какой чат нажали и что с ним: open, login, ready, closed, trouble
  found: null,                                         // программы для обоев

  open(page) {
    this.page = page;
    document.body.classList.remove('start', 'tune', 'draft', 'first', 'page-a', 'page-b', 'page-c');
    document.body.classList.add('meet', 'page-' + page);
    this.draw();
    if (page === 'c') { this.look(); }
  },
  draw() {
    dots('abc'.indexOf(this.page));
    $('hint').classList.remove('trouble');
    $('hint').textContent = this.page === 'a' ? words.aHint : this.page === 'b' ? words.bSkip : '';
    $('next').disabled = false;
    $('next').className = 'main';
    $('next').textContent = this.page === 'a' ? words.begin : words.onward;
    if (this.page === 'b') { this.chats(); this.tell(); }
    if (this.page === 'c') { this.homes(); }
  },
  next() {
    if (this.page === 'a') { this.open('b'); } else if (this.page === 'b') { this.open('c'); } else {
      ask('meet').then(state => {
        this.page = '';
        this.fresh = true;
        document.body.classList.remove('meet', 'page-c');
        $('next').className = 'main';
        show(state);
        if (this.alone) { turn('own'); }
      });
    }
  },
  back() { this.open(this.page === 'c' ? 'b' : 'a'); },

  /* --- лист Б --- */

  chats() {
    const own = menu.chats.find(c => c.id === 'other'), list = menu.chats.filter(c => c.id !== 'other');
    $('cards').replaceChildren(...[...list, own || { id: 'other', name: words.other }, { id: 'alone', name: words.offline }].map(c => {
      const on = c.id === this.picked, card = make('div', { className: 'card', role: 'radio', tabIndex: 0 }, make('b', { textContent: c.name }));
      card.setAttribute('aria-checked', on);
      if (c.id === 'other' && on) { card.append(this.address(own)); } else {
        card.append(make('span', { textContent: { other: words.bAddress, claude: words.bPress, alone: words.bAlone }[c.id] || words.bFree }));
      }
      card.onclick = e => { if (e.target.tagName !== 'INPUT') { this.pick(c.id); } };
      card.onkeydown = e => { if (e.target === card && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); this.pick(c.id); } };
      return card;
    }));
    $('risk').hidden = this.picked !== 'claude';
    const now = menu.chats.find(c => c.id === this.picked);
    $('enters').hidden = !!now && !now.sends;          // честно: здесь Enter нажимает человек
  },
  address(own) {
    const wrong = this.is === 'wrong';                 // не подошло: пусть поправит, а не вписывает заново
    const field = make('input', { type: 'text', value: wrong ? this.typed : own ? menu.site : '', placeholder: 'https://', spellcheck: false, autocomplete: 'off', ariaLabel: words.bAddress });
    field.classList.toggle('wrong', wrong);
    field.oninput = () => field.classList.remove('wrong');
    field.onkeydown = e => { if (e.key === 'Enter') { this.go(field); } };
    field.onpaste = () => setTimeout(() => this.go(field));
    return field;
  },
  async go(field) {                                    // открыть сайт, адрес которого вписали
    const chats = await ask('site', field.value);
    if (this.picked !== 'other') { return; }           // пока там отвечали, человек выбрал другой чат
    if (!chats) {
      this.typed = field.value;
      this.hear({ is: 'wrong', why: chats === false ? words.bSilent : words.bWrong });
      $('cards').querySelector('input').focus();
      return;
    }
    menu.take(chats);
    this.picked = chats.chat;
    this.start();
  },
  async pick(id) {
    const again = id === this.picked;
    this.picked = id;
    this.alone = id === 'alone';
    if (this.alone) {                                  // открывать и ждать нечего
      ask('stop');
      this.hear({ is: 'ready' });
      return;
    }
    if (id === 'other' && (again || !menu.chats.some(c => c.id === id))) {             // адреса ещё нет или его меняют
      ask('stop');
      this.hear({ is: '' });
      $('cards').querySelector('input').focus();
      return;
    }
    if (again && ['open', 'login', 'late', 'ready'].includes(this.is)) { return; }
    this.hear({ is: 'open' });
    menu.take(await ask('choose', 'chat', id));
    this.start();
  },
  start() { this.hear({ is: 'open' }); ask('enter'); },
  hear({ is, why = '' }) {                             // новость о чате
    Object.assign(this, { is, why });
    clearTimeout(this.timer);
    // Поле могло не найтись по нашей вине. Человека в этом месте не запираем: через минуту пускаем дальше и так
    if (is === 'login') { this.timer = setTimeout(() => { this.is = 'late'; this.tell(); }, 60000); }
    if (this.page === 'b') { this.chats(); this.tell(); }
  },
  tell() {
    const text = { '': this.picked === 'other' ? words.bPaste : words.bPick, open: words.bOpen, login: words.bLogin, late: words.bLogin, ready: this.alone ? words.bNoChat : menu.chats.find(c => c.id === this.picked)?.model ? words.bModel : words.bReady, closed: words.bClosed }[this.is] || this.why;
    $('wait').className = this.is;
    $('wait').replaceChildren(...(this.is ? [icon(this.is === 'ready' ? 'check' : ['closed', 'wrong', 'trouble'].includes(this.is) ? 'cross' : 'dots')] : []), text);
    $('next').disabled = !['ready', 'late'].includes(this.is);
    $('next').className = this.is === 'late' ? 'plain' : 'main';
    $('hint').textContent = $('next').disabled ? words.bSkip : '';
  },

  /* --- лист В --- */

  async look() {                                       // программу могут поставить прямо сейчас: смотрим каждые две секунды
    clearTimeout(this.watch);
    const got = await ask('places').catch(() => null);
    if (this.page !== 'c') { return; }
    this.watch = setTimeout(() => this.look(), 2000);
    if (got && JSON.stringify(got.places) !== JSON.stringify(this.found)) { this.found = got.places; this.homes(); }
  },
  homes() {
    const found = this.found || [], none = this.found && !found.length;
    $('found').textContent = none ? words.noPlace : words.cTitle;
    $('homes').replaceChildren(...(none ? ['lively', 'engine'] : found.map(p => p.id)).map(id => {
      const place = found.find(p => p.id === id), row = make('div', { className: 'home' }, icon(place ? 'check' : 'cross'),
        make('b', { textContent: id === 'lively' ? 'Lively' : 'Wallpaper Engine' }),
        make('span', { textContent: !place ? words[id] : place.ready ? words.installed : words.unopened }));
      if (!place) {
        const button = make('button', { className: id === 'lively' ? 'main' : 'plain', textContent: id === 'lively' ? words.install : words.steam });
        button.onclick = () => ask('get', id);
        row.append(button);
      }
      return row;
    }));
    $('both').textContent = none ? words.installLater : found.length > 1 ? words.cBoth : found.length ? words.cOne.replace('{name}', found[0].name) : '';
    $('next').textContent = none ? words.skip : words.onward;
    $('next').className = none ? 'plain' : 'main';
    $('next').disabled = !this.found;
  },
};

function dots(at) {                                    // какой по счёту лист знакомства. -1: точек нет
  $('dots').hidden = at < 0;
  $('dots').replaceChildren(...[0, 1, 2, 3].map(i => make('i', { className: i === at ? 'on' : '' })));
}
