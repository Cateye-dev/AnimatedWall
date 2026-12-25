/* Animated Wall: частота кадров. Чаще, чем нужно, обои не рисуют: 60 в секунду, а в Wallpaper Engine столько, сколько
   выбрал человек (она сама не ограничивает, только сообщает, а пока не сообщила, держим 30). Если код от чата тяжёл для
   этого компьютера, рисуем реже: движение идёт по времени, поэтому от этого не замедлится. */
(function () {
  'use strict';
  var frame = window.requestAnimationFrame.bind(window), clock = performance.now.bind(performance);
  var fps = /*FPS*/30, saving = /*SAVING*/false, limit = 999, waiting = [], asked = false, before = 0, saved = 0, last = 0;
  var shown = 0, busy = 0, real = 0, count = 0, slow = 0, since = 0, pause = 60000;
  function ask() { if (!asked) { asked = true; frame(tick); } }
  function tick(now) {
    asked = false;
    var rate = Math.min(fps, limit), gap = 1000 / rate, list = waiting, from, i;
    saved += Math.min(now - before, 1000);
    before = now;
    if (saved < gap - 0.5) { ask(); return; }
    saved = Math.max(0, saved - gap) % gap;
    waiting = [];
    from = clock();
    for (i = 0; i < list.length; i++) {
      if (list[i].run) { try { list[i].run(now); } catch (e) { later(e); } }
    }
    if (saving) { weigh(clock() - from, now, rate); }
  }
  function weigh(ms, now, rate) {                            // ms: сколько времени код рисовал этот кадр
    if (now - shown < 500) { busy += ms; real += now - shown; count++; }
    shown = now;
    if (real < 2000) { return; }
    var each = busy / count, gap = real / count, late = gap > 1400 / rate, up = limit < 30 ? 30 : 60, want;
    busy = real = count = 0;
    slow = late || each * rate > (rate > 30 ? 150 : 600) ? slow + 1 : 0;      // чаще 30 рисуем, только если это легко: до 15% одного ядра. Реже 30, только если иначе никак
    if (slow > 1) {
      want = Math.min(600 / each, late && gap > 40 && each < gap / 2 ? 650 / gap : 30);      // кадры опаздывают, а код лёгкий: не успевает видеокарта
      limit = [30, 20, 15].filter(function (x) { return x <= want && x < rate; })[0] || 12; slow = 0; since = now; pause = Math.min(2 * pause, 1800000);
    } else if (limit < fps && now - since > pause && each * up < (up > 30 ? 120 : 450)) { limit = up > 30 ? 999 : 30; since = now; }      // вдруг мешала другая программа: пробуем чаще
  }
  function later(error) { setTimeout(function () { throw error; }, 0); }
  window.requestAnimationFrame = function (run) {
    // Одну и ту же функцию дважды за кадр не ставим: после паузы обои иначе рисовали бы всё по два раза
    for (var i = 0; i < waiting.length; i++) { if (waiting[i].run === run) { return waiting[i].id; } }
    waiting.push({ id: ++last, run: run });
    ask();
    return last;
  };
  window.cancelAnimationFrame = function (id) {
    for (var i = 0; i < waiting.length; i++) { if (waiting[i].id === id) { waiting[i].run = null; } }
  };
  window.awFrameRate = function (value) { if (value > 0) { fps = value; } };
})();
