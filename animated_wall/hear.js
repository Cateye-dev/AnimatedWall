/* На что похожа просьба словами. Работает без сети, в том же ONNX Runtime Web, что и look.js.
   Модель USER2-small (deepvk, Apache 2.0) превращает фразу в 384 числа, а таблица table.bin говорит, на какую из наших вещей она
   похожа. Модель только называет вещь: цвет, сколько и куда берут из самих слов (things.py), а рисует движок (engine.js). */
(function () {
  'use strict';
  var WHAT = null, base = null, out = null, rank = null, W = null, H = 0, session = null, START = 50281, END = 50282;

  // table.bin: 'AWW1', сколько вещей, сколько чисел у фразы, сколько слияний (uint32), имена вещей (uint32 длина и текст),
  // 256 кусочков для байтов (uint16), слияния по три числа (uint16: левый, правый, что вышло; порядок и есть важность), веса (float32)
  function open(buf) {
    var v = new DataView(buf), n = v.getUint32(4, true), at = 20, len = v.getUint32(16, true), m = v.getUint32(12, true), i;
    if (v.getUint32(0, false) !== 0x41575731) { throw new Error('table.bin: не тот файл'); }
    H = v.getUint32(8, true);
    WHAT = new TextDecoder().decode(new Uint8Array(buf, at, len)).split(' '); at += len; at += at % 2;
    base = new Uint16Array(buf.slice(at, at + 512)); at += 512;
    var t = new Uint16Array(buf.slice(at, at + m * 6)); at += m * 6;
    out = new Uint16Array(m); rank = new Map();
    for (i = 0; i < m; i++) { rank.set(t[i * 3] * 65536 + t[i * 3 + 1], i); out[i] = t[i * 3 + 2]; }
    W = new Float32Array(buf.slice(at, at + (H + 1) * n * 4));
  }

  // Текст в номера кусочков, точно как tokenizer.json модели
  function pieces(text) {
    var words = text.normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim(), ids = [START];
    words = ('classification: ' + words).match(/'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+/gu) || [];
    words.forEach(function (w) {
      var a = Array.from(new TextEncoder().encode(w), function (b) { return base[b]; });
      while (a.length > 1) {
        var best = Infinity, at = -1;
        for (var i = 0; i < a.length - 1; i++) { var r = rank.get(a[i] * 65536 + a[i + 1]); if (r !== undefined && r < best) { best = r; at = i; } }
        if (at < 0) { break; }
        a.splice(at, 2, out[best]);
      }
      Array.prototype.push.apply(ids, a);
    });
    if (ids.length > 255) { ids.length = 255; }
    ids.push(END);
    return ids;
  }
  function tensor(a) { return new ort.Tensor('int64', BigInt64Array.from(a, BigInt), [1, a.length]); }

  window.awEar = async function (model, table) {
    ort.env.wasm.numThreads = 1; ort.env.wasm.wasmPaths = '/';
    open(await (await fetch(table)).arrayBuffer());
    session = await ort.InferenceSession.create(model, { executionProviders: ['wasm'] });
  };
  // [[вещь, уверенность]], самая похожая первая
  window.awHear = async function (text) {
    var ids = pieces(text), feed = {}, n = WHAT.length, v = new Float64Array(H), s = new Float64Array(n), i, j;
    session.inputNames.forEach(function (k) { feed[k] = tensor(k === 'input_ids' ? ids : ids.map(function () { return k === 'attention_mask' ? 1 : 0; })); });
    var y = (await session.run(feed))[session.outputNames[0]], len = 0, sum = 0;
    for (i = 0; i < ids.length; i++) { for (j = 0; j < H; j++) { v[j] += y.data[i * H + j]; } }
    for (j = 0; j < H; j++) { len += v[j] * v[j]; }
    len = Math.sqrt(len) || 1;
    for (i = 0; i < n; i++) { s[i] = W[H * n + i]; for (j = 0; j < H; j++) { s[i] += v[j] / len * W[j * n + i]; } }
    var top = Math.max.apply(null, s);
    for (i = 0; i < n; i++) { sum += Math.exp(s[i] - top); }
    return WHAT.map(function (w, i) { return [w, Math.exp(s[i] - top) / sum]; }).sort(function (a, b) { return b[1] - a[1]; });
  };
})();
