'use strict';
/* Лист 7: публикация в Steam Workshop. Всё заполняем здесь, последние нажатия человек делает в самой Wallpaper Engine. */

const post = {
  about: null, late: new Map(),                        // late: поле и таймер, если его слова ещё не записаны

  async open() {
    const about = await ask('post');
    if (!about) { return; }                            // Wallpaper Engine успели убрать с компьютера
    this.about = about;
    preview.shut();
    sound(false);
    sheet('post');
    $('s-title').value = about.title;
    $('s-story').value = about.story;
    this.list('genre', about.genres);
    this.list('rating', Object.entries(words.sAges));
    $('s-cover').src = about.cover;
    this.steps();
    $('next').textContent = words.sOpen;
    this.check();
  },
  list(name, items) {
    $('s-' + name).replaceChildren(...items.map(([value, textContent]) => make('option', { value, textContent })));
    $('s-' + name).value = this.about[name];
  },
  // Кнопки называем так, как они подписаны в самой Wallpaper Engine у этого человека
  steps() {
    const put = text => text.replace(/\{(\w+)\}/g, (_, name) => name === 'title' ? $('s-title').value.trim() : this.about.labels[name]);
    $('s-steps').replaceChildren(...words.sSteps.map(([what, more]) => make('li', {}, put(what), make('span', { textContent: put(more) }))));
  },
  check() {                                            // без названия публиковать нельзя
    const empty = !$('s-title').value.trim();
    $('s-title').classList.toggle('wrong', empty);
    $('next').disabled = empty;
    $('s-where').textContent = $('s-rating').value === 'Everyone' ? words.sWhere : words.sSafe;
    hint(empty ? words.sNoTitle : words.sHint);
  },
  save(name) {
    clearTimeout(this.late.get(name));
    this.late.delete(name);
    return ask('fill', name, $('s-' + name).value).catch(e => { this.late.set(name, 0); throw e; });      // не записалось: ещё раз со следующим нажатием
  },
  write(name) {                                        // на диск пишем, когда рука остановилась
    clearTimeout(this.late.get(name));
    this.late.set(name, setTimeout(() => this.save(name), 400));
  },
  done() { return Promise.all([...this.late.keys()].map(name => this.save(name))); },
  async go() {
    $('next').disabled = true;
    hint(words.sOpening);
    await this.done();
    const trouble = await ask('to_engine');
    if (trouble) { this.opened(trouble); }
  },
  opened(trouble) {                                    // её окно открылось или нет
    if (!on('post')) { return; }
    $('next').disabled = false;
    hint(trouble ? words.trouble + trouble : words.sOpened, !!trouble);
  },
  async close() {
    await this.done().catch(() => null);               // записать не вышло, но уйти отсюда можно всегда
    show({ ...await ask('begin'), at: 'export' });
  },
};
for (const name of ['title', 'story']) {
  $('s-' + name).oninput = () => { post.check(); post.steps(); post.write(name); };
}
for (const name of ['genre', 'rating']) { $('s-' + name).onchange = () => { post.check(); post.save(name); }; }
$('workshop').onclick = () => post.open();
news.engine = trouble => post.opened(trouble);
