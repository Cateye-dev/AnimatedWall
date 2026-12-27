/* Animated Wall: переходник. Обои написаны под функции Lively, здесь их вызывает Wallpaper Engine. */
(function () {
  'use strict';
  var names = /*NAMES*/{};          // имя в Wallpaper Engine: [имя в обоях, вид]
  var audio = /*AUDIO*/false;       // обои слушают музыку
  var foreign = /*FOREIGN*/false;   // обои написал чат

  function later(error) { setTimeout(function () { throw error; }, 0); }

  // Настройки. При запуске приходят все сразу, потом только изменённые.
  function hex(value) {
    return '#' + String(value).trim().split(/\s+/).slice(0, 3).map(function (part) {
      var n = Math.round(Math.min(1, Math.max(0, Number(part) || 0)) * 255).toString(16).toUpperCase();
      return n.length < 2 ? '0' + n : n;
    }).join('');
  }
  var listener = window.wallpaperPropertyListener = window.wallpaperPropertyListener || {};
  listener.applyUserProperties = function (all) {
    if (typeof livelyPropertyListener !== 'function') { return; }
    for (var key in names) {
      if (!all[key]) { continue; }
      var value = all[key].value, kind = names[key][1];
      if (kind === 'color') { value = hex(value); }
      else if (kind === 'checkbox') { value = value === true || value === 'true'; }
      else { value = Number(value); }
      try { livelyPropertyListener(names[key][0], value); } catch (e) { later(e); }
    }
  };
  listener.applyGeneralProperties = function (all) { if (all.fps > 0 && window.awFrameRate) { window.awFrameRate(all.fps); } };   // frames.js

  // Пауза
  listener.setPaused = function (paused) {
    var text = JSON.stringify({ IsPaused: !!paused });
    if (foreign) { window.postMessage(['playback', text], '*'); }      // код от чата не умеет перерисоваться на паузе, если сменился размер: за этим следит cage.py
    else if (typeof livelyWallpaperPlaybackChanged === 'function') { livelyWallpaperPlaybackChanged(text); }
  };

  // Звук: 64 числа левого уха и 64 правого, громкость любая. Обои ждут 128 чисел от 0 до 1 от басов к верхам.
  if (audio && window.wallpaperRegisterAudioListener) {
    var mono = new Array(65), peak = 0, heard = 0;
    window.wallpaperRegisterAudioListener(function (raw) {
      if (typeof livelyAudioListener !== 'function') { return; }
      var now = performance.now(), loud = 0, out = new Array(128), i;
      for (i = 0; i < 64; i++) {
        mono[i] = ((raw[i] || 0) + (raw[i + 64] || 0)) / 2;
        if (mono[i] > loud) { loud = mono[i]; }
      }
      peak = Math.max(loud, peak * Math.exp(-0.5 * (now - heard) / 1000), 0.02);   // самое громкое за последнее время
      heard = now;
      for (i = 0; i < 64; i++) { mono[i] = Math.sqrt(Math.min(1, mono[i] / peak)); }
      mono[64] = mono[63];
      for (i = 0; i < 64; i++) { out[2 * i] = mono[i]; out[2 * i + 1] = (mono[i] + mono[i + 1]) / 2; }
      livelyAudioListener(out);
    });
  }
})();
