/* Animated Wall: что на картинке и где, без чата и без сети. Работает в том же невидимом браузере, что и masks.js.
   Крошечная модель EfficientViT-Seg B1 говорит про каждое место, на что оно похоже: 150 видов вещей. Отсюда берём небо,
   воду и окна. Огня, свечей и луны модель не знает, их находим по цвету и яркости.
   Само двигается только то, в чём модель уверена. Проверка простая: показываем ей картинку второй раз, отражённую в
   зеркале. Если ответы разошлись, место стоит, пока человек сам его не включит. Лучше постоит настоящая река, чем
   поплывёт гора.
   Ответ в том же виде, что разметка от чата, поэтому дальше с ним работают scene.clean и masks.js. */
(function () {
  'use strict';
  var GROUPS = {                                             // номера видов в списке ADE20K, с нуля
    sky: [2], sea: [26], river: [60, 113], lake: [21, 128, 109], glass: [8], hearth: [49], lamp: [36, 82, 85, 87, 134],
    home: [1, 25, 48, 79, 84], pane: [8, 18], figure: [12], animal: [126], still: [16, 34, 46, 13, 9, 29, 4, 17, 66, 72, 12, 126], plants: [4, 9, 17, 29, 66, 68, 72],
    foliage: [4, 17, 66, 72], fabric: [18, 86, 114, 148, 149], curtain: [18], boat: [76, 103], sign: [43, 143],
    street: [1, 2, 4, 6, 9, 11, 13, 16, 21, 25, 26, 29, 32, 34, 46, 48, 52, 60, 61, 68, 72, 84, 87, 91, 94, 113, 128],
    inside: [3, 5, 7, 10, 14, 15, 18, 19, 23, 24, 28, 30, 33, 35, 36, 37, 39, 45, 47, 49, 50, 53, 62, 63, 64, 65, 70, 71, 73, 74, 75],
    room: [0, 3, 5, 7, 10, 15, 18, 19, 22, 23, 24, 27, 28, 30, 33, 35, 36, 39, 44, 45, 47, 49, 57, 62, 64, 70, 71, 73, 85, 97, 110, 131, 134] };
  var SURE = 0.78, ARGUE = 0.14, SIDE = 512, W = 640, H, N;

  // ---- модель ----
  function input(image, w, h, mirror) {
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), d, x = new Float32Array(3 * w * h), i, n = w * h;
    cv.width = w; cv.height = h; g.imageSmoothingQuality = 'high';
    if (mirror) { g.translate(w, 0); g.scale(-1, 1); }
    g.drawImage(image, 0, 0, w, h); d = g.getImageData(0, 0, w, h).data;
    for (i = 0; i < n; i++) { x[i] = (d[4 * i] / 255 - 0.485) / 0.229; x[n + i] = (d[4 * i + 1] / 255 - 0.456) / 0.224; x[2 * n + i] = (d[4 * i + 2] / 255 - 0.406) / 0.225; }
    return x;
  }
  async function look(session, image, mirror) {              // для каждой группы: насколько место на неё похоже, от 0 до 1
    var r = image.naturalWidth / image.naturalHeight, w = r >= 1 ? Math.ceil(r * SIDE / 32) * 32 : SIDE, h = r >= 1 ? SIDE : Math.ceil(SIDE / r / 32) * 32;
    var y = (await session.run({ x: new ort.Tensor('float32', input(image, w, h, mirror), [1, 3, h, w]) })).y, all = y.dims[1], hh = y.dims[2], ww = y.dims[3], n = hh * ww, d = y.data, out = { w: ww, h: hh }, names = Object.keys(GROUPS), i, k, c;
    var sum = new Float32Array(n), top = new Float32Array(n).fill(-1e9);
    for (k = 0; k < all; k++) { for (i = 0; i < n; i++) { if (d[k * n + i] > top[i]) { top[i] = d[k * n + i]; } } }
    for (k = 0; k < all; k++) { for (i = 0; i < n; i++) { d[k * n + i] = Math.exp(d[k * n + i] - top[i]); sum[i] += d[k * n + i]; } }
    names.forEach(function (name) {
      var p = out[name] = new Float32Array(n);
      GROUPS[name].forEach(function (k) { for (i = 0; i < n; i++) { c = mirror ? (i / ww | 0) * ww + ww - 1 - i % ww : i; p[c] += d[k * n + i] / sum[i]; } });
    });
    out.water = out.sea.map(function (v, i) { return v + out.river[i] + out.lake[i]; });
    return out;
  }
  function grow(p, w, h) {                                   // до размера, в котором работает masks.js
    var o = new Float32Array(N), x, y;
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) {
      var u = Math.min(w - 1, Math.max(0, (x + 0.5) * w / W - 0.5)), v = Math.min(h - 1, Math.max(0, (y + 0.5) * h / H - 0.5)), a = u | 0, b = v | 0, c = Math.min(w - 1, a + 1), e = Math.min(h - 1, b + 1), s = u - a, t = v - b;
      o[y * W + x] = (p[b * w + a] * (1 - s) + p[b * w + c] * s) * (1 - t) + (p[e * w + a] * (1 - s) + p[e * w + c] * s) * t;
    } }
    return o;
  }
  function agree(a, b, k) { return grow(a[k].map(function (v, i) { return (v + b[k][i]) / 2; }), a.w, a.h); }      // среднее двух взглядов: прямого и в зеркало

  // ---- пятна и их обводка ----
  function pieces(m) { return awPieces(m, W, H); }
  function outline(s) {                                      // идём вдоль края пятна, держась за него левой рукой, потом выпрямляем до 56 точек
    var on = new Uint8Array(N), D = [[1, 0], [0, 1], [-1, 0], [0, -1]], x = s.list[0] % W, y = s.list[0] / W | 0, p = [], d = 0, x0, y0, eps = 1, q;
    s.list.forEach(function (j) { on[j] = 1; });
    s.list.forEach(function (j) { if (j < y * W + x) { x = j % W; y = j / W | 0; } });
    function at(a, b) { return a >= 0 && b >= 0 && a < W && b < H && on[b * W + a]; }
    x0 = x; y0 = y;                                          // углы клеток: слева от хода пусто, справа пятно
    do {
      p.push([x, y]);
      var ahead = [[at(x, y - 1), at(x, y)], [at(x, y), at(x - 1, y)], [at(x - 1, y), at(x - 1, y - 1)], [at(x - 1, y - 1), at(x, y - 1)]][d];
      d = ahead[0] ? (d + 3) % 4 : ahead[1] ? d : (d + 1) % 4;
      if (!ahead[0] && !ahead[1]) { p.pop(); continue; }
      x += D[d][0]; y += D[d][1];
    } while ((x !== x0 || y !== y0) && p.length < 4 * N);
    do { q = straight(p, eps); eps *= 1.35; } while (q.length > 56);
    return q.map(function (a) { return [+(100 * a[0] / W).toFixed(2), +(100 * a[1] / H).toFixed(2)]; });
  }
  function straight(p, eps) {
    var keep = new Uint8Array(p.length), st = [[0, p.length - 1]], far = 0, half = 0, i;
    for (i = 1; i < p.length; i++) { var l = Math.hypot(p[i][0] - p[0][0], p[i][1] - p[0][1]); if (l > far) { far = l; half = i; } }
    st = [[0, half], [half, p.length - 1]]; keep[0] = keep[half] = 1;
    while (st.length) {
      var s = st.pop(), a = p[s[0]], b = p[s[1]], dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1, most = 0, at = -1;
      for (i = s[0] + 1; i < s[1]; i++) { var h = dx || dy ? Math.abs((p[i][0] - a[0]) * dy - (p[i][1] - a[1]) * dx) / len : Math.hypot(p[i][0] - a[0], p[i][1] - a[1]); if (h > most) { most = h; at = i; } }
      if (most > eps) { keep[at] = 1; st.push([s[0], at], [at, s[1]]); }
    }
    return p.filter(function (_, i) { return keep[i]; });
  }

  // ---- место для движения: достаточно большое и такое, в котором модель уверена ----
  function place(a, b, name, least) {
    var p = a[name].map(function (v, i) { return (v + b[name][i]) / 2; }), n = p.length, i, sum = 0, all = 0, argue = 0, m;
    for (i = 0; i < n; i++) { if (p[i] > 0.5) { all++; sum += p[i]; } argue += a[name][i] > 0.5 !== b[name][i] > 0.5; }
    var got = { share: all / n, sure: sum / (all || 1), argue: argue / (all || 1), area: [], except: [], p: grow(p, a.w, a.h) };
    if (got.share < least) { return null; }
    got.ok = got.sure >= SURE && got.argue <= ARGUE;
    m = got.p.map(function (v) { return v > 0.5 ? 1 : 0; }); got.mask = new Uint8Array(N);
    pieces(m).filter(function (s) { return s.list.length > 0.0015 * N; }).forEach(function (s) { s.list.forEach(function (j) { got.mask[j] = 1; }); got.area.push(outline(s)); });
    pieces(got.mask.map(function (v) { return 1 - v; })).forEach(function (s) {       // просветы: скала в море, ветка перед небом
      if (s.x0 > 0 && s.y0 > 0 && s.x1 < W - 1 && s.y1 < H - 1 && s.list.length > 0.0006 * N) { got.except.push(outline(s)); } });
    return got;
  }

  // Мачты, провода и ветки перед небом модель не видит: она смотрит клетками по 8 точек. Находим их сами: они темнее неба вокруг и
  // растут от земли или от края картинки, а освещённый столб светлее и стоит на земле. Птицы и тёмные облака ни за что не держатся, их не трогаем. Возвращает куски по 40 точек: одной обводкой сеть проводов не описать
  function thin(px, sky, bolt) {
    var i, x, y, lum = new Float32Array(N), sum = new Float64Array((W + 1) * (H + 1)), cnt = new Float64Array((W + 1) * (H + 1)), dark = new Uint8Array(N), pale = new Uint8Array(N), wide = new Uint8Array(N), out = [], R = 11;
    var free = bolt ? sky.mask.map(function (v, i) { return v && !bolt[i] ? 1 : 0; }) : sky.mask;      // рядом с молнией всё кажется тёмным
    for (i = 0; i < N; i++) { lum[i] = 0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2]; }
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) { i = y * W + x; var j = (y + 1) * (W + 1) + x + 1; sum[j] = sum[j - 1] + sum[j - W - 1] - sum[j - W - 2] + (free[i] ? lum[i] : 0); cnt[j] = cnt[j - 1] + cnt[j - W - 1] - cnt[j - W - 2] + free[i]; } }
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) {
      i = y * W + x; if (!free[i]) { continue; }
      var a = Math.max(0, x - R), b = Math.min(W, x + R + 1), c = Math.max(0, y - R) * (W + 1), d = Math.min(H, y + R + 1) * (W + 1), n = cnt[d + b] - cnt[d + a] - cnt[c + b] + cnt[c + a], m = (sum[d + b] - sum[d + a] - sum[c + b] + sum[c + a]) / n;
      dark[i] = lum[i] < m - Math.max(9, 0.13 * m) ? 1 : 0; pale[i] = lum[i] > m + Math.max(12, 0.14 * m) ? 1 : 0;
    } }
    pieces(dark).forEach(function (s) {
      var n = s.list.length, w = s.x1 - s.x0 + 1, h = s.y1 - s.y0 + 1, held = 0;
      if (n < 12) { return; }
      s.list.forEach(function (j) { var x = j % W, y = j / W | 0; held += x < 2 || y < 2 || x > W - 3 || y > H - 3 || !sky.mask[Math.min(N - 1, j + 2 * W)] || !sky.mask[j - 2] || !sky.mask[j + 2] ? 1 : 0; });
      if (held && !(n > 0.5 * w * h && Math.min(w, h) > 14) && crisp(s.list)) { widen(s); }      // широкое и сплошное: это туча
    });
    pieces(pale).forEach(function (s) {                      // светлый столб прямой, тонкий и стоит на земле. Светлое облако таким не бывает
      var n = s.list.length, h = s.y1 - s.y0 + 1, foot = s.list.some(function (j) { return j >= s.y1 * W && !sky.mask[Math.min(N - 1, j + 2 * W)]; });
      if (h > 16 && n / h < 7 && h > 5 * n / h && foot) { widen(s); }
    });
    function crisp(list) {                                   // край у ветки и провода резкий со всех сторон, а тёмное место в тучах или синее рядом с облаком расплывается
      var on = new Uint8Array(N), steps = []; list.forEach(function (j) { on[j] = 1; });
      list.forEach(function (j) { [1, -1, W, -W].forEach(function (d) { var k = j + 2 * d; if (k >= 0 && k < N && sky.mask[k] && !on[k] && !on[j + d]) { steps.push(lum[k] - lum[j]); } }); });
      steps.sort(function (a, b) { return a - b; });
      return steps.length > 0 && steps[steps.length >> 2] > 9 && steps[steps.length >> 1] > 19;
    }
    function widen(s) { s.list.forEach(function (j) { for (var u = -2; u <= 2; u++) { for (var v = -2; v <= 2; v++) { var x = j % W + u, y = (j / W | 0) + v; if (x >= 0 && y >= 0 && x < W && y < H) { wide[y * W + x] = 1; } } } }); }
    for (y = 0; y < H; y += 40) { for (x = 0; x < W; x += 40) {
      var cell = new Uint8Array(N), any = 0; for (var q = y; q < Math.min(H, y + 40); q++) { for (var p = x; p < Math.min(W, x + 40); p++) { if (wide[q * W + p]) { cell[q * W + p] = 1; any++; } } }
      if (any) { pieces(cell).forEach(function (s) { if (s.list.length > 8) { out.push(outline(s)); } }); }
    } }
    out.mask = wide; return out;
  }

  // Молния: непрерывная ломаная линия на тёмном небе, намного светлее всего неба рядом. Ведём по ней путь строка за строкой и
  // судим по нему: у цепочки звёзд он дырявый и из точек, у следа самолёта, метеора и провода гладкий, буквы лежат строкой, а
  // просвет между проводами и край облака не светлее неба рядом. Слабую далёкую молнию берём только ночью и только холодную.
  // Она тонкая, поэтому смотрим вдвое мельче обычного. Возвращает место с запасом в 5 точек или null
  function bolts(image, sky) {
    var w = 2 * W, h = 2 * H, cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), px, i, k, x, y, lum = new Float32Array(w * h), sum = new Float64Array((w + 1) * (h + 1)), line = new Float32Array(N), at = new Int32Array(N), all = [], good, count = 0, light = 0, D = [[1, 0], [0, 1], [1, 1], [1, -1]];
    cv.width = w; cv.height = h; g.imageSmoothingQuality = 'high'; g.drawImage(image, 0, 0, w, h); px = g.getImageData(0, 0, w, h).data;
    function top(i) { return Math.max(px[4 * i], px[4 * i + 1], px[4 * i + 2]); }
    for (y = 0; y < h; y++) { var row = 0; for (x = 0; x < w; x++) { i = y * w + x; row += lum[i] = 0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2]; sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row; } }
    function rise(i, a, b) { var x = i % w, y = i / w | 0; return x - a < 0 || x + a >= w || y - Math.abs(b) < 0 || y + Math.abs(b) >= h ? -1 : lum[i] - Math.max(lum[i + b * w + a], lum[i - b * w - a]); }      // насколько точка светлее обоих соседей
    for (y = 0; y < h; y++) { for (x = 0; x < w; x++) {      // line: самый большой подъём, at: где он на большой картинке
      var c = (y >> 1) * W + (x >> 1); if (!sky.mask[c]) { continue; }
      i = y * w + x; count++; light += top(i); for (k = 0; k < 8; k++) { var r = k < 4 ? 3 : 5, v = rise(i, D[k & 3][0] * r, D[k & 3][1] * r); if (v > line[c]) { line[c] = v; at[c] = i; } }
    } }
    for (i = 0; i < N; i++) { if (line[i] > 26) { all.push(i); } }
    function part(v, share) { return v.sort(function (a, b) { return a - b; })[Math.min(v.length - 1, v.length * share | 0)] || 0; }
    function around(i) { var x = i % w, y = i / w | 0, x0 = Math.max(0, x - 14), x1 = Math.min(w, x + 15), y0 = Math.max(0, y - 14), y1 = Math.min(h, y + 15); return (sum[y1 * (w + 1) + x1] - sum[y0 * (w + 1) + x1] - sum[y1 * (w + 1) + x0] + sum[y0 * (w + 1) + x0]) / (x1 - x0) / (y1 - y0); }
    function path(s, up) {                                   // самый светлый путь вдоль куска, за шаг не дальше 3 точек вбок
      var a = up ? s.y0 : s.x0, b = up ? s.x0 : s.y0, n = (up ? s.y1 : s.x1) - a + 1, m = (up ? s.x1 : s.y1) - b + 1, best = new Float32Array(n * m), from = new Int16Array(n * m), p, q, t, end = 0, way = [];
      function cell(p, q) { return up ? (a + p) * W + b + q : (b + q) * W + a + p; }
      for (p = 0; p < n; p++) { for (q = 0; q < m; q++) {
        var now = Math.min(line[cell(p, q)], 90), most = p ? -1e9 : 0, f = q; if (p) { for (t = Math.max(0, q - 3); t <= Math.min(m - 1, q + 3); t++) { var z = best[(p - 1) * m + t] - 2 * Math.abs(t - q); if (z > most) { most = z; f = t; } } }
        best[p * m + q] = most + (now > 26 ? now : -12); from[p * m + q] = f; } }
      for (q = 0; q < m; q++) { if (best[(n - 1) * m + q] > best[(n - 1) * m + end]) { end = q; } }
      for (p = n - 1; p >= 0; p--) { way[p] = cell(p, end); end = from[p * m + end]; } return way;
    }
    function edge(j) { return [-3, 3, -3 * W, 3 * W].some(function (d) { return j + d >= 0 && j + d < N && !sky.mask[j + d]; }); }
    var spots = pieces(wider(all, 1)), signs = spots.filter(function (s) {      // яркие куски посреди неба, из таких состоит надпись
      var on = s.list.filter(function (j) { return line[j] > 26; }); return Math.hypot(s.x1 - s.x0, s.y1 - s.y0) > 10 && part(on.map(function (j) { return line[j]; }), 0.75) > 80 && on.filter(edge).length < 0.3 * on.length;
    });
    function letter(s) {                                     // рядом сбоку, на той же высоте, стоит кусок того же роста: это буква в слове. Букв выше четверти экрана не бывает
      var h = s.y1 - s.y0; return h < 0.25 * H && signs.some(function (t) {
        var tall = t.y1 - t.y0, aside = Math.max(s.x0 - t.x1, t.x0 - s.x1); return t !== s && tall > 0.4 * h && tall < 2.5 * h && Math.min(s.y1, t.y1) - Math.max(s.y0, t.y0) > 0.4 * Math.min(h, tall) && aside < 1.5 * h && aside > -0.4 * Math.min(s.x1 - s.x0, t.x1 - t.x0);
      });
    }
    good = spots.filter(function (s) {
      var a = s.x1 - s.x0, b = s.y1 - s.y0, up = b > a; if (Math.hypot(a, b) < 45 || b < 0.45 * a) { return false; }
      var way = path(s, up), on = way.filter(function (j) { return line[j] > 26; }), n = on.length, bend = [], dots = 0, held = 0, red = 0; if (n < 0.86 * way.length) { return false; }
      function spot(p) { var j = way[p]; return line[j] > 26 ? (up ? at[j] % w : at[j] / w | 0) / 2 : NaN; }
      for (var p = 6; p < way.length - 6; p++) { var e = Math.abs(spot(p - 6) - 2 * spot(p) + spot(p + 6)) / 6; if (e >= 0) { bend.push(e); } }      // насколько путь ломаный: у гладкого меньше 0,1, у букв бывает больше 1,7
      on.forEach(function (j) {
        var v = D.map(function (d) { return rise(at[j], 4 * d[0], 4 * d[1]); }); if (Math.min.apply(null, v) > 0.45 * Math.max.apply(null, v)) { dots++; }      // темнее со всех сторон: это точка, а не линия
        held += edge(j) ? 1 : 0; red += px[4 * at[j]] - px[4 * at[j] + 2];
      });
      var power = part(on.map(function (j) { return line[j]; }), 0.5), over = part(on.map(function (j) { return lum[at[j]] - around(at[j]); }), 0.5), mid = part(bend, 0.5), most = part(bend, 0.9);
      var back = part(on.map(function (j) { var x = at[j] % w, y = at[j] / w | 0; return part([[-7, 0], [7, 0], [0, -7], [0, 7]].filter(function (d) { return x + d[0] >= 0 && x + d[0] < w && y + d[1] >= 0 && y + d[1] < h; }).map(function (d) { return top(at[j] + d[1] * w + d[0]); }), 0.4); }), 0.5);      // по самому яркому цвету: синее дневное небо не тёмное
      var glow = on.map(function (j) { return lum[at[j]]; }), flat = part(glow, 0.9) - part(glow, 0.1) < 30;      // молния вдоль себя то ярче, то бледнее, а надпись вся одного цвета
      if (mid < 0.12 || mid > 0.9 || held > 0.35 * n || flat || letter(s)) { return false; }
      return power >= 90 ? over >= 90 && b >= 0.7 * a && dots < 0.35 * n && most < 1.7 && back < 160 : light < 120 * count && power >= 50 && over >= 48 && dots < 0.5 * n && most < 1.9 && back < 130 && red < 5 * n;
    });
    return good.length ? wider([].concat.apply([], good.map(function (s) { return s.list; })), 5) : null;
  }
  function wider(list, r) {                                  // место вокруг этих точек
    var o = new Uint8Array(N); list.forEach(function (j) { for (var u = -r; u <= r; u++) { for (var v = -r; v <= r; v++) { var x = j % W + u, y = (j / W | 0) + v; if (x >= 0 && y >= 0 && x < W && y < H) { o[y * W + x] = 1; } } } }); return o;
  }

  // ---- огонь, свечи, лампы, гирлянды, луна: по цвету, локальному контрасту и семантике ----
  function hexColor(r, g, b) {
    var m = Math.max(r, g, b, 1), k = m < 230 ? Math.min(245 / m, 1.8) : 1;
    return '#' + [r, g, b].map(function (v) { var x = Math.min(255, Math.max(0, Math.round(v * k))); return (x < 16 ? '0' : '') + x.toString(16).toUpperCase(); }).join('');
  }
  function haloColor(px, cx, cy, r) {                        // настоящий цвет источника живёт в ореоле: центр часто выбит в белый
    var r0 = Math.max(2, r * 1.15), r1 = Math.max(r0 + 3, r * 2.5), x, y, sr = 0, sg = 0, sb = 0, sw = 0, cr = 0, cg = 0, cb = 0, cw = 0;
    for (y = Math.max(0, Math.floor(cy - r1)); y <= Math.min(H - 1, Math.ceil(cy + r1)); y++) {
      for (x = Math.max(0, Math.floor(cx - r1)); x <= Math.min(W - 1, Math.ceil(cx + r1)); x++) {
        var d = Math.hypot(x - cx, y - cy), j = y * W + x, pr = px[4 * j], pg = px[4 * j + 1], pb = px[4 * j + 2], mx = Math.max(pr, pg, pb), mn = Math.min(pr, pg, pb), sat = mx > 1 ? (mx - mn) / mx : 0;
        if (d >= r0 && d <= r1 && mx > 75) {
          var w = (mx / 255) * (0.25 + 1.8 * sat);
          sr += pr * w; sg += pg * w; sb += pb * w; sw += w;
        } else if (d <= r0 && mx > 140) {
          var wc = (mx / 255) * (0.3 + sat);
          cr += pr * wc; cg += pg * wc; cb += pb * wc; cw += wc;
        }
      }
    }
    if (sw > 1.5) { return hexColor(sr / sw, sg / sw, sb / sw); }
    if (cw > 0.5) { return hexColor(cr / cw, cg / cw, cb / cw); }
    return '#FFC98A';
  }
  function lights(px, a, b, sky, water, bright, isRoom, who) {    // bright: небо светлое (день); isRoom: помещение; who: найденные люди
    var hot = new Uint8Array(N), cand = new Uint8Array(N), i, mean = 0, seen = 0, blazing = 0, outside = 0, out = [], fire = [], windows = [], garlands = [], both = {};
    var E = new Float32Array(N), L = new Float32Array(N), sat = new Float32Array(N);
    ['hearth', 'lamp', 'home', 'pane', 'still', 'foliage', 'figure', 'animal'].forEach(function (k) { both[k] = agree(a, b, k); });
    for (i = 0; i < N; i++) {
      var r = px[4 * i], g = px[4 * i + 1], c = px[4 * i + 2], mx = Math.max(r, g, c), mn = Math.min(r, g, c), l = 0.3 * r + 0.59 * g + 0.11 * c;
      E[i] = mx; L[i] = l; sat[i] = mx > 1 ? (mx - mn) / mx : 0;
      mean += l / N; blazing += (r > 170 && r - c > 90 && r - g > 25) / N; seen += both.pane[i]; outside += l * both.pane[i];
    }
    var bgS = awMean(E, W, H, 4), bgM = awMean(E, W, H, 11), bgL = awMean(E, W, H, 24), lumBg = awMean(L, W, H, 18);
    var inGarland = new Uint8Array(N), garlandFoliage = 0, garlandMulti = 0;

    // 1. Кластеры мелких точечных огоньков (гирлянды на ёлках, праздничная подсветка, уличные огни):
    // строгий фильтр формы и кругового контраста, чтобы не ловить неоновые блики на лицах, глазах и волосах
    for (i = 0; i < N; i++) {
      if ((sky && sky.p[i] > 0.35) || (water && water.p[i] > 0.35) || both.figure[i] > 0.45 || both.animal[i] > 0.45 || both.hearth[i] > 0.5) { continue; }
      if (lumBg[i] > (bright && !isRoom ? 92 : 155)) { continue; }
      var diff = Math.max(E[i] - bgS[i], E[i] - bgM[i], 0.85 * (E[i] - bgL[i]));
      var need = lumBg[i] < 75 ? 44 : 54;
      if ((E[i] > 218 && diff > need) || (E[i] > 196 && sat[i] > 0.62 && diff > 48)) { cand[i] = 1; }
    }
    var bulbs = [];
    pieces(cand).forEach(function (s) {
      var n = s.list.length, w = s.x1 - s.x0 + 1, h = s.y1 - s.y0 + 1;
      // только компактные мелкие точки (не вытянутые блики на чёлках, глазах или скулах)
      if (n < 2 || n > 0.0012 * N || w > 2.4 * h || h > 2.4 * w || n < 0.42 * w * h) { return; }
      var peak = 0, peakSat = 0, core = 1, sx = 0, sy = 0, sw = 0, fol = 0, lmp = 0, hm = 0;
      var cr = 0, cg = 0, cb = 0, cw = 0;
      s.list.forEach(function (j) {
        var e = E[j], wt = Math.max(1, e - bgM[j]); wt *= wt;
        if (e > peak) { peak = e; }
        if (sat[j] > peakSat) { peakSat = sat[j]; }
        if (sat[j] < core) { core = sat[j]; }
        sx += (j % W) * wt; sy += (j / W | 0) * wt; sw += wt;
        fol += both.foliage[j] / n; lmp += both.lamp[j] / n; hm += both.home[j] / n;
        if (sat[j] > 0.18 && e > 135) {
          var wc = (e / 255) * sat[j] * sat[j];
          cr += px[4 * j] * wc; cg += px[4 * j + 1] * wc; cb += px[4 * j + 2] * wc; cw += wc;
        }
      });
      if (peak < 236 && !(peak >= 218 && peakSat >= 0.66)) { return; }
      var cx = sx / sw, cy = sy / sw, r = Math.max(1.2, Math.sqrt(n / Math.PI)), rad = Math.max(r + 2.2, 1.85 * r);
      if (who && who.people && who.people.some(function (h0) { return Math.hypot(cx / H - h0.at[0], cy / H - h0.at[1]) < 1.35 * h0.size; })) { return; }
      var ringE = [], ringSat = 0, ringN = 0, darkN = 0, k;
      for (k = 0; k < 16; k++) {
        var ux = Math.round(cx + rad * Math.cos(k * Math.PI / 8)), uy = Math.round(cy + rad * Math.sin(k * Math.PI / 8));
        if (ux >= 0 && uy >= 0 && ux < W && uy < H) {
          var j = uy * W + ux; ringN++; ringE.push(E[j]); ringSat += sat[j];
          if (E[j] < 0.76 * peak) { darkN++; }
        }
        var hx = Math.round(cx + (r * 1.15 + 1) * Math.cos(k * Math.PI / 8)), hy = Math.round(cy + (r * 1.15 + 1) * Math.sin(k * Math.PI / 8));
        if (hx >= 0 && hy >= 0 && hx < W && hy < H) {
          var hj = hy * W + hx;
          if (sat[hj] > 0.22 && E[hj] > 120) {
            var wh = (E[hj] / 255) * sat[hj] * sat[hj] * 0.5;
            cr += px[4 * hj] * wh; cg += px[4 * hj + 1] * wh; cb += px[4 * hj + 2] * wh; cw += wh;
          }
        }
      }
      if (ringN < 8) { return; }
      ringE.sort(function (u, v) { return u - v; });
      var ringMed = ringE[ringE.length >> 1], avgRingSat = ringSat / ringN;
      if (darkN < 0.70 * ringN && n >= 10 && peak >= 240 && avgRingSat > 0.35) {      // крупная лампочка вблизи: вокруг белой середины широкий цветной ореол, темнеет дальше
        var far = 0, farN = 0;
        for (k = 0; k < 16; k++) {
          var fx = Math.round(cx + (2.6 * r + 4) * Math.cos(k * Math.PI / 8)), fy = Math.round(cy + (2.6 * r + 4) * Math.sin(k * Math.PI / 8));
          if (fx >= 0 && fy >= 0 && fx < W && fy < H) { farN++; if (E[fy * W + fx] < 0.76 * peak) { far++; } }
        }
        if (far >= 0.62 * farN) { darkN = ringN; }
      }
      if (darkN < 0.70 * ringN || (peak - ringMed < 42 && avgRingSat < 0.25)) { return; }
      if (bright && !isRoom && fol > 0.4 && avgRingSat < 0.24 && peakSat < 0.32) { return; }      // днём на улице просветы неба сквозь листву не гирлянда
      var hr = cw > 0.2 ? cr / cw : 255, hg = cw > 0.2 ? cg / cw : 255, hb = cw > 0.2 ? cb / cw : 255;
      var warmOrCol = peakSat > 0.34 || avgRingSat > 0.24 || (hr - hb > 26);
      if (!warmOrCol && !(peak >= 246 && n >= 8)) { return; }      // мелкие белые/голубые снежинки и блики без тёплого или насыщенного цветного ореола не гирлянда
      var hue = hr > hg + 32 && hr > hb + 20 ? 'red' : hb > hr + 24 && hb > 95 ? 'cool' : hg > hr + 22 && hg > hb + 18 ? 'green' : hr >= hb + 18 ? 'warm' : 'white';
      bulbs.push({ s: s, core: core, cx: cx, cy: cy, r: r, peak: peak, peakSat: peakSat, fol: fol, lmp: lmp, hm: hm, hue: hue });
    });
    if (bulbs.length >= 5 && blazing < 0.1) {                  // рыжего так много только у костра: светятся угли и искры, а не гирлянда
      var D = Math.max(0.075 * W, 0.095 * H), vis = new Uint8Array(bulbs.length), bi, bj;
      for (bi = 0; bi < bulbs.length; bi++) {
        if (vis[bi]) { continue; }
        var grp = [], q = [bi]; vis[bi] = 1;
        while (q.length) {
          var u = q.pop(); grp.push(bulbs[u]);
          for (bj = 0; bj < bulbs.length; bj++) {
            if (!vis[bj] && Math.hypot(bulbs[u].cx - bulbs[bj].cx, bulbs[u].cy - bulbs[bj].cy) <= D * (1 + Math.min(0.9, (bulbs[u].r + bulbs[bj].r) / 14))) { vis[bj] = 1; q.push(bj); }
          }
        }
        var folShare = grp.reduce(function (a0, b0) { return a0 + b0.fol; }, 0) / grp.length;
        var lmpShare = grp.reduce(function (a0, b0) { return a0 + b0.lmp; }, 0) / grp.length;
        var hmShare = grp.reduce(function (a0, b0) { return a0 + b0.hm; }, 0) / grp.length;
        var gx0 = W, gy0 = H, gx1 = 0, gy1 = 0;
        grp.forEach(function (b0) { if (b0.cx < gx0) { gx0 = b0.cx; } if (b0.cx > gx1) { gx1 = b0.cx; } if (b0.cy < gy0) { gy0 = b0.cy; } if (b0.cy > gy1) { gy1 = b0.cy; } });
        var span = Math.hypot(gx1 - gx0, gy1 - gy0);
        var hues = {}, nonWarm = 0, avgPeak = 0, avgPSat = 0, avgR = 0;
        grp.forEach(function (b0) { hues[b0.hue] = (hues[b0.hue] || 0) + 1; avgPeak += b0.peak / grp.length; avgPSat += b0.peakSat / grp.length; avgR += b0.r / grp.length; if (b0.hue === 'red' || b0.hue === 'cool' || b0.hue === 'green') { nonWarm++; } });
        var multiColor = Object.keys(hues).filter(function (k) { return k !== 'white'; }).length >= 2 && nonWarm >= 2;
        var trueMulti = Object.keys(hues).filter(function (k) { return k !== 'white'; }).length >= 3 && nonWarm >= 4;
        var coolSnow = (hues.cool || 0) > 0.7 * grp.length && !multiColor && (avgPeak < 244 || avgPSat < 0.55);
        var festive = folShare > 0.04 && (avgR > 2.5 || (hues.cool || 0) + (hues.green || 0) >= 2 && (hues.red || 0) + (hues.warm || 0) >= 3);      // крупные или разноцветные огоньки, и рядом зелень: ёлка, даже если модель видит её не всю
        var hasScene = folShare > 0.18 || festive || hmShare > 0.20 || lmpShare > 0.10 || !!sky || isRoom;
        var minCnt = folShare > 0.25 ? 5 : festive ? 7 : hasScene ? 8 : 14;
        var embers = (hues.red || 0) >= 0.97 * grp.length && grp.filter(function (b0) { return b0.core < 0.45; }).length < 0.25 * grp.length;      // у лампочки середина белая, а искры, угли и лава рыжие насквозь
        if (!coolSnow && !embers && grp.length >= minCnt && span > 0.08 * W && lmpShare < 0.55 && (hmShare < 0.72 || folShare > 0.18 || (multiColor && grp.length >= 8))) {
          if (folShare > 0.22 || festive) { garlandFoliage += grp.length; }
          if (trueMulti) { garlandMulti += grp.length; }
          grp.forEach(function (b0) {
            var pad = Math.max(5, Math.min(14, Math.round(b0.r * 2.4 + 3))), bx0 = Math.max(0, Math.floor(b0.cx - pad)), bx1 = Math.min(W - 1, Math.ceil(b0.cx + pad)), by0 = Math.max(0, Math.floor(b0.cy - pad)), by1 = Math.min(H - 1, Math.ceil(b0.cy + pad)), x, y;
            for (y = by0; y <= by1; y++) { for (x = bx0; x <= bx1; x++) { if (Math.hypot(x - b0.cx, y - b0.cy) <= pad) { inGarland[y * W + x] = 1; } } }
          });
        }
      }
      if (inGarland.some(function (v) { return v; })) {
        pieces(inGarland).filter(function (s) { return s.list.length > 20; }).sort(function (p, q) { return q.list.length - p.list.length; }).slice(0, 28).forEach(function (s) { garlands.push(outline(s)); });
      }
    }

    // 2. Одиночные лампы, свечи, окна, камин: учитываем пересвеченные белые ядра, цветные лампы ADE20K и локальную темноту
    var dayOut = bright && !isRoom, tooBright = mean > 115 && !isRoom;
    for (i = 0; i < N; i++) {
      if ((sky && sky.p[i] > 0.3) || (water && water.p[i] > 0.3) || both.figure[i] > 0.5 || both.animal[i] > 0.5) { continue; }
      var r = px[4 * i], g = px[4 * i + 1], c = px[4 * i + 2];
      var isLamp = both.lamp[i] > 0.48 && E[i] > 224 && E[i] - bgL[i] > 38 && lumBg[i] < 145;
      if (isLamp) { hot[i] = 1; continue; }
      if (dayOut || tooBright) { continue; }
      var notStill = both.still[i] < 0.5 || (blazing < 0.1 && both.foliage[i] > 0.45 && lumBg[i] < 70);
      var warmHot = r > 215 && g > 90 && r - c > 85 && r - g > 12 && notStill;
      var whiteCore = E[i] > 240 && L[i] > 226 && E[i] - bgL[i] > 58 && lumBg[i] < 95 && both.still[i] < 0.5 && (!!sky || isRoom || both.home[i] > 0.15 || both.lamp[i] > 0.15);
      if (warmHot || whiteCore) { hot[i] = 1; }
    }
    var coals = [], rest = new Uint8Array(N), wide = new Uint8Array(N);
    pieces(hot).forEach(function (s) {
      var n = s.list.length, hearth = 0, home = 0, inG = 0, lmp = 0;
      s.list.forEach(function (j) { hearth += both.hearth[j] / n; home += both.home[j] / n; inG += inGarland[j] / n; lmp += both.lamp[j] / n; });
      if (hearth > 0.55) { coals.push(s); }
      else if (inG > 0.45 && !(lmp > 0.4 && n > 0.0008 * N)) { return; }
      else if (home > 0.5 && n > 0.00006 * N && !dayOut && mean <= 115) { windows.push(s); }
      else {
        s.list.forEach(function (j) { rest[j] = 1; for (var u = -2; u <= 2; u++) { for (var v = -2; v <= 2; v++) { var x = j % W + u, y = (j / W | 0) + v; if (x >= 0 && y >= 0 && x < W && y < H) { wide[y * W + x] = 1; } } } });
      }
    });
    pieces(wide).forEach(function (s) {                      // свет за узором фонаря рассыпан на кусочки: соседние складываем в одно пятно
      s.list = s.list.filter(function (j) { return rest[j]; });
      if (!s.list.length) { return; }
      var n = s.list.length, x0 = W, y0 = H, x1 = 0, y1 = 0, lamp = 0, pane = 0, green = 0, house = 0, inG = 0, sx = 0, sy = 0, sw = 0, peakE = 0;
      s.list.forEach(function (j) {
        var x = j % W, y = j / W | 0, wt = Math.max(1, E[j] - bgL[j]); wt *= wt;
        if (x < x0) { x0 = x; } if (x > x1) { x1 = x; } if (y < y0) { y0 = y; } if (y > y1) { y1 = y; }
        sx += x * wt; sy += y * wt; sw += wt;
        if (E[j] > peakE) { peakE = E[j]; }
        lamp += both.lamp[j] / n; pane += both.pane[j] / n; house += both.home[j] / n; green += px[4 * j + 1] / n; inG += inGarland[j] / n;
      });
      s.x0 = x0; s.y0 = y0; s.x1 = x1; s.y1 = y1;
      var w = x1 - x0 + 1, h = y1 - y0 + 1, cx = sx / sw, cy = sy / sw, rad = Math.sqrt(n / Math.PI) * 1.2;
      if (house > 0.5 && !dayOut && mean <= 115) { if (n > 0.00004 * N) { windows.push(s); } return; }      // окно с переплётом
      if (inG > 0.45 && !(lamp > 0.4 && n > 0.0008 * N)) { return; }      // уже входит в гирлянду — не плодим дубликаты
      var okColor = green > 142 || (peakE > 238 && blazing < 0.1),      // у костра яркие искры и угольки это не свечи
         minN = lamp > 0.45 ? 0.00004 * N : 0.00011 * N;
      if (n > minN && n < 0.025 * N && w < 4 * h && h < 6 * w && (pane < 0.4 || outside < 90 * seen) && alone(px, s) && (lamp > 0.45 || okColor && (lamp > 0.15 || glows(px, s)))) {
        out.push({ n: n * (1 + 2 * lamp), s: s, w: w, h: h, at: [100 * (cx + 0.5) / W, 100 * (cy + 0.5) / H], size: 100 * rad / H, kind: lamp > 0.35 ? 'lamp' : 'candle', color: haloColor(px, cx, cy, rad), exact: true });
      }
    });
    out = out.filter(function (q) {                          // блик на столе или мокрой дороге лежит прямо под своим огнём. Сам по себе он не мигает
      return !out.some(function (p) { return p !== q && Math.abs(p.at[0] - q.at[0]) * W / 100 < Math.max(p.w, q.w) / 2 && q.s.y0 > (p.s.y0 + p.s.y1) / 2 && q.s.y0 - p.s.y1 < 1.2 * p.h; });
    });
    out = out.filter(function (q) {                          // огонёк рядом с окнами дома это тоже окно
      var near = q.s.list.length < 0.0008 * N && windows.some(function (p) { return Math.hypot((p.x0 + p.x1 - q.s.x0 - q.s.x1) / 2, (p.y0 + p.y1 - q.s.y0 - q.s.y1) / 2) < 0.08 * W; }); if (near) { windows.push(q.s); } return !near;
    });
    if (coals.reduce(function (n, s) { return n + s.list.length; }, 0) > 0.00025 * N) {      // в камине языки и угли бывают мелкими и порознь: берём место целиком, самое горячее в нём найдёт masks.js
      fire.push(coals.reduce(function (a, s) { return { x0: Math.min(a.x0, s.x0), y0: Math.min(a.y0, s.y0), x1: Math.max(a.x1, s.x1), y1: Math.max(a.y1, s.y1) }; }));
    }
    out.sort(function (p, q) { return q.n - p.n; });
    out = out.filter(function (l, k) { return !out.slice(0, k).some(function (o) { return Math.hypot((o.at[0] - l.at[0]) * W / H, o.at[1] - l.at[1]) < 7; }) && !fire.some(function (s) { return l.at[0] > 100 * s.x0 / W - 4 && l.at[0] < 100 * s.x1 / W + 4 && l.at[1] > 100 * s.y0 / H - 6 && l.at[1] < 100 * s.y1 / H + 4; }); }).filter(function (l, k) { return k < 3 || l.kind === 'lamp'; }).slice(0, 5);      // мелкое и неуверенное, вроде отблесков на столе, не берём
    var isGarland = garlandFoliage > 0 || garlandMulti >= 12;      // ряд свечей или город вдали это просто огни
    return { fire: fire, lights: out, windows: windows, garlands: garlands, isGarland: isGarland, garlandFoliage: garlandFoliage > 0, beams: [] };
  }
  // Костёр, пожар, лава. Модель их не знает и часто принимает за небо. У пламени край красный, середина жёлтая или белая, а вокруг
  // темнее. Рыжий кот, апельсин и закат почти одного цвета. Светящаяся тыква и лампа тоже похожи на огонь, поэтому сам он не загорится.
  // told: 0 об огне ничего не известно, 1 о нём сказал человек, 2 он на картинке точно есть, 3 на ней точно есть свечи, их найдёт lights().
  // Чем больше знаем, тем больше верим приметам
  function flames(px, a, b, sky, water, told) {
    var warm = new Uint8Array(N), figure = agree(a, b, 'figure'), others = told > 1 ? [] : [agree(a, b, 'home'), agree(a, b, 'lamp')].concat(sky ? [sky.p] : [], water ? [water.p] : []), i, got, best;
    for (i = 0; i < N; i++) { var r = px[4 * i], g = px[4 * i + 1], c = px[4 * i + 2]; warm[i] = r > (told ? 175 : 200) && r >= g && g >= c - 5 && r - c > 60 ? 1 : 0; }
    got = pieces(warm).filter(function (s) { return s.list.length > (told ? 0.0008 : 0.003) * N; }).map(function (s) {
      var n = s.list.length, on = {}, greens = [], own = 0, dark = 0, ring = 0, blue = 0, body = 0, not = 0, top = 0, x, y;
      s.list.forEach(function (j) {
        on[j] = 1; own += (0.3 * px[4 * j] + 0.59 * px[4 * j + 1] + 0.11 * px[4 * j + 2]) / n; blue += (px[4 * j] - px[4 * j + 2]) / n; if (px[4 * j] >= (told ? 215 : 245)) { greens.push(px[4 * j + 1]); }
        body += figure[j] / n; not += others.reduce(function (most, p) { return Math.max(most, p[j]); }, 0) / n;
        [j - 1, j + 1, j - W, j + W].forEach(function (k) { if (k >= 0 && k < N) { top = Math.max(top, Math.min(px[4 * k], px[4 * k + 1])); } });      // белая середина не в самом пятне, но рядом
      });
      for (y = Math.max(0, s.y0 - 14); y <= Math.min(H - 1, s.y1 + 14); y++) { for (x = Math.max(0, s.x0 - 14); x <= Math.min(W - 1, s.x1 + 14); x++) {
        var j = y * W + x; if (!on[j]) { ring++; dark += 0.3 * px[4 * j] + 0.59 * px[4 * j + 1] + 0.11 * px[4 * j + 2] < 0.5 * own; }
      } }
      greens.sort(function (p, q) { return p - q; }); s.full = greens.length / n;
      s.range = greens.length ? greens[Math.min(greens.length - 1, greens.length * 0.95 | 0)] - greens[greens.length * 0.05 | 0] : 0;
      var strong = s.range > 80 && top > 215 && dark > 0.5 * ring, sure = strong && top > 235;
      s.good = (body < 0.5 || told > 1 && sure) && (not < 0.5 || told && sure) && (told ? blue > 75 && (top > 215 || dark > 0.5 * ring) : strong && blue > 100 && s.full > 0.12);      // стена, которую огонь освещает, не такая яркая
      s.dim = body < 0.5 && blue > 75 && s.range > 40 && dark > 0.25 * ring; return s;
    });
    if (told > 1 && !got.some(function (s) { return s.good; })) { got.forEach(function (s) { s.good = s.dim; }); }      // кратер издалека и в дыму тусклый
    got = got.filter(function (s) { return s.good; });
    best = Math.max.apply(null, got.map(function (s) { return s.range * s.full; }).concat(0));
    return got.filter(function (s) { return s.range * s.full >= 0.3 * best; }).sort(function (p, q) { return q.list.length - p.list.length; }).slice(0, 8);
  }
  // Луч маяка или прожектора: тёплая полоса на ночном небе, которая начинается у огня и расходится клином. Он остаётся на
  // месте, иначе облака унесли бы его с собой. spots: огни, [x, y, радиус] в точках. Возвращает [номер огня, обводка луча]
  function beams(px, sky, spots) {
    var warm = [], m = new Uint8Array(N), i, mid;
    for (i = 0; i < N; i++) { if (sky.mask[i]) { warm.push(px[4 * i] - px[4 * i + 2]); } }
    warm.sort(function (a, b) { return a - b; }); mid = Math.max(warm[warm.length >> 1] + 14, 4);
    for (i = 0; i < N; i++) { m[i] = sky.mask[i] && px[4 * i] - px[4 * i + 2] > mid ? 1 : 0; }
    return pieces(m).filter(function (s) { return s.list.length > 0.0012 * N; }).map(function (s) {
      var from = -1, best = W;
      spots.forEach(function (p, k) {
        var near = W, far = 0, u = 0, v = 0, along = 0, all, list = s.list.map(function (j) { var a = j % W - p[0], b = (j / W | 0) - p[1]; return [a, b, Math.hypot(a, b) || 1]; });
        list.forEach(function (d) { near = Math.min(near, d[2]); far = Math.max(far, d[2]); u += d[0] / d[2]; v += d[1] / d[2]; }); all = Math.hypot(u, v);
        list.forEach(function (d) { along += (d[0] * u + d[1] * v) / all / d[2] > 0.95 ? 1 : 0; });      // 0.95: не дальше 18 градусов от середины луча
        if (near < best && near < p[2] * 2.5 + 8 && far > 0.1 * W && along > 0.85 * list.length) { best = near; from = k; }
      });
      return [from, outline(s)];
    }).filter(function (b) { return b[0] >= 0; });
  }
  function alone(px, s, part) {                              // вокруг лампы темнее. У заката за деревьями светло и рядом
    var x = (s.x0 + s.x1) / 2, y = (s.y0 + s.y1) / 2, r = Math.max(s.x1 - s.x0, s.y1 - s.y0) + 4, k, own = 0, dark = 0, n = 0;
    function at(j) { return 0.3 * px[4 * j] + 0.59 * px[4 * j + 1] + 0.11 * px[4 * j + 2]; }
    s.list.forEach(function (j) { own += at(j) / s.list.length; });
    for (k = 0; k < 24; k++) { var u = Math.round(x + r * Math.cos(k * Math.PI / 12)), v = Math.round(y + r * Math.sin(k * Math.PI / 12)); if (u >= 0 && v >= 0 && u < W && v < H) { n++; dark += at(v * W + u) < (part || 0.75) * own; } }
    return dark > 0.6 * n;
  }
  // Модель лампы не видит, а место яркое и жёлтое. У огонька светлая середина, и вокруг ровно темнеет. У рыжего кота, доски на солнце и
  // жёлтой листвы внутри рисунок, а край резкий: мерцать им незачем
  function glows(px, s) {
    var n = s.list.length, r = Math.max(1.5, Math.sqrt(n / Math.PI)), cx = 0, cy = 0, own = 0, v = [], hot = {}, sum = [0, 0, 0, 0], all = [0, 0, 0, 0], ends = [1.2, 1.6, 2.2, 3, 4.5], dark = 0, full = 0, inner = 0, ups = 0, top = 0, x, y, k, t;
    function at(j) { return Math.max(px[4 * j], px[4 * j + 1], px[4 * j + 2]); }
    s.list.forEach(function (j) { cx += j % W / n; cy += (j / W | 0) / n; own += at(j) / n; v.push(at(j)); hot[j] = 1; });
    v.sort(function (a, b) { return b - a; }); v = v.slice(0, Math.max(1, Math.round(0.08 * n))); v.forEach(function (a) { top += a / v.length; }); if (top < 208) { return false; }
    for (y = Math.max(0, Math.floor(cy - 4.5 * r)); y <= Math.min(H - 1, cy + 4.5 * r); y++) { for (x = Math.max(0, Math.floor(cx - 4.5 * r)); x <= Math.min(W - 1, cx + 4.5 * r); x++) {
      var d = Math.hypot(x - cx, y - cy) / r, l = at(y * W + x); if (d < 0.8) { inner++; dark += l < 0.55 * own; full += hot[y * W + x] || 0; } for (k = 0; k < 4; k++) { if (d > ends[k] && d <= ends[k + 1]) { sum[k] += l / own; all[k]++; } }
    } }
    for (k = 0; k < 24; k++) { var was = -1; for (t = 0; t < 3.2; t += Math.max(0.12, 1 / r)) { x = Math.round(cx + r * t * Math.cos(k * Math.PI / 12)); y = Math.round(cy + r * t * Math.sin(k * Math.PI / 12)); if (x < 0 || y < 0 || x >= W || y >= H) { break; } var now = at(y * W + x); if (was >= 0) { ups += Math.max(0, now - was) / own / 24; } was = now; } }
    sum = sum.map(function (a, k) { return all[k] ? a / all[k] : 0; });
    return full > 0.65 * inner && dark <= 0.05 * inner && ups < 0.25 && sum[0] < 0.9 && sum[1] < sum[0] && sum[2] < sum[1] && sum[3] < Math.min(0.68, sum[2] + 0.02);
  }
  function disc(px, sky, night, yellow) {                    // луна или солнце: самый ровный светлый круг на небе. Порог яркости пробуем разный: по луне идут тени и тучи
    var i, v = [], lum = new Float32Array(N), m = new Uint8Array(N), mid, best = null, warm = 0, n = 0;
    for (i = 0; i < N; i++) { lum[i] = yellow ? Math.max(px[4 * i], px[4 * i + 1], px[4 * i + 2]) : 0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2]; if (sky.mask[i]) { v.push(lum[i]); } }      // yellow: ищем жёлтую или красную луну, она светлая только в своём цвете
    v.sort(function (a, b) { return a - b; }); mid = v[v.length >> 1];
    function take(c, least, part) {                          // большой круг с резким краем лучше маленького: маленьким бывает и фонарь
      c.good = aloft(sky, c.x, c.y, c.r * H) && lone(lum, sky, c.x, c.y, c.r * H) && even(lum, c.x, c.y, c.r * H) && rim(lum, c.x, c.y, c.r * H, least, part) * Math.min(1, c.r / 0.03); if (c.good && (!best || c.good > best.good)) { best = c; }
    }
    [245, 230, 215, 200, 185].forEach(function (top) {
      if (top < mid + 40) { return; }
      for (i = 0; i < N; i++) { m[i] = sky.p[i] > 0.1 && lum[i] > top ? 1 : 0; }
      pieces(m).forEach(function (s) {
        var w = s.x1 - s.x0 + 1, h = s.y1 - s.y0 + 1, r = Math.sqrt(s.list.length / Math.PI) / H, round = s.list.length / (Math.PI / 4 * Math.pow(Math.max(w, h), 2));
        if (r > 0.012 && r < 0.18 && round > (yellow || !night && top < 245 ? 0.85 : 0.72) && (night || alone(px, s, 0.95))) { take({ r: r, x: (s.x0 + s.x1 + 1) / 2, y: (s.y0 + s.y1 + 1) / 2 }, 4, night ? 0.6 : 0.75); }
      });
    });
    if (mid < 130 && !yellow) { var pale = round(lum, sky, mid); if (pale) { take(pale, 5, 0.75); } }
    if (!best) { return null; }
    for (i = 0; i < N; i++) { var far = Math.hypot(i % W - best.x, (i / W | 0) - best.y) / best.r / H; if (far > 1.3 && far < 2.2) { warm += px[4 * i] - px[4 * i + 2]; n++; } }
    return { at: [100 * best.x / W, 100 * best.y / H], size: 100 * best.r, kind: !night && (warm > 15 * n || mid > 160) ? 'sun' : 'moon' };
  }
  function aloft(sky, x, y, r) {                             // вокруг круга небо со всех сторон: у луны да, у фонаря с одной стороны столб
    var k, n = 0, yes = 0; for (k = 0; k < 32; k++) {
      var u = Math.round(x + r * 1.45 * Math.cos(k * Math.PI / 16)), v = Math.round(y + r * 1.45 * Math.sin(k * Math.PI / 16)); if (u >= 0 && v >= 0 && u < W && v < H) { n++; yes += sky.mask[v * W + u]; }
    }
    return n > 9 && yes >= 0.8 * n;
  }
  function rim(lum, x, y, r, least, part, gap) {                  // насколько край круга ровный: внутри светлее, чем снаружи. 0: не круг. part: какая доля края должна быть видна, остальное за тучей или деревом
    var k, d = [], yes = 0; for (k = 0; k < 24; k++) {
      var u = Math.cos(k * Math.PI / 12), v = Math.sin(k * Math.PI / 12), near = r - 1.6 - (gap || 0), far = r + 2.2 + (gap || 0), a = Math.round(y + v * near) * W + Math.round(x + u * near), p = Math.round(x + u * far), q = Math.round(y + v * far);
      if (p < 0 || q < 0 || p >= W || q >= H) { continue; }
      var e = lum[a] - lum[q * W + p]; d.push(e); yes += e > least ? 1 : 0;
    }
    if (d.length < 14 || yes < part * d.length) { return 0; }
    d.sort(function (a, b) { return a - b; }); d = d.slice(d.length >> 2); return d.reduce(function (a, b) { return a + b; }, 0) / d.length;
  }
  function round(lum, sky, mid) {                            // бледная луна в облаках порогом яркости не берётся: ищем сам круг, сначала редко и нестрого, потом точно
    var r, x, y, all = [], best = null, x0 = W, x1 = 0, y0 = H, y1 = 0, i;
    for (i = 0; i < N; i++) { if (sky.mask[i]) { x = i % W; y = i / W | 0; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } }
    for (r = 0.018 * H; r < 0.14 * H; r *= 1.12) { var step = Math.max(1.5, r * 0.16), top = null; for (y = y0 + r * 0.4; y < y1; y += step) { for (x = x0 + r * 0.4; x < x1 - r * 0.4; x += step) {
      i = (y | 0) * W + (x | 0); if (sky.p[i] < 0.25 || lum[i] < mid + 25) { continue; }
      var e = rim(lum, x, y, r, 5, 0.75, r * 0.1); if (e > (top ? top.e : 11) && aloft(sky, x, y, r)) { top = { x: x, y: y, r: r, e: e }; }
    } } if (top) { all.push(top); } }
    all.forEach(function (t) { var s = Math.max(1, t.r * 0.05), own = null; for (var k = -3; k <= 3; k++) { for (var u = -3; u <= 3; u++) { for (var v = -3; v <= 3; v++) {
      var c = { x: t.x + u * s, y: t.y + v * s, r: (t.r + k * s) / H }, e = rim(lum, c.x, c.y, c.r * H, 5, 0.75) * Math.min(1, c.r / 0.03); if (e > 14 && (!own || e > own.e)) { own = c; own.e = e; } } } }
      if (own && (!best || own.e > best.e) && lone(lum, sky, own.x, own.y, own.r * H) && even(lum, own.x, own.y, own.r * H)) { best = own; } });
    return best;
  }
  function lone(lum, sky, x, y, r) {                         // луна светлее всего остального неба, а у круглого облака рядом всегда есть такое же светлое
    var i, v = [], n = 0, top; for (i = 0; i < N; i++) { if (Math.hypot(i % W - x, (i / W | 0) - y) < 0.8 * r) { v.push(lum[i]); } }
    v.sort(function (a, b) { return a - b; }); top = v[v.length >> 1] - 8;
    for (i = 0; i < N; i++) { if (sky.mask[i] && lum[i] > top && Math.hypot(i % W - x, (i / W | 0) - y) > 1.45 * r) { n++; } }
    return n < 0.6 * Math.PI * r * r;
  }
  function even(lum, x0, y0, r0) {                           // край луны везде на одном расстоянии от середины, а у облака он то ближе, то дальше. Круг чуть двигаем: найден он неточно
    var top = 0; [0.88, 0.94, 1, 1.06, 1.12].forEach(function (f) { for (var a = -3; a <= 3; a++) { for (var b = -3; b <= 3; b++) {
      var r = r0 * f, s = Math.max(0.7, 0.05 * r0), x = x0 + a * s, y = y0 + b * s, all = 0, yes = 0;
      for (var k = 0; k < 36; k++) {
        var u = Math.cos(k * Math.PI / 18), v = Math.sin(k * Math.PI / 18), best = -1, at = 0, whole = true, g = [], d;
        for (d = Math.max(1, 0.55 * r - 2); d < 1.45 * r + 3; d++) { var p = Math.round(x + u * d), q = Math.round(y + v * d); if (p < 0 || q < 0 || p >= W || q >= H) { whole = d > 1.2 * r; break; } g.push([d, lum[q * W + p]]); }
        if (!whole || g.length < 5) { continue; }
        all++; for (d = 2; d < g.length - 2; d++) { var e = (g[d - 2][1] + g[d - 1][1] - g[d + 1][1] - g[d + 2][1]) / 2; if (e > best) { best = e; at = g[d][0]; } }
        yes += best > 6 && Math.abs(at - r) <= Math.max(1.6, 0.09 * r) ? 1 : 0;
      }
      if (all > 21) { top = Math.max(top, yes / all); }
    } } });
    return top > 0.62;
  }
  function starry(px, sky, bolt) {                           // night: небо тёмное даже в самом ярком своём цвете, синее дневное не в счёт. stars: сколько на тысячу точек неба одиночных светлых точек
    var i, k, all = 0, top = 0, spots = 0, lum = new Float32Array(N), R = [-3 * W, 3 * W, -3, 3, -2 * W - 2, -2 * W + 2, 2 * W - 2, 2 * W + 2], near = [-1, 1, -W, W];
    for (i = 0; i < N; i++) { lum[i] = 0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2]; }
    for (i = 3 * W + 3; i < N - 3 * W - 3; i++) {
      if (!sky.mask[i] || bolt && bolt[i]) { continue; }
      all++; top += Math.max(px[4 * i], px[4 * i + 1], px[4 * i + 2]);
      for (k = 0; k < 8 && lum[i] > lum[i + R[k]] + 12; k++) { /* темнее со всех сторон: провод, ветка и край облака не пройдут */ }
      if (k === 8 && near.every(function (d) { return lum[i] >= lum[i + d]; })) { spots++; }
    }
    return { night: top < 120 * all, stars: 1000 * spots / (all || 1) };
  }

  // На море похожи ещё облака сверху, снег и ночной город: первые белые без цвета, у города тёплые огни. В таком месте решит человек
  function cloudy(px, water, night) {
    var i, k, n = 0, white = 0, spots = 0, lum = new Float32Array(N), R = [-3 * W, 3 * W, -3, 3, -2 * W - 2, -2 * W + 2, 2 * W - 2, 2 * W + 2];
    for (i = 0; i < N; i++) { lum[i] = 0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2]; }
    for (i = 3 * W + 3; i < N - 3 * W - 3; i++) {
      if (!water.mask[i]) { continue; }
      var r = px[4 * i], g = px[4 * i + 1], b = px[4 * i + 2]; n++; white += lum[i] > 175 && Math.max(r, g, b) - Math.min(r, g, b) < 60 ? 1 : 0;
      for (k = 0; k < 8 && lum[i] > lum[i + R[k]] + 18; k++) { /* одиночная светлая точка */ }
      if (k === 8 && r > b + 30) { spots++; }
    }
    return white > 0.6 * n || night && night.night && 1000 * spots > 2.5 * n;
  }

  function relief(px, sky, thin) {                               // сколько на небе облаков: насколько яркость меняется на расстоянии в пару десятков точек. Гладкому небу плыть незачем, этого не видно
    var lum = new Float32Array(N), free = new Uint8Array(N), i, n = 0, all = 0; for (i = 0; i < N; i++) { free[i] = sky.mask[i] && !thin[i] ? 1 : 0; lum[i] = free[i] ? 0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2] : 0; }
    function mean(r) {                                       // среднее вокруг точки, только по небу: зерно плёнки пропадает, край гор не мешает
      function sums(v) { var s = new Float64Array((W + 1) * (H + 1)); for (var y = 0; y < H; y++) { for (var x = 0, row = 0; x < W; x++) { row += v[y * W + x]; s[(y + 1) * (W + 1) + x + 1] = s[y * (W + 1) + x + 1] + row; } } return s; }
      var a = sums(lum), b = sums(free);
      return function (i) { var x = i % W, y = i / W | 0, x0 = Math.max(0, x - r), x1 = Math.min(W, x + r + 1), y0 = Math.max(0, y - r), y1 = Math.min(H, y + r + 1), q = function (s) { return s[y1 * (W + 1) + x1] - s[y0 * (W + 1) + x1] - s[y1 * (W + 1) + x0] + s[y0 * (W + 1) + x0]; }; return q(a) / (q(b) || 1); };
    }
    var near = mean(2), wide = mean(20); for (i = 0; i < N; i += 7) { if (free[i]) { n++; all += Math.abs(near(i) - wide(i)); } }
    return all / (n || 1);
  }

  // ---- что можно добавить: чего на картинке нет, но в таком месте бывает ----
  function extras(a, b, sky, night, water, glass, bright) {
    var out = [], all = function (name) { var t = 0, i; for (i = 0; i < a[name].length; i++) { t += a[name][i] + b[name][i]; } return t / 2 / a[name].length; };
    if (all('room') > all('street')) {                       // в комнате дождь и снег бывают только за окном
      var home = all('inside') > 0.1;                        // пол, мебель, потолок: это правда комната, а не цветок или лицо на размытом фоне
      if (home && glass) {
        out.push(Object.assign({ type: 'rain', name: 'Дождь за окном', glass: true }, glass), Object.assign({ type: 'snow', name: 'Снег за окном' }, glass));
      }
      if (!home) { out.push({ type: 'rain', name: 'Дождь' }, { type: 'snow', name: 'Снег' }); }
      if (bright < 150) { out.push({ type: 'glow', kind: 'dust', name: 'Пылинки', area: band(0, 1) }); }      // на белом их не видно
      return { room: home, list: out };
    }
    var low = [], x, y, line = 0.42;                         // где земля: у леса без неба примерно под серединой
    if (sky) {
      for (x = 4; x < W; x += 8) { for (y = H - 1; y >= 0 && !sky.mask[y * W + x]; y--) { /* снизу вверх до неба */ } if (y >= 0) { low.push((y + 1) / H); } }
      low.sort(function (p, q) { return p - q; }); if (low.length) { line = low[low.length >> 1]; }
    }
    function band(from, to) { from = Math.max(0, from); to = Math.min(1, to); return [[0, 100 * from], [100, 100 * from], [100, 100 * to], [0, 100 * to]]; }
    out.push({ type: 'rain', name: 'Дождь' }, { type: 'snow', name: 'Снег' });
    if (sky && sky.ok && night.night && night.stars <= 0.5) { out.push({ type: 'stars', name: 'Звёзды', fresh: true, falling: true, area: sky.area, except: sky.except.concat(sky.thin || []) }); }
    out.push({ type: 'fog', name: 'Туман', area: band(line - 0.1, line + 0.36) });
    if (bright < 95 && all('plants') > 0.06) { out.push({ type: 'glow', kind: 'fireflies', name: 'Светлячки', area: band(Math.min(line, 0.7) + 0.03, 0.97) }); }
    return { room: false, list: out };
  }

  // ---- люди: где фигура, видно и этой модели, остальное найдёт people.js ----
  function ready() {                                         // считаем на всех ядрах, кроме одного: компьютер человека не должен замереть
    ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, navigator.hardwareConcurrency - 1)) : 1; ort.env.wasm.wasmPaths = '/';
  }
  async function people(image, a, b, urls, hints) {          // не вышло, например не хватило памяти: небо, вода и огонь оживут и без этого, а причина уйдёт в журнал
    try { return await awPeople(image, agree(a, b, 'figure'), urls, hints, agree(a, b, 'animal')); } catch (e) { return { people: [], trouble: String(e && e.message || e).slice(0, 200) }; }
  }
  function lively(who) {                                     // движения человека и животного. Точное место каждого masks.js возьмёт у people.js
    var out = [], seen = who ? who.people : [], face = seen.some(function (h) { return h.eyes.length; });
    var humans = seen.filter(function (h) { return !h.animal; }), animals = seen.filter(function (h) { return h.animal; });
    if (humans.length && animals.length) {
      var A = W / H;
      function unionBox(arr) {
        var b = [1, 1, 0, 0];
        arr.forEach(function (h) {
          var hb = h.box || [Math.max(0, h.at[0] / A - 0.18), Math.max(0, h.at[1] - 0.18), Math.min(1, h.at[0] / A + 0.18), Math.min(1, h.at[1] + 0.55)];
          b[0] = Math.min(b[0], hb[0]); b[1] = Math.min(b[1], hb[1]); b[2] = Math.max(b[2], hb[2]); b[3] = Math.max(b[3], hb[3]);
        });
        return b;
      }
      function rectPct(b) {
        var x0 = +(100 * b[0]).toFixed(1), y0 = +(100 * b[1]).toFixed(1), x1 = +(100 * b[2]).toFixed(1), y1 = +(100 * b[3]).toFixed(1);
        return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]];
      }
      var hBox = unionBox(humans), aBox = unionBox(animals);
      var hx = humans.reduce(function (s, h) { return s + h.at[0] / A; }, 0) / humans.length;
      var ax = animals.reduce(function (s, h) { return s + h.at[0] / A; }, 0) / animals.length;
      if (Math.abs(hx - ax) > 0.12) {
        var mid = (hx + ax) / 2;
        if (ax < hx && aBox[2] > hBox[0]) {
          var cut = Math.max(ax + 0.06, Math.min(hx - 0.06, (aBox[2] + hBox[0]) * 0.25 + mid * 0.5));
          aBox[2] = Math.min(aBox[2], cut); hBox[0] = Math.max(hBox[0], cut);
        } else if (hx < ax && hBox[2] > aBox[0]) {
          var cut2 = Math.max(hx + 0.06, Math.min(ax - 0.06, (hBox[2] + aBox[0]) * 0.25 + mid * 0.5));
          hBox[2] = Math.min(hBox[2], cut2); aBox[0] = Math.max(aBox[0], cut2);
        }
      }
      out.push({ type: 'breath', name: 'Дыхание человека', area: rectPct(hBox) });
      out.push({ type: 'breath', name: 'Дыхание животного', area: rectPct(aBox) });
    } else if (seen.length) {
      out.push({ type: 'breath', name: 'Дыхание' });
    }
    if (face) { out.push({ type: 'gaze', name: 'Взгляд за мышкой' }, { type: 'blink', name: 'Моргание' }); }
    if (seen.some(function (h) { return h.hair; })) { out.push({ type: 'sway', kind: 'hair', name: 'Волосы' }); }
    if (face || seen.some(function (h) { return h.hair; })) { out.push({ type: 'sway', kind: 'cloth', name: 'Одежда' }); }      // нет свободной ткани: движение уберёт scene.py
    return out;
  }
  // ---- глубина сцены (Depth Anything V2 Small INT8): последовательно, сразу освобождает память ----
  async function runDepth(image, urls) {
    if (!urls || !urls.depth) { return ''; }
    var sess = null;
    try {
      var cores = navigator.hardwareConcurrency || 4;
      var side = cores >= 8 ? 392 : cores >= 5 ? 336 : 280;  // адаптивный размер входа: быстрые ПК точнее, слабые 2-4 ядра укладываются в 1-3 с
      var r = image.naturalWidth / image.naturalHeight;
      var dw = Math.max(14, Math.round((r >= 1 ? side * r : side) / 14) * 14);
      var dh = Math.max(14, Math.round((r >= 1 ? side : side / r) / 14) * 14);
      var x = input(image, dw, dh, false);
      sess = await ort.InferenceSession.create(urls.depth, { executionProviders: ['wasm'] });
      var feed = {}; feed[sess.inputNames[0]] = new ort.Tensor('float32', x, [1, 3, dh, dw]);
      var res = await sess.run(feed), o = res[sess.outputNames[0]], arr = o.data;
      var ow = o.dims[o.dims.length - 1], oh = o.dims[o.dims.length - 2];
      var sample = [], step = Math.max(1, arr.length / 4096 | 0), i;
      for (i = 0; i < arr.length; i += step) { sample.push(arr[i]); }
      sample.sort(function (a, b) { return a - b; });
      var lo = sample[Math.floor(sample.length * 0.01)] || 0, hi = sample[Math.min(sample.length - 1, Math.floor(sample.length * 0.99))] || 1, span = hi - lo;
      if (span < 1e-4) { return ''; }
      var norm = new Float32Array(arr.length);
      for (i = 0; i < arr.length; i++) { norm[i] = Math.min(1, Math.max(0, (arr[i] - lo) / span)); }
      var full = grow(norm, ow, oh);
      var cv = document.createElement('canvas'), g = cv.getContext('2d'), d;
      cv.width = W; cv.height = H; d = g.createImageData(W, H);
      for (i = 0; i < N; i++) { var v = Math.round(full[i] * 255); d.data[4 * i] = d.data[4 * i + 1] = d.data[4 * i + 2] = v; d.data[4 * i + 3] = 255; }
      g.putImageData(d, 0, 0);
      return cv.toDataURL('image/png');
    } catch (e) {
      return '';
    } finally {
      if (sess) { try { await sess.release(); } catch (e) {} }
    }
  }
  window.awDepth = async function (image, urls) {
    ready();
    H = Math.round(W * image.naturalHeight / image.naturalWidth); N = W * H;
    return await runDepth(image, urls);
  };
  window.awWho = async function (image, urls, hints) {       // только люди: когда где что движется, сказал чат
    ready();
    var session = await ort.InferenceSession.create(urls.scene, { executionProviders: ['wasm'] }), a;
    H = Math.round(W * image.naturalHeight / image.naturalWidth); N = W * H; a = await look(session, image, false); var b = await look(session, image, true); await session.release();
    var who = await people(image, a, b, urls, hints); return who && who.people.length ? { people: who.people, maps: who.maps, ms: who.ms } : null;
  };

  // ---- разметка целиком ----
  // effects: то же, что ответ чата. off: место похоже, но уверенности нет, поэтому оно стоит. spares: что можно добавить.
  // seen и ms для журнала: доля места, уверенность, время
  var kept = null;
  // urls: где лежат модели, { scene, parts, points, depth }. keep: смотрим подряд много маленьких картинок. Модель держим в памяти, людей и глубину не ищем.
  // told: что известно об огне, см. flames
  window.awLook = async function (image, urls, keep, told) {
    ready();
    var t0 = performance.now(), session = kept || await ort.InferenceSession.create(urls.scene, { executionProviders: ['wasm'] }), t1 = performance.now();
    kept = keep ? session : null;
    H = Math.round(W * image.naturalHeight / image.naturalWidth); N = W * H;
    var a = await look(session, image, false), b = await look(session, image, true), t2 = performance.now(), sure = [], unsure = [];
    if (!keep) { await session.release(); }
    var depthUrl = keep ? '' : await runDepth(image, urls), tD = performance.now();
    var who = keep ? null : await people(image, a, b, urls), t3 = performance.now();
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), px, i, mean = 0; cv.width = W; cv.height = H; g.drawImage(image, 0, 0, W, H); px = g.getImageData(0, 0, W, H).data;
    for (i = 0; i < N; i++) { mean += (0.3 * px[4 * i] + 0.59 * px[4 * i + 1] + 0.11 * px[4 * i + 2]) / N; }
    var sky = place(a, b, 'sky', 0.03), water = place(a, b, 'water', 0.02), glass = place(a, b, 'glass', 0.02);
    function add(e, from) {
      if (from) { e.area = from.area; if (from.except.length) { e.except = from.except; } if (!from.ok) { e.off = true; } }
      (e.off ? unsure : sure).push(e); return e;
    }
    var avgGroup = function (name) { var t = 0, k; for (k = 0; k < a[name].length; k++) { t += a[name][k] + b[name][k]; } return t / 2 / a[name].length; };
    var isRoom = avgGroup('room') > avgGroup('street') && avgGroup('inside') > 0.1;
    var bolt = sky && bolts(image, sky), night = sky && starry(px, sky, bolt), orb = null, bit = sky || place(a, b, 'sky', 0.003), up = null, light = lights(px, a, b, sky, water, bit && !(night || starry(px, bit)).night, isRoom, who);      // день или ночь, видно и по клочку неба
    if (who) { light.lights = light.lights.filter(function (l) { return !who.people.some(function (h) { return Math.hypot(l.at[0] / 100 * W / H - h.at[0], l.at[1] / 100 - h.at[1]) < 1.2 * h.size; }); }); }      // лицо у камина тоже яркое и жёлтое, но оно не свеча
    var blaze = light.fire.length || told > 2 ? [] : flames(px, a, b, sky, water, told || 0), burns = function (x, y) { return blaze.some(function (s) { return x >= s.x0 - 2 && x <= s.x1 + 2 && y >= s.y0 - 2 && y <= s.y1 + 2; }); };
    if (told > 2 || told > 1 && (blaze.length || light.fire.length)) {      // снимок отобран ради огня. Воду, звёзды, окна и людей модель на таких видит в отблесках, искрах и дыме
      who = water = null; light.windows = []; light.garlands = []; if (night) { night.stars = 0; } if (sky) { sky.ok = false; }
    }
    if (blaze.length) { [sky, water].forEach(function (p) { if (p) { p.except = p.except.concat(blaze.map(outline)); } }); }      // дым над костром плывёт, а сам огонь стоит
    if (told && blaze.length) {                             // лампы, окна и лица внутри пламени это оно само
      light.lights = light.lights.filter(function (l) { return !burns(l.at[0] * W / 100, l.at[1] * H / 100); }); light.windows = light.windows.filter(function (s) { return !burns((s.x0 + s.x1) / 2, (s.y0 + s.y1) / 2); });
      if (who && who.people.length && who.people.every(function (h) { return blaze.some(function (s) { return s.list.indexOf(Math.round(h.at[1] * H) * W + Math.round(h.at[0] * H)) >= 0; }); })) { who = null; }
    }
    if (sky) {
      orb = sky.ok && (disc(px, sky, night.night) || night.night && disc(px, sky, true, true));
      sky.thin = thin(px, sky, bolt); sky.relief = relief(px, sky, bolt ? sky.thin.mask.map(function (v, i) { return v || bolt[i]; }) : sky.thin.mask);      // мачты, провода и молния не в счёт: они не облака и стоят
      up = night.night && night.stars > 0.5 ? add({ type: 'stars', name: 'Звёзды', falling: true }, sky) : sky.relief > 1.75 ? add({ type: 'clouds', name: 'Небо', dir: [1, 0], speed: 0.8 }, sky) : null;
      if (up && sky.thin.length) { up.except = (up.except || []).concat(sky.thin); }
      if (orb && !(told && burns(orb.at[0] * W / 100, orb.at[1] * H / 100))) { add({ type: 'light', name: orb.kind === 'moon' ? 'Луна' : 'Солнце', kind: orb.kind, at: orb.at, size: orb.size }); }
      if (bolt) { add({ type: 'lightning', name: 'Молния' }, { area: pieces(bolt).map(outline), except: [], ok: sky.ok }); }
    }
    if (water) {
      var sum = function (p) { var s = 0, i; for (i = 0; i < p.length; i++) { s += p[i]; } return s; }, sea = sum(a.sea) + sum(b.sea), river = sum(a.river) + sum(b.river), lake = sum(a.lake) + sum(b.lake), open = sea > river && sea > lake;
      if (cloudy(px, water, night)) { water.ok = false; }
      add({ type: 'water', name: open ? 'Море' : 'Вода', waves: open ? 0.45 : river > lake ? 0.3 : 0.15, dir: river > lake && !open ? [0.2, 1] : [0.4, 0.8] }, water);
    }
    if (light.fire.length) { add({ type: 'fire', name: 'Огонь', area: light.fire.map(function (s) { var a = 100 * (s.x0 - 3) / W, b = 100 * (s.y0 - 3) / H, c = 100 * (s.x1 + 4) / W, d = 100 * (s.y1 + 4) / H; return [[a, b], [c, b], [c, d], [a, d]]; }) }); }
    if (blaze.length) { add({ type: 'fire', name: 'Огонь', area: blaze.map(outline), off: told ? undefined : true }); }
    if (night && night.night && sky.ok) {
      var panes = light.windows.slice(), spots = light.lights.map(function (l) { return [l.at[0] * W / 100, l.at[1] * H / 100, l.size * H / 100]; }).concat(panes.map(function (s) { return [(s.x0 + s.x1 + 1) / 2, (s.y0 + s.y1 + 1) / 2, Math.max(s.x1 - s.x0, s.y1 - s.y0) / 2 + 1]; }));
      beams(px, sky, spots).forEach(function (beam) {
        var p = spots[beam[0]], own = beam[0] < light.lights.length ? [] : panes.filter(function (s, k) { var q = spots[light.lights.length + k]; return Math.hypot(q[0] - p[0], q[1] - p[1]) < 0.045 * W; });
        if (own.length) {                                      // фонарь маяка в переплёте похож на окна дома, но это одна лампа
          var x0 = W, y0 = H, x1 = 0, y1 = 0; own.forEach(function (s) { x0 = Math.min(x0, s.x0); y0 = Math.min(y0, s.y0); x1 = Math.max(x1, s.x1 + 1); y1 = Math.max(y1, s.y1 + 1); });
          p = [(x0 + x1) / 2, (y0 + y1) / 2, Math.max(x1 - x0, y1 - y0) / 2];
          if (own.some(function (s) { return light.windows.indexOf(s) >= 0; })) { light.lights.push({ kind: 'lamp', at: [100 * p[0] / W, 100 * p[1] / H], size: 100 * p[2] / H, color: haloColor(px, p[0], p[1], p[2]), exact: true }); light.windows = light.windows.filter(function (s) { return own.indexOf(s) < 0; }); }
        }
        light.beams.push({ type: 'rays', name: 'Луч', from: [100 * p[0] / W, 100 * p[1] / H], area: [beam[1]] });
      });
    }
    var more = extras(a, b, sky, night, water, glass && glass.ok ? { area: glass.area, except: glass.except } : null, mean);
    light.lights.forEach(function (l) { l.kind = told > 2 ? 'candle' : (!more.room && sky) ? 'lamp' : l.kind; add({ type: 'light', name: l.kind === 'lamp' ? 'Лампа' : 'Свеча', kind: l.kind, at: l.at, size: l.size, color: l.color || '#FFC98A', exact: !!l.exact }); });
    light.beams.forEach(function (b) { add(b); });
    if (light.garlands && light.garlands.length) { add(light.isGarland ? { type: 'twinkle', kind: 'garland', name: 'Гирлянда', area: light.garlands } : { type: 'twinkle', name: 'Огни', area: light.garlands }); }
    if (light.windows.length) { add({ type: 'twinkle', name: 'Свет в окнах', area: light.windows.sort(function (p, q) { return q.list.length - p.list.length; }).slice(0, 12).map(outline) }); }
    if (!keep && !(told > 1 && (blaze.length || light.fire.length))) {      // авто-сцена из скрытого резерва model.onnx (150 классов ADE20K, +0 МБ)
      function statMask(m) {
        var cnt = 0, sL = 0, sL2 = 0, hi = 0, idx;
        for (idx = 0; idx < N; idx++) {
          if (!m[idx]) { continue; }
          var r = px[4 * idx], g0 = px[4 * idx + 1], b0 = px[4 * idx + 2], l = 0.3 * r + 0.59 * g0 + 0.11 * b0;
          cnt++; sL += l; sL2 += l * l; if (Math.max(r, g0, b0) > 145) { hi++; }
        }
        var avg = cnt ? sL / cnt : 0;
        return { n: cnt, mean: avg, std: cnt ? Math.sqrt(Math.max(0, sL2 / cnt - avg * avg)) : 0, hi: cnt ? hi / cnt : 0 };
      }
      var foliage = place(a, b, 'foliage', 0.03);
      if (foliage && foliage.ok) {
        var fSt = statMask(foliage.mask);
        if (fSt.mean >= 22 && fSt.std >= 9 || foliage.share >= 0.12) {      // плоский чёрный векторный силуэт в углу не шевелим; домашнюю ёлку с гирляндой не качаем ветром по умолчанию
          var indoorTree = more.room && light.garlandFoliage;
          add({ type: 'sway', kind: 'foliage', name: more.room ? 'Растения' : 'Деревья', anchor: 'bottom', off: indoorTree ? true : undefined }, foliage);
        }
      }
      var fabric = place(a, b, 'fabric', 0.015);
      if (fabric && fabric.ok) {
        var cSum = 0, fSum = 0, fi;
        for (fi = 0; fi < a.fabric.length; fi++) { cSum += a.curtain[fi] + b.curtain[fi]; fSum += a.fabric[fi] + b.fabric[fi]; }
        var isCurtain = cSum > 0.55 * (fSum || 1);
        add({ type: 'sway', kind: 'fabric', name: isCurtain ? 'Шторы' : 'Флаги', anchor: 'top', strength: isCurtain ? 0.45 : 0.85 }, fabric);
      }
      var boat = place(a, b, 'boat', 0.015);
      if (boat && boat.ok) {
        add({ type: 'sway', kind: 'boat', name: 'Лодка', anchor: 'bottom', strength: 0.45 }, boat);
      }
      var sign = place(a, b, 'sign', 0.008);
      if (sign && sign.ok && !(bit && !(night || starry(px, bit)).night) && mean < 115) {
        var sSt = statMask(sign.mask);
        if (sSt.hi > 0.06) { add({ type: 'twinkle', kind: 'sign', name: 'Вывески' }, sign); }
      }
    }
    if (!sure.length && !unsure.length && !more.list.length) {   // что это за место, непонятно: пусть решит человек
      more.list = [{ type: 'rain', name: 'Дождь' }, { type: 'snow', name: 'Снег' }, { type: 'glow', kind: 'dust', name: 'Пылинки', area: [[0, 0], [100, 0], [100, 100], [0, 100]] }];
    }
    if (sky && !up && !more.list.some(function (e) { return e.type === 'stars'; })) { more.list.push({ type: 'clouds', name: 'Небо', still: true, area: sky.area, except: sky.except.concat(sky.thin) }); }      // чистое небо: плыть нечему, зато птицам есть где летать
    function about(p) { return p && { share: +p.share.toFixed(3), sure: +p.sure.toFixed(3), argue: +p.argue.toFixed(3) }; }
    lively(who).reverse().forEach(function (e) { (e.off ? unsure : sure).unshift(e); });      // человек на картинке главный: его ползунки первые
    return { effects: sure.concat(unsure), spares: more.list, who: who && who.people.length ? { people: who.people, maps: who.maps } : null, depth: depthUrl,
      seen: { sky: about(sky), relief: sky ? +sky.relief.toFixed(2) : 0, water: about(water), glass: about(glass), room: more.room, night: !!(night && night.night), stars: night ? +night.stars.toFixed(2) : 0, light: Math.round(mean), depth: !!depthUrl, people: who ? who.people.map(function (h) { return [+(h.sure || 0).toFixed(2), +h.size.toFixed(3), h.eyes.length]; }) : [], trouble: who && who.trouble || '' },
      ms: { load: Math.round(t1 - t0), look: Math.round(t2 - t1), depth: Math.round(tD - t2), people: Math.round(t3 - tD), rest: Math.round(performance.now() - t3) } };
  };
})();
