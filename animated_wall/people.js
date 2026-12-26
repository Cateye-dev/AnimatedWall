/* Animated Wall: люди на картинке. Где фигура, уже знает look.js. Здесь две маленькие сети: первая раскрашивает кусок
   картинки (волосы, глаз, рот, лицо, кожа, одежда), вторая ставит на лицо 28 точек: веки, брови, нос, рот, подбородок.
   Первая принимает за лицо и кота, и розу, а вторая в таком месте теряется. Поэтому лицо есть там, где в точках
   уверена вторая. Глаз она не нашла: человек только дышит, моргать и смотреть его не заставляем. */
(function () {
  'use strict';
  var SIDE = 512, SURE = 0.55, MOST = 3, HAIR = 1, EYE = 2, FACE = 4, SKIN = 5, CLOTH = 6, W = 640, H, N, A, PW, PH, pic, parts, points, ran;
  var PAIRS = [[0, 4], [1, 3], [5, 10], [6, 9], [7, 8], [11, 19], [12, 18], [13, 17], [14, 22], [15, 21], [16, 20], [24, 26]];      // какая точка чем становится в зеркале

  // ---- сети ----
  function crop(x, y, side, n, mirror) {                     // квадрат картинки, n на n точек. За её краем серое
    var cv = document.createElement('canvas'), g; cv.width = cv.height = n; g = cv.getContext('2d', { willReadFrequently: true });
    g.fillStyle = '#6E6E6E'; g.fillRect(0, 0, n, n); g.imageSmoothingQuality = 'high'; if (mirror) { g.translate(n, 0); g.scale(-1, 1); }
    g.drawImage(pic, x, y, side, side, 0, 0, n, n); return g.getImageData(0, 0, n, n).data;
  }
  async function paint(x, y, side) {                         // первая сеть: на что похожа каждая точка куска
    var n = SIDE * SIDE, d = crop(x, y, side, SIDE), t = new Float32Array(3 * n), i, k, p, out = { x: x, y: y, side: side, lab: new Uint8Array(n) }, top = new Float32Array(n).fill(-1);
    for (i = 0; i < n; i++) { t[i] = d[4 * i] / 255; t[n + i] = d[4 * i + 1] / 255; t[2 * n + i] = d[4 * i + 2] / 255; }
    ran.parts++; p = out.p = (await parts.run({ image: new ort.Tensor('float32', t, [1, 3, SIDE, SIDE]) })).parts.data;
    for (k = 0; k < 7; k++) { for (i = 0; i < n; i++) { if (p[k * n + i] > top[i]) { top[i] = p[k * n + i]; out.lab[i] = k; } } }
    return out;
  }
  async function heat(x, y, side, mirror) {
    var n = 256 * 256, d = crop(x, y, side, 256, mirror), t = new Float32Array(3 * n), i;
    for (i = 0; i < n; i++) { t[i] = (d[4 * i] / 255 - 0.485) / 0.229; t[n + i] = (d[4 * i + 1] / 255 - 0.456) / 0.224; t[2 * n + i] = (d[4 * i + 2] / 255 - 0.406) / 0.225; }
    ran.points++; return (await points.run({ face: new ort.Tensor('float32', t, [1, 3, 256, 256]) })).points.data;
  }
  async function marks(box, twice) {                         // вторая сеть: 28 точек [x, y, уверенность]. twice: ещё раз в зеркале, так точнее
    var side = Math.max(box[2], box[3]) * 1.25, x0 = box[0] + box[2] / 2 - side / 2, y0 = box[1] + box[3] / 2 - side / 2, m = await heat(x0, y0, side), k, x, y, out = [];
    if (twice) {
      var b = await heat(x0, y0, side, true), pair = []; for (k = 0; k < 28; k++) { pair[k] = k; } PAIRS.forEach(function (p) { pair[p[0]] = p[1]; pair[p[1]] = p[0]; }); m = m.slice();
      for (k = 0; k < 28; k++) { for (y = 0; y < 64; y++) { for (x = 0; x < 64; x++) { m[(k * 64 + y) * 64 + x] = (m[(k * 64 + y) * 64 + x] + b[(pair[k] * 64 + y) * 64 + Math.min(63, 64 - x)]) / 2; } } }
    }
    for (k = 0; k < 28; k++) {
      var best = -1, at = 0, sum = 0, sx = 0, sy = 0, u, v; for (x = 0; x < 4096; x++) { if (m[k * 4096 + x] > best) { best = m[k * 4096 + x]; at = x; } }
      for (v = Math.max(0, (at / 64 | 0) - 2); v < Math.min(64, (at / 64 | 0) + 3); v++) { for (u = Math.max(0, at % 64 - 2); u < Math.min(64, at % 64 + 3); u++) { var h = Math.max(0, m[k * 4096 + v * 64 + u]); sum += h; sx += h * u; sy += h * v; } }
      out.push([x0 + (sx / (sum || 1) + 0.5) * side / 64, y0 + (sy / (sum || 1) + 0.5) * side / 64, best]);
    }
    return out;
  }
  function trust(q) { var c = q.map(function (p) { return p[2]; }).sort(function (a, b) { return a - b; }); return (c[9] + c[10]) / 2; }      // середина двадцати худших: одна закрытая волосами бровь не мешает
  function around(q) {                                       // рамка лица по точкам: до подбородка, сверху запас на лоб
    var x = q.map(function (p) { return p[0]; }), y = q.map(function (p) { return p[1]; }), x0 = Math.min.apply(null, x), y0 = Math.min.apply(null, y), h = Math.max.apply(null, y) - y0;
    return [x0, y0 - 0.12 * h, Math.max.apply(null, x) - x0, 1.12 * h];
  }
  async function refine(box) {                               // точки сами поправляют рамку, по которой их искали
    var best = null, i, q, s, next; for (i = 0; i < 3; i++) {
      q = await marks(box); s = trust(q); if (!best || s > best.sure) { best = { sure: s, q: q, box: around(q) }; } if (s < 0.25) { break; }
      next = around(q); if (Math.abs(next[2] - box[2]) + Math.abs(next[0] - box[0]) + Math.abs(next[1] - box[1]) < 0.06 * box[2]) { break; } box = next;
    }
    return best;
  }

  // ---- пятна ----
  function thick(m, w, h, r) {                               // расширить на r точек; r меньше нуля: сузить
    var o = m, t, i, j, k, on = r > 0 ? 1 : 0; for (k = 0; k < Math.abs(r); k++) {
      t = o.slice(); for (i = 0; i < w * h; i++) { if (t[i] === on) { continue; } j = i % w; if (j && t[i - 1] === on || j < w - 1 && t[i + 1] === on || i >= w && t[i - w] === on || i < w * (h - 1) && t[i + w] === on) { if (o === m) { o = m.slice(); } o[i] = on; } } }
    return o;
  }
  function blobs(m, w, h) {                                  // связные пятна, от большого к маленькому
    var seen = new Uint8Array(w * h), out = [], i, j, x, y, s, st;
    for (i = 0; i < w * h; i++) {
      if (seen[i] || !m[i]) { continue; }
      s = { list: [], x0: w, y0: h, x1: 0, y1: 0 }; st = [i]; seen[i] = 1;
      while (st.length) { j = st.pop(); x = j % w; y = j / w | 0; s.list.push(j); s.x0 = Math.min(s.x0, x); s.x1 = Math.max(s.x1, x); s.y0 = Math.min(s.y0, y); s.y1 = Math.max(s.y1, y);
        if (x && m[j - 1] && !seen[j - 1]) { seen[j - 1] = 1; st.push(j - 1); } if (x < w - 1 && m[j + 1] && !seen[j + 1]) { seen[j + 1] = 1; st.push(j + 1); }
        if (y && m[j - w] && !seen[j - w]) { seen[j - w] = 1; st.push(j - w); } if (y < h - 1 && m[j + w] && !seen[j + w]) { seen[j + w] = 1; st.push(j + w); } }
      out.push(s);
    }
    return out.sort(function (a, b) { return b.list.length - a.list.length; });
  }
  function mean(src, r) {                                    // среднее по квадрату, дважды подряд: мягкий край
    function once(src) {
      var t = new Float32Array(N), o = new Float32Array(N), x, y, sum, n;
      for (y = 0; y < H; y++) { sum = 0; n = 0; for (x = -r; x < W; x++) { if (x + r < W) { sum += src[y * W + x + r]; n++; } if (x - r > 0) { sum -= src[y * W + x - r - 1]; n--; } if (x >= 0) { t[y * W + x] = sum / n; } } }
      for (x = 0; x < W; x++) { sum = 0; n = 0; for (y = -r; y < H; y++) { if (y + r < H) { sum += t[(y + r) * W + x]; n++; } if (y - r > 0) { sum -= t[(y - r - 1) * W + x]; n--; } if (y >= 0) { o[y * W + x] = sum / n; } } }
      return o;
    }
    return once(once(src));
  }

  // ---- где искать лицо ----
  function figures(mask) {                                   // до трёх самых крупных фигур. Размеры в точках картинки
    var k = PW / W; return blobs(thick(thick(mask, W, H, -3), W, H, 3), W, H).filter(function (s) { return s.list.length > 0.006 * N; }).slice(0, MOST).map(function (s) {
      var top = new Float32Array(s.x1 - s.x0 + 1).fill(s.y1 - s.y0 + 1); s.list.forEach(function (j) { var x = j % W - s.x0; top[x] = Math.min(top[x], (j / W | 0) - s.y0); });
      return { blob: s, x: s.x0 * k, y: s.y0 * k, w: (s.x1 - s.x0 + 1) * k, h: (s.y1 - s.y0 + 1) * k, top: top };
    });
  }
  function windows(f) {                                      // сначала фигура целиком, потом крупнее её верх: голова обычно там
    var k = PW / W, long = Math.max(f.w, f.h), big = long * 1.06, side = Math.max(0.45 * long, long > 0.7 * PH ? 0.36 * PH : 0), out = [[f.x + f.w / 2 - big / 2, f.y + f.h / 2 - big / 2, big]], cols = [], i, n;
    if (side > 0.8 * big) { return out; }
    n = 1 + Math.ceil(Math.max(0, f.w - side) / (0.6 * side)); for (i = 0; i < n; i++) {
      var ox = n > 1 ? Math.max(0, f.w - side) * i / (n - 1) : 0, t = Array.from(f.top.slice(ox / k | 0, ((ox + side) / k | 0) + 1)).sort(function (a, b) { return a - b; }); cols.push([t[t.length * 0.12 | 0] * k, ox]); }
    cols.sort(function (a, b) { return a[0] - b[0]; }); return out.concat(cols.slice(0, 3).map(function (c) { return [f.x + c[1] + (f.w < side ? (f.w - side) / 2 : 0), f.y + c[0] - 0.08 * side, side]; }));
  }
  function pale(p) {                                         // пятна «лицо, глаза, рот»
    var m = new Uint8Array(SIDE * SIDE), i; for (i = 0; i < m.length; i++) { m[i] = p.lab[i] >= EYE && p.lab[i] <= FACE ? 1 : 0; }
    return blobs(thick(thick(m, SIDE, SIDE, 3), SIDE, SIDE, -3), SIDE, SIDE);
  }
  function likely(p) {                                       // те из них, внутри которых есть глаза, два самых крупных. У каждого две рамки: по пятну и по глазам, если лоб прихватил лишнего
    var k = p.side / SIDE;
    return pale(p).filter(function (s) { s.eyes = s.ey = 0; s.list.forEach(function (j) { if (p.lab[j] === EYE) { s.eyes++; s.ey += j / SIDE | 0; } }); return s.list.length >= 300 && s.eyes >= 12 && s.eyes < 0.75 * s.list.length; })
      .slice(0, 2).map(function (s) {
        var w = s.x1 - s.x0 + 1, h = s.y1 - s.y0 + 1, low = near(1.6 * (s.y1 - s.ey / s.eyes), 0.7 * w, 1.25 * w), out = [[s.x0, s.y0, w, h]]; if (Math.abs(low / h - 1) > 0.12) { out.push([s.x0, s.y1 - low, w, low]); }
        return out.map(function (b) { return [p.x + b[0] * k, p.y + b[1] * k, b[2] * k, b[3] * k]; });
      });
  }
  async function search(list, got, lost) {                   // list: окна одной фигуры. Останавливаемся на первом, где лицо нашлось. lost: сюда кладём пятна, похожие на лицо, в которых вторая сеть его не узнала
    for (var i = 0; i < list.length; i++) {
      var w = list[i], found = false, p, all, k; if (got.some(function (f) { var x = f.box[0] + f.box[2] / 2 - w[0], y = f.box[1] + f.box[3] / 2 - w[1]; return x > 0.1 * w[2] && x < 0.9 * w[2] && y > 0 && y < w[2]; })) { continue; }
      p = await paint(w[0], w[1], w[2]); all = likely(p).filter(function (b) { return b[0][3] >= 0.05 * PH; });
      for (k = 0; k < all.length; k++) { var f = await refine(all[k][0]); if (f.sure <= SURE && all[k][1]) { var g = await refine(all[k][1]); if (g.sure > f.sure) { f = g; } } if (f.sure <= SURE && lost) { lost.push({ box: all[k][0], sure: f.sure }); } if (f.sure > SURE && !got.some(function (g) { return Math.hypot(g.box[0] - f.box[0], g.box[1] - f.box[1]) < 0.5 * g.box[3]; })) { f.seen = p; got.push(f); found = true; } }
      if (found) { return true; }
    }
    return false;
  }

  // ---- человек по точкам лица. Дальше всё в долях высоты картинки: x от 0 до A, y от 0 до 1 ----
  function middle(q, a, b) { var x = 0, y = 0, i; for (i = a; i < b; i++) { x += q[i][0] / (b - a); y += q[i][1] / (b - a); } return [x, y]; }
  function near(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function rise(a, b, v) { v = near((v - a) / (b - a), 0, 1); return v * v * (3 - 2 * v); }
  function head(f) {                                         // свои оси лица: начало в середине головы, x вдоль глаз, единица u примерно от бровей до подбородка
    var q = f.q.map(function (p) { return [p[0] / PH, p[1] / PH, p[2]]; }), l = middle(q, 11, 17), r = middle(q, 17, 23), turn = Math.atan2(r[1] - l[1], r[0] - l[0]), c = Math.cos(turn), n = Math.sin(turn), mid = [(l[0] + r[0]) / 2, (l[1] + r[1]) / 2];
    function own(p, at, u) { var x = p[0] - at[0], y = p[1] - at[1]; return [(c * x + n * y) / u, (c * y - n * x) / u]; }
    var y = q.map(function (p) { return own(p, mid, 1)[1]; }), u = 0.84 * (Math.max.apply(null, y) - Math.min.apply(null, y)), at = [mid[0] + 0.14 * u * n, mid[1] - 0.14 * u * c];
    var z = q.map(function (p) { var o = own(p, at, u); return [o[0], o[1], p[2]]; }), neck = [z[2][0] * 0.7, z[2][1] + 0.16];
    return { at: at, size: u, turn: turn, neck: neck, z: z, root: [at[0] + (c * neck[0] - n * neck[1]) * u, at[1] + (n * neck[0] + c * neck[1]) * u] };
  }
  function eye(z, k) {                                       // просвет глаза по точкам: уголки, насколько вверх и вниз от линии между ними и насколько дуга полная. k: первая из шести точек
    var a = z[k], t = z[k + 1], b = z[k + 2], c = z[k + 3], d = z[k + 4], e = z[k + 5], x0 = Math.min(a[0], c[0]), x1 = Math.max(b[0], e[0]), w = x1 - x0, y0 = (a[1] + c[1]) / 2, y1 = (b[1] + e[1]) / 2, sure = [a, t, b, c, d, e].map(function (p) { return p[2]; }).sort(function (p, q) { return p - q; })[2];
    x0 -= 0.05 * w; x1 += 0.05 * w; function line(x) { return y0 + (y1 - y0) * (x - x0) / (x1 - x0); }
    var up = Math.max(line(t[0]) - t[1], 0), down = Math.max(d[1] - line(d[0]), 0);
    if (sure < 0.4 || w < 0.05 || up + down < 0.2 * w || up + down > 2.2 * w) { return null; }      // закрыт, прищурен или его не видно
    function full(p, r, way, most) {                         // степень, при которой дуга проходит и через крайние точки. 1: острые уголки, 0.45: почти круг
      return near([p, r].reduce(function (sum, q) { var s = (q[0] - x0) / (x1 - x0), h = near(way * (line(q[0]) - q[1]) / (most || 1), 0.05, 0.95); return sum + Math.log(h) / Math.log(near(4 * s * (1 - s), 0.05, 0.95)) / 2; }, 0), 0.42, 1.1);
    }
    return { x0: x0, y0: y0, x1: x1, y1: y1, up: up, down: down, pu: full(a, b, 1, up), pd: full(c, e, -1, down), brow: Math.max(z[k < 14 ? 5 : 8][1], z[k < 14 ? 6 : 9][1], z[k < 14 ? 7 : 10][1]) };
  }
  // Точки точные, но не до волоска. Дальше глаз уточняет сам рисунок: где кончается белок, какой толщины ресницы, откуда взять кожу для закрытого века и где в глазу радужка
  function measure(h, e) {
    var n = 128, w = e.x1 - e.x0, all = e.up + e.down, cx = (e.x0 + e.x1) / 2, cy = (e.y0 + e.y1 + e.down - e.up) / 2, big = Math.max(2 * w, 2.4 * all), k = big * h.size * PH / n, cv = document.createElement('canvas'), g, d, cs = Math.cos(h.turn), sn = Math.sin(h.turn), i, j, o;
    var L = new Float32Array(n * n), U = new Float32Array(n * n), V = new Float32Array(n * n); cv.width = cv.height = n; g = cv.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high';
    g.translate(n / 2, n / 2); g.rotate(-h.turn); g.scale(1 / k, 1 / k); g.drawImage(pic, -(h.at[0] + (cs * cx - sn * cy) * h.size) * PH, -(h.at[1] + (sn * cx + cs * cy) * h.size) * PH); d = g.getImageData(0, 0, n, n).data;
    for (i = 0; i < n * n; i++) { L[i] = 0.3 * d[4 * i] + 0.59 * d[4 * i + 1] + 0.11 * d[4 * i + 2]; U[i] = d[4 * i] - L[i]; V[i] = d[4 * i + 2] - L[i]; }
    function px(x, y) { return near(((y - cy) / big + 0.5) * n | 0, 0, n - 1) * n + near(((x - cx) / big + 0.5) * n | 0, 0, n - 1); }
    function line(s) { return e.y0 + (e.y1 - e.y0) * s; }
    function top(s) { return line(s) - e.up * Math.pow(4 * s * (1 - s), e.pu); }
    function low(s) { return line(s) + e.down * Math.pow(4 * s * (1 - s), e.pd); }
    function half(a) { a = a.slice().sort(function (p, q) { return p - q; }); return a[a.length >> 1]; }
    function part(a, q) { a = a.slice().sort(function (p, q) { return p - q; }); return a[Math.min(a.length - 1, a.length * q | 0)]; }
    var S = [], step = big / n, skin; for (i = 0; i < 19; i++) { S.push(0.05 + 0.05 * i); }
    var under = [[], [], []]; S.forEach(function (s) { for (o = 0.12 * w; o < 0.4 * w; o += step) { i = px(e.x0 + w * s, low(s) + o); under[0].push(L[i]); under[1].push(U[i]); under[2].push(V[i]); } }); skin = under.map(half);      // кожа: та, что под глазом
    var rough = half(under[0].map(function (v) { return Math.abs(v - skin[0]); }));
    function far(i) { return Math.sqrt(Math.pow(L[i] - skin[0], 2) + 2 * Math.pow(U[i] - skin[1], 2) + 2 * Math.pow(V[i] - skin[2], 2)); }
    function fit(seen, was, way) {                           // дуга, которая ближе всего к тому, что видно на рисунке, но недалеко от точек
      var best = null; if (seen.length < 6) { return was; }
      for (var a = 0.6; a < 1.62; a += 0.05) { for (var b = 0.42; b < 1.12; b += 0.06) { var err = 0.03 * all * Math.abs(a - 1) * seen.length; seen.forEach(function (p) { err += Math.min(0.25 * all, Math.abs(line(p[0]) + way * was[0] * a * Math.pow(4 * p[0] * (1 - p[0]), b) - p[1])); }); if (!best || err < best[2]) { best = [was[0] * a, b, err]; } } }
      return best;
    }
    var seen = [], limit = Math.max(20, 4 * rough); S.forEach(function (s) {      // низ: ниже него только кожа
      for (var y = low(s) - 0.22 * all, to = low(s) + 0.35 * all; y < to; y += step) { for (i = 0; i < 4 && far(px(e.x0 + w * s, y + i * step)) < limit; i++) { /* кожа подряд */ } if (i > 3) { seen.push([s, y]); return; } } });
    var f = fit(seen, [e.down, e.pd], 1); e.down = f[0]; e.pd = f[1];
    seen = []; S.forEach(function (s) {                      // верх: где темные ресницы сменяются белком
      var best = 22, at = 0; for (var y = top(s) - 0.15 * all, to = Math.min(top(s) + 0.3 * all, low(s)); y < to; y += step) { var x = e.x0 + w * s, v = L[px(x, y + 1.5 * step)] - L[px(x, y - 1.5 * step)]; if (v > best) { best = v; at = y; } } if (at) { seen.push([s, at]); } });
    f = fit(seen, [e.up, e.pu], -1); e.up = f[0]; e.pu = f[1]; all = e.up + e.down;
    var lash = [[], []], thin; S.slice(2, 17).forEach(function (s, j) { for (var y = top(s) - 0.03 * all, m = 0; m < 0.5 * all; m += step) { i = px(e.x0 + w * s, y - m); if (L[i] > 0.66 * skin[0] && far(i) < 2.2 * limit) { break; } } lash[j < 8 ? 0 : 1].push(m + 0.03 * all + step); });
    lash = lash.map(function (a) { return near(half(a), 0.07 * all, 0.42 * all); }); thin = 2.2 * Math.min(lash[0], lash[1]); lash = lash.map(function (a) { return Math.min(a, thin); }); thin = Math.max(lash[0], lash[1]);      // толщина ресниц слева и справа. Одна сторона вдруг толще: это к ним прижалась бровь
    // чем закрыть глаз: кожа вокруг него, сведённая в середину. Брови, волосы и ресницы в неё не берём. Над глазом у кожи своя тень, поэтому и мерка своя
    var keep = new Float32Array(n * n), spot = [], S2 = 2, x, y, s; function put(i) { x = cx + ((i % n + 0.5) / n - 0.5) * big; y = cy + (((i / n | 0) + 0.5) / n - 0.5) * big; s = (x - e.x0) / w; }
    function apart(i, q) { return Math.sqrt(Math.pow(L[i] - q[0], 2) + 2 * Math.pow(U[i] - q[1], 2) + 2 * Math.pow(V[i] - q[2], 2)); }
    function dusk(i) { var x = i % n, k = L[i] / (skin[0] + 1); return x < 2 || x > n - 3 || i < 2 * n || i >= n * (n - 2) || k > 1 ? 0 : rise(0.4, 0.55, k) * rise(0.3, 0.15, (Math.abs(U[i] - k * skin[1]) + Math.abs(V[i] - k * skin[2])) / (L[i] + 1)) * rise(9, 5, Math.max(Math.abs(L[i + 2] - L[i - 2]), Math.abs(L[i + 2 * n] - L[i - 2 * n])) / 2); }      // та же кожа в тени: под шляпой или чёлкой
    var over = [[], [], []], shade; S.slice(1, 18).forEach(function (s) { for (o = 1.5 * thin; o < 1.5 * thin + 0.16 * w && top(s) - o > e.brow + 0.05; o += step) { i = px(e.x0 + w * s, top(s) - o); over[0].push(L[i]); over[1].push(U[i]); over[2].push(V[i]); } });
    shade = over[0].length > 20 ? over.map(half) : skin; if (shade[0] < 0.5 * skin[0] || Math.abs(shade[1] - skin[1]) + Math.abs(shade[2] - skin[2]) > 60) { shade = skin; }
    for (i = 0; i < n * n; i++) { put(i); var mid = s > 0 && s < 1, free = y > e.brow + 0.05 && (s < -0.15 || s > 1.15 || y < (mid ? top(s) : line(s)) - 1.45 * thin || y > (mid ? low(s) : line(s)) + 0.1 * all); keep[i] = free ? Math.max(rise(1.5 * limit, 0.6 * limit, apart(i, skin)), y < line(s) ? rise(1.5 * limit, 0.6 * limit, apart(i, shade)) : 0, y < line(s) ? 0.4 * dusk(i) : 0) : 0; }
    var lid = settle(d, keep, skin);
    // радужка: овал, внутри которого всё не похоже на белок, а снаружи похоже
    var eyes = [], white = [0, 0, 0], c; for (i = 0; i < n * n; i++) { put(i); if (i % n % S2 || (i / n | 0) % S2) { continue; } if (s < 0.05 || s > 0.95) { spot.push([x, y, -1, -0.3]); continue; } if (y < top(s) + 0.1 * all || y > low(s) - 0.05 * all) { spot.push([x, y, -1, y < line(s) ? -0.06 : -0.2]); continue; } eyes.push([i, L[i]]); spot.push([x, y, i]); }
    eyes.sort(function (a, b) { return b[1] - a[1]; }); c = Math.max(1, Math.min(eyes.length, Math.max(6, eyes.length * 0.18 | 0))); eyes.slice(0, c).forEach(function (p) { white[0] += L[p[0]] / c; white[1] += U[p[0]] / c; white[2] += V[p[0]] / c; });
    function dark(i) { return near((Math.sqrt(Math.pow(L[i] - white[0], 2) + 2 * Math.pow(U[i] - white[1], 2) + 2 * Math.pow(V[i] - white[2], 2)) - 25) / 60, 0, 1); }
    spot.forEach(function (p) { p[2] = p[2] < 0 ? p[3] : dark(p[2]) - 0.45; });      // за краем глаза радужки не видно: овал заходит туда неохотно, под верхнее веко легче всего
    function round(list, was) { list.forEach(function (o) { var sum = 0, i, p, q, r; for (i = 0; i < spot.length; i++) { p = spot[i]; q = (p[0] - o[0]) / o[2]; r = (p[1] - o[1]) / o[3]; if (q * q + r * r < 1) { sum += p[2]; } } if (!was || sum > was[4]) { was = [o[0], o[1], o[2], o[3], sum]; } }); return was; }
    var tries = [], iris, a, b, r, q; for (a = 0.16; a < 0.86; a += 0.045) { for (b = -0.35; b < 0.4; b += 0.09) { for (r = 0.14; r < 0.46; r += 0.045) { [0.9, 1.1, 1.3, 1.55].forEach(function (q) { tries.push([e.x0 + w * a, cy + b * all, r * w, r * w * q]); }); } } }
    iris = round(tries); tries = []; for (a = -2; a < 3; a++) { for (b = -2; b < 3; b++) { for (r = -2; r < 3; r++) { for (q = -2; q < 3; q++) { tries.push([iris[0] + a * 0.012 * w, iris[1] + b * 0.025 * all, iris[2] + r * 0.012 * w, iris[3] * (1 + q * 0.05)]); } } } } iris = round(tries, iris);
    for (i = 0; i < n * n; i++) { put(i); keep[i] = s > 0.03 && s < 0.97 && y > top(s) + 0.1 * all && y < low(s) - 0.04 * all && Math.hypot((x - iris[0]) / iris[2], (y - iris[1]) / iris[3]) > 1.13 ? rise(0.5, 0.2, dark(i)) : 0; }
    var own = settle(d, keep, white);
    return { cells: [lid, own], at: (iris[0] - e.x0) / w - 0.5, numbers: [e.x0, e.y0, e.x1, e.y1, e.up, e.down, e.pu, e.pd, lash[0], lash[1], near((iris[0] - 0.72 * iris[2] - e.x0) / w - 0.03, 0.01, 0.2), near((e.x1 - iris[0] - 0.72 * iris[2]) / w - 0.03, 0.01, 0.2), 0, iris[0], iris[1], iris[2], iris[3], cx, cy, big] };
  }
  // Плавно продолжить известные точки туда, где их нет: сначала всё мельчим, пока пустых мест не останется, потом возвращаем обратно. d: цвета 128 на 128, назад 32 на 32
  function settle(d, keep, whole) {
    var n = 128, levels = [], now = new Float32Array(4 * n * n), i, k, x, y, size = n, all = 0; for (i = 0; i < n * n; i++) { all += keep[i]; now[4 * i + 3] = keep[i]; for (k = 0; k < 3; k++) { now[4 * i + k] = d[4 * i + k] * keep[i]; } }
    if (all < 12) { x = [whole[0] + whole[1], whole[0] - (0.3 * whole[1] + 0.11 * whole[2]) / 0.59, whole[0] + whole[2]]; for (i = 0; i < n * n; i++) { now[4 * i + 3] = 1; for (k = 0; k < 3; k++) { now[4 * i + k] = x[k]; } } }
    while (size > 1) {
      levels.push(now); size >>= 1; var next = new Float32Array(4 * size * size); for (y = 0; y < size; y++) { for (x = 0; x < size; x++) { i = 4 * (y * size + x); [0, 4, 8 * size, 8 * size + 4].forEach(function (o) { for (k = 0; k < 4; k++) { next[i + k] += now[4 * (2 * y * 2 * size + 2 * x) + o + k]; } }); if (next[i + 3] > 1) { for (k = 0; k < 3; k++) { next[i + k] /= next[i + 3]; } next[i + 3] = 1; } } } now = next; }
    if (now[3]) { for (k = 0; k < 3; k++) { now[k] /= now[3]; } }
    while (size < 32) {
      var fine = levels.pop(), big = size * 2, out = new Float32Array(4 * big * big); for (y = 0; y < big; y++) { for (x = 0; x < big; x++) {
        var u = near((x + 0.5) / 2 - 0.5, 0, size - 1), v = near((y + 0.5) / 2 - 0.5, 0, size - 1), u0 = u | 0, v0 = v | 0, u1 = Math.min(size - 1, u0 + 1), v1 = Math.min(size - 1, v0 + 1), fu = u - u0, fv = v - v0; i = 4 * (y * big + x);
        for (k = 0; k < 3; k++) { out[i + k] = ((now[4 * (v0 * size + u0) + k] * (1 - fu) + now[4 * (v0 * size + u1) + k] * fu) * (1 - fv) + (now[4 * (v1 * size + u0) + k] * (1 - fu) + now[4 * (v1 * size + u1) + k] * fu) * fv) * (1 - fine[i + 3]) + fine[i + k]; } } } now = out; size = big; }
    var o = new Uint8ClampedArray(4 * 1024); for (i = 0; i < 1024; i++) { for (k = 0; k < 3; k++) { o[4 * i + k] = now[4 * i + k]; } o[4 * i + 3] = 255; } return o;
  }

  // ---- тело ----
  function body(h, mask) {                                   // куда от шеи идёт тело, где в нём грудь, насколько широки плечи и где всё это кончается. Числа в u
    var u = h.size, i, x, y, d = [Math.sin(-h.turn) * 0.5, Math.cos(h.turn) * 0.5 + 0.5], len = Math.hypot(d[0], d[1]), sx = 0, sy = 0, n = 0, wide = new Float32Array(40), t, s, low = 0, cut = false, w = 0, m = 0;
    d = [d[0] / len, d[1] / len];
    for (i = 0; i < N; i++) { if (!mask[i]) { continue; } x = (i % W + 0.5) / W * A - h.root[0]; y = ((i / W | 0) + 0.5) / H - h.root[1]; t = (x * d[0] + y * d[1]) / u; s = Math.hypot(x, y) / u; if (t > 0.35 && s < 2.8 && Math.abs(x * d[1] - y * d[0]) < 2.2 * u) { sx += x; sy += y; n++; } }
    if (n > 0.5 * u * u * H * H) { len = Math.hypot(sx, sy); d = [d[0] * 0.4 + sx / len * 0.6, d[1] * 0.4 + sy / len * 0.6]; len = Math.hypot(d[0], d[1]); d = [d[0] / len, d[1] / len]; }
    for (i = 0; i < N; i++) { if (!mask[i]) { continue; } x = (i % W + 0.5) / W * A - h.root[0]; y = ((i / W | 0) + 0.5) / H - h.root[1]; t = (x * d[0] + y * d[1]) / u; s = (x * d[1] - y * d[0]) / u; if (t >= 0 && t < 4 && Math.abs(s) < 2.4) { wide[t * 10 | 0] += 10 / (u * u * H * H); } }
    for (i = 0; i < 40 && (wide[i] > 0.25 || i < 5); i++) { low = (i + 1) / 10; }
    x = h.root[0] + d[0] * (low + 0.15) * u; y = h.root[1] + d[1] * (low + 0.15) * u; cut = x < 0 || y < 0 || x > A || y > 1;      // дальше картинка кончилась, а тело нет
    low = cut ? 2.5 : near(low, 1.1, 2.5); t = Math.min(1.1, 0.44 * low); for (i = t * 5 | 0; i < Math.min(40, t * 15); i++) { w += wide[i]; m++; }
    h.down = d; h.body = [t, near(w / (m || 1) / 2 || 2, 0.8, 2.1), low]; return h;
  }
  // Точки не сошлись, а первая сеть видит лицо на самой фигуре. Смотрим туда ещё раз, в том размере, в котором ей видно лучше всего: настоящее лицо
  // остаётся на месте, а случайное пятно расплывается. Бывает, что теперь сходятся и точки
  async function closer(f, mask, got) {
    var k = W / PW, best = null, list = f.lost.filter(function (c) {
      var b = c.box, x, y, all = 0, on = 0; for (y = Math.max(0, b[1] * k | 0); y < Math.min(H, (b[1] + b[3]) * k); y++) { for (x = Math.max(0, b[0] * k | 0); x < Math.min(W, (b[0] + b[2]) * k); x++) { all++; on += mask[y * W + x]; } }
      return on > 0.55 * all && b[1] + b[3] / 2 < f.y + 0.6 * f.h; }).sort(function (a, b) { return b.sure - a.sure; }).slice(0, 2);
    for (var i = 0; i < list.length; i++) {
      var b = list[i].box, same = 0, step, side, p, next; for (step = 0; step < 3 && b && same < 0.8; step++) {
        side = b[3] / 0.32; p = await paint(b[0] + b[2] / 2 - side / 2, b[1] + b[3] / 2 - side / 2, side); same = 0; next = null;
        pale(p).slice(0, 4).forEach(function (s) { var c = side / SIDE, o = [p.x + s.x0 * c, p.y + s.y0 * c, (s.x1 - s.x0 + 1) * c, (s.y1 - s.y0 + 1) * c], w = Math.min(b[0] + b[2], o[0] + o[2]) - Math.max(b[0], o[0]), h = Math.min(b[1] + b[3], o[1] + o[3]) - Math.max(b[1], o[1]), v = w > 0 && h > 0 ? w * h / (b[2] * b[3] + o[2] * o[3] - w * h) : 0; if (v > same) { same = v; next = o; } });
        b = next; }
      if (!b || b[3] < 0.05 * PH) { continue; } p = await refine(b); if (p.sure > SURE) { got.push(p); f.found = true; return null; }
      if (same > 0.55 && (!best || same > best.same)) { best = { box: b, same: same }; } }
    return best && best.box;
  }
  async function turned(b, maps, mask) {                     // лицо сбоку, b: его рамка. Моргать и смотреть он не будет, а волосы и одежда у него те же, что у всех
    var u = 0.62 * b[3] / PH, x0 = (b[0] + b[2] / 2) / PH, y0 = (b[1] + 0.38 * b[3]) / PH, sx = 0, n = 0, i; await dress({ box: b }, maps, mask);
    for (i = 0; i < N; i++) { var dx = (i % W + 0.5) / W * A - x0, dy = ((i / W | 0) + 0.5) / H - y0; if (Math.abs(dx) < 1.6 * u && Math.abs(dy) < 0.8 * u && maps.all[i]) { var v = maps.sum[0][i] / maps.all[i]; sx += v * dx; n += v; } }
    x0 += near(0.7 * sx / (n || 1), -0.5 * u, 0.5 * u); return body({ at: [x0, y0], size: u, turn: 0, neck: [0, 1], root: [x0, y0 + u], eyes: [], side: true }, mask);      // волосы позади лица, там и середина головы
  }
  function faceless(f, mask) {                               // лица не видно совсем: со спины или мелко. Где голова и какая она, судим по самой фигуре
    var cut = f.blob.y1 > H - 4, u = (cut ? 0.26 : 0.18) * Math.sqrt(f.blob.list.length) / H, sx = 0, n = 0, top = f.blob.y0 / H; f.blob.list.forEach(function (j) { if ((j / W | 0) / H < top + 1.4 * u) { sx += (j % W + 0.5) / W * A; n++; } });
    var at = [sx / n, top + 1.1 * u]; return body({ at: at, size: u, turn: 0, neck: [0, 1], root: [at[0], at[1] + u], eyes: [] }, mask);
  }

  function lend(h, figure, mask, maps) {                     // модель мест человека не узнала: фигуру берём у первой сети, всё, что срослось с лицом
    var i, n = 0, all = 0, m = new Uint8Array(N); function sum(i) { return maps.all[i] ? (maps.sum[0][i] + maps.sum[1][i] + maps.sum[2][i]) / maps.all[i] : 0; }
    function away(i) { return Math.hypot((i % W + 0.5) / W * A - h.at[0], ((i / W | 0) + 0.5) / H - h.at[1]) / h.size; }
    for (i = 0; i < N; i++) { var r = away(i); if (r < 0.7) { all++; n += mask[i]; } if (r < 4 && sum(i) > 0.5) { m[i] = 1; } }
    if (n > 0.6 * all) { return h; }
    blobs(m, W, H).forEach(function (b) { if (b.list.some(function (j) { return away(j) < 0.5; })) { b.list.forEach(function (j) { mask[j] = 1; figure[j] = Math.max(figure[j], sum(j)); }); } }); return h;
  }

  // ---- волосы и одежда вокруг лица ----
  async function dress(f, maps, mask) {                   // раскрашиваем кусок, в котором лицо занимает треть: так первая сеть видит лучше всего. Волосы ушли за край: смотрим и туда
    var side = f.box[3] / 0.32, x = f.box[0] + f.box[2] / 2 - side / 2, y = f.box[1] + f.box[3] / 2 - side * 0.42, todo = [[x, y, true]], i, k, p, n = SIDE, cell = PW / W / side * n;
    while (todo.length) {
      var w = todo.shift(), sum = [0, 0, 0], gx0 = Math.max(0, Math.ceil(w[0] * W / PW)), gx1 = Math.min(W - 1, Math.floor((w[0] + side) * W / PW)), gy0 = Math.max(0, Math.ceil(w[1] * H / PH)), gy1 = Math.min(H - 1, Math.floor((w[1] + side) * H / PH));
      p = (await paint(w[0], w[1], side)).p;
      for (var gy = gy0; gy <= gy1; gy++) { for (var gx = gx0; gx <= gx1; gx++) {
        var cx = ((gx + 0.5) * PW / W - w[0]) / side * n, cy = ((gy + 0.5) * PH / H - w[1]) / side * n, mid = 1 - Math.max(Math.abs(cx / n - 0.5), Math.abs(cy / n - 0.5)) * 1.98, v = [0, 0, 0], c = 0; i = gy * W + gx;
        if (mid <= 0) { continue; }
        for (var a = -1; a <= 1; a++) { for (var b = -1; b <= 1; b++) { var j = near(cy + a * cell / 3 | 0, 0, n - 1) * n + near(cx + b * cell / 3 | 0, 0, n - 1); v[0] += p[HAIR * n * n + j]; v[1] += p[CLOTH * n * n + j]; v[2] += p[SKIN * n * n + j] + p[FACE * n * n + j] + p[EYE * n * n + j] + p[(EYE + 1) * n * n + j]; c++; } }
        for (k = 0; k < 3; k++) { maps.sum[k][i] += v[k] / c * mid; } maps.all[i] += mid;
        if (w[2] && v[0] / c > 0.5 && mask[i]) { if (cx < 0.05 * n) { sum[0]++; } if (cx > 0.95 * n) { sum[1]++; } if (cy > 0.95 * n) { sum[2]++; } }
      } }
      var edge = 0.05 * 0.08 * Math.pow(side * W / PW, 2);      // волос у самого края больше восьми процентов его длины
      if (w[2]) { [[-0.8, 0], [0.8, 0], [0, 0.8]].forEach(function (d, k) { if (sum[k] > edge) { todo.push([w[0] + d[0] * side, w[1] + d[1] * side, false]); } }); }
    }
  }
  function hairy(h, sum) {                                   // видны ли у лица волосы, которые можно качать. Лысый, в шлеме, в капюшоне: нет. Ту же мерку берёт masks.js
    var c = Math.cos(h.turn), n = Math.sin(h.turn), all = 0; for (var i = 0; i < N; i++) { if (sum[0][i] < 0.5) { continue; } var x = (i % W + 0.5) / W * A - h.at[0], y = ((i / W | 0) + 0.5) / H - h.at[1], p = (c * x + n * y) / h.size, q = (c * y - n * x) / h.size; if (q > -0.5 && q < 1 && p * p + q * q < 1.82) { all += rise(0.5, 0.8, sum[0][i]); } }
    return all > 0.14 * h.size * h.size * H * H;
  }
  window.awPeople = async function (image, figure, urls, hints) {      // figure: где человек, от 0 до 1, на сетке W на H. hints: где его показал чат, [x0, y0, x1, y1] в долях
    pic = image; PW = image.naturalWidth; PH = image.naturalHeight; A = PW / PH; H = Math.round(W / A); N = W * H; ran = { parts: 0, points: 0 };
    var t0 = performance.now(), mask = figure.map(function (v) { return v > 0.5 ? 1 : 0; }), figs, got = [], i, one = { executionProviders: ['wasm'] }; mask = new Uint8Array(mask); figs = figures(mask);
    var some = figure.reduce(function (n, v) { return n + (v > 0.2 ? 1 : 0); }, 0) > 0.006 * N; hints = hints || []; if (!figs.length && !some && !hints.length) { return null; }      // людей нет: сети и загружать незачем
    parts = await ort.InferenceSession.create(urls.parts, one); points = await ort.InferenceSession.create(urls.points, one); var t1 = performance.now();
    for (i = 0; i < figs.length; i++) { figs[i].lost = []; figs[i].found = await search(windows(figs[i]), got, figs[i].lost); }
    function known(f) { return f.found || got.some(function (g) { var x = (g.box[0] + g.box[2] / 2) * W / PW | 0, y = (g.box[1] + g.box[3] / 2) * H / PH | 0; return f.blob.x0 <= x && f.blob.x1 >= x && f.blob.y0 <= y && f.blob.y1 >= y; }); }
    for (i = 0; i < figs.length; i++) { if (!known(figs[i])) { figs[i].side = await closer(figs[i], mask, got); } }
    for (i = 0; i < hints.length; i++) {                     // чат показал место, где мы лица не нашли: смотрим и туда, но верим всё равно только точкам
      var b = hints[i], bw = (b[2] - b[0]) * PW, bh = (b[3] - b[1]) * PH, mx = (b[0] + b[2]) / 2 * PW, my = (b[1] + b[3]) / 2 * PH, big = Math.max(bw, bh);
      if (!got.some(function (g) { var x = (g.box[0] + g.box[2] / 2) / PW, y = (g.box[1] + g.box[3] / 2) / PH; return x > b[0] && x < b[2] && y > b[1] && y < b[3]; })) {
        await search([[1.1, my - 0.55 * big], big > 0.4 * PH ? [0.55, b[1] * PH - 0.04 * big] : [2.4, my - 1.2 * big]].map(function (s) { return [mx - s[0] * big / 2, s[1], s[0] * big]; }), got); }
    }
    if (!got.length && some) {      // человек, похоже, есть, а фигуру целиком модель не увидела: ищем по всей картинке
      var s = Math.min(PW, PH), wide = [[(PW - s) / 2, (PH - s) / 2, s]]; if (A > 1.2) { wide.push([0, 0, s], [PW - s, 0, s]); } else if (A < 1 / 1.2) { wide.push([0, 0, s]); } await search(wide, got); }
    for (i = 0; i < got.length; i++) { got[i].q = await marks(got[i].box, true); got[i].box = around(got[i].q); }
    var t2 = performance.now(), maps = { sum: [0, 1, 2].map(function () { return new Float32Array(N); }), all: new Float32Array(N) }, list = [], cells = [];
    for (i = 0; i < got.length; i++) {
      await dress(got[i], maps, mask); var h = body(lend(head(got[i]), figure, mask, maps), mask); h.eyes = [eye(h.z, 11), eye(h.z, 17)].filter(Boolean).map(function (e) { return measure(h, e); }); var aside = h.eyes.reduce(function (sum, e) { return sum + e.at / h.eyes.length; }, 0); aside = aside < 0 ? Math.min(0, aside + 0.06) : Math.max(0, aside - 0.06);      // насколько нарисованный взгляд отведён в сторону. Чуть-чуть бывает и у того, кто смотрит прямо на нас
      h.eyes = h.eyes.map(function (e) { e.numbers[12] = near(aside, -0.12, 0.12); e.numbers.push(cells.length); cells.push(e.cells[0], e.cells[1]); return e.numbers; }); h.sure = got[i].sure; list.push(h);
    }
    for (i = 0; i < figs.length; i++) {
      if (known(figs[i])) { continue; } var o = figs[i].side ? await turned(figs[i].side, maps, mask) : faceless(figs[i], mask); if (o.size > 0.045) { list.push(o); }      // мельче дыхания всё равно не видно
    }
    var t3 = performance.now(); maps.sum.forEach(function (m) { for (i = 0; i < N; i++) { m[i] /= maps.all[i] || 1; } });
    await parts.release(); await points.release();
    var cv = document.createElement('canvas'), g, d; cv.width = W; cv.height = 2 * H + 32; g = cv.getContext('2d'); g.fillRect(0, 0, W, 2 * H + 32); d = g.createImageData(W, 2 * H);      // карты для masks.js: фигура, волосы и одежда, под ними кожа и где смотрели, а в самом низу по две заплатки на глаз
    for (i = 0; i < N; i++) { [figure[i], maps.sum[0][i], maps.sum[1][i], 1].forEach(function (v, k) { d.data[4 * i + k] = 255 * v; }); [maps.sum[2][i], maps.all[i] > 0 ? 1 : 0, 0, 1].forEach(function (v, k) { d.data[4 * (N + i) + k] = 255 * v; }); }
    list.forEach(function (h) { h.hair = !!(h.z || h.side) && hairy(h, maps.sum); }); g.putImageData(d, 0, 0); cells.forEach(function (c, i) { g.putImageData(new ImageData(c, 32, 32), 32 * i, 2 * H); }); list.forEach(function (h) { delete h.z; });
    return { people: list, maps: cv.toDataURL('image/png'), ran: ran, ms: { load: Math.round(t1 - t0), find: Math.round(t2 - t1), dress: Math.round(t3 - t2) } };
  };
})();
