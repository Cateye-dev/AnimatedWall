/* Animated Wall: замок на чужом коде. Первый скрипт страницы, раньше всего, что написал чат.
   Запрет на сеть в самом файле (CSP) не останавливает WebRTC, подсказку preconnect, новые окна и уход на другую страницу. Поэтому
   лишние функции отсюда убраны. Но у каждой новой рамки свой нетронутый набор функций, так что рамок, а заодно ссылок и форм, здесь
   не создать никаким способом. Всё нужное замок берёт себе заранее: чужой код может подменить любую общую функцию. */
(function () {
  'use strict';
  var call = Function.prototype.call.bind(Function.prototype.call), text = String, cut = String.prototype.slice, exec = RegExp.prototype.exec;
  var page = Document.prototype, make = page.createElement, makeNS = page.createElementNS, open = page.open, write = page.write, close = page.close;
  var makeDocument = DOMImplementation.prototype.createDocument, define = CustomElementRegistry.prototype.define, prevent = Event.prototype.preventDefault, door;

  function pattern(source) { var r = new RegExp(source, 'i'); r.exec = exec; return r; }
  var NAME = pattern('^(?:[^:]*:)?(?:/*BANNED*/)$'), TAG = pattern(/*TAG*/'');

  // Запрещённый тег становится незнакомым: сразу за именем встаёт знак \v. В скриптах это обычный пробел, поэтому код не портится
  function tame(html) {
    for (var out = '', m = call(TAG.exec, TAG, html), at; m; m = call(TAG.exec, TAG, html)) {
      at = m.index + m[0].length;
      out += call(cut, html, 0, at) + '\v';
      html = call(cut, html, at);
    }
    return out + html;
  }
  function harmless(name) { name = text(name); return call(NAME.exec, NAME, name) ? name + '-' : name; }

  function lock() {
    ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport', 'Worker', 'SharedWorker', 'open', 'documentPictureInPicture', 'XSLTProcessor', 'Notification', 'PaymentRequest',
      'PresentationRequest', 'showOpenFilePicker', 'showSaveFilePicker', 'showDirectoryPicker'].forEach(function (name) { delete window[name]; });
    ['alert', 'confirm', 'prompt', 'print', 'close'].forEach(function (name) { window[name] = function () {}; });
    // Буфер обмена, микрофон, камера, устройства. Остаётся только то, что рассказывает о самом браузере
    Object.getOwnPropertyNames(Navigator.prototype).forEach(function (name) {
      if (!/^(?:constructor|gpu|app\w+|product(?:Sub)?|vendor(?:Sub)?|platform|userAgent(?:Data)?|languages?|onLine|webdriver|\w+Enabled|plugins|mimeTypes|hardwareConcurrency|deviceMemory|maxTouchPoints|userActivation|connection|scheduling|getGamepads|getBattery|vibrate|doNotTrack)$/.test(name)) { delete Navigator.prototype[name]; }
    });
    // Отчёт об ошибке умеет выдать любую функцию, которая в эту минуту работает, в том числе настоящую, спрятанную здесь
    Object.defineProperty(Error, 'prepareStackTrace', { value: undefined, configurable: false, writable: false });

    // Настоящим функциям отдаём только готовые строки: чужой объект позвал бы свой код из самой их середины
    page.createElement = function (name) { return call(make, this, harmless(name)); };
    page.createElementNS = function (space, name) { return call(makeNS, this, space == null ? null : text(space), harmless(name)); };
    DOMImplementation.prototype.createDocument = function (space, name, type) { return call(makeDocument, this, space == null ? null : text(space), name === null ? null : harmless(name), type || null); };
    CustomElementRegistry.prototype.define = function (name, type) { return call(define, this, text(name), type); };      // без «на основе рамки»
    ['open', 'write', 'writeln', 'execCommand'].forEach(function (name) { page[name] = function () { throw new Error('document.' + name + ' в обоях не работает'); }; });
    // setHTML, streamHTML, parseHTML и будущие: через них тег пришёл бы мимо замка. Старые три остаются, их текст правит tame
    [Document, page, Element.prototype, CharacterData.prototype, DocumentFragment.prototype, ShadowRoot.prototype].forEach(function (what) {
      Object.getOwnPropertyNames(what).forEach(function (name) { if (/HTML/.test(name) && !/^(?:inner|outer|insertAdjacent|get)HTML$/.test(name)) { delete what[name]; } });
    });
    delete TrustedHTML.fromLiteral;
    trustedTypes.createPolicy('default', {
      createHTML: function (html) { return tame(html); },
      createScript: function (code, type, where) { return where === 'Location href' ? null : code; },
      createScriptURL: function () { return null; }
    });
    door = trustedTypes.createPolicy('wall', { createHTML: function (html) { return html; } });
    // Уйти на другую страницу через Navigation API: глушим и методы, и событие
    if (typeof Navigation !== 'undefined' && Navigation.prototype) {
      ['navigate', 'reload', 'traverseTo', 'back', 'forward'].forEach(function (name) {
        try { Navigation.prototype[name] = function () { return { committed: Promise.resolve(), finished: Promise.resolve() }; }; } catch (e) {}
      });
    }
    navigation.addEventListener('navigate', function (e) { call(prevent, e); }, true);
  }
  try { lock(); } catch (e) { window.stop(); throw e; }      // замок не встал: чужому коду лучше не начинаться

  return function (html) {
    call(open, document); call(write, document, door.createHTML(html)); call(close, document);
    try { navigation.addEventListener('navigate', function (e) { call(prevent, e); }, true); } catch (e) {}
  };      // только для нас: записать сюда сами обои
})();
