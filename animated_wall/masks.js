/* Animated Wall: где на картинке что движется. Работает один раз, при сборке обоев, в сами обои не попадает.
   Чат обводит места примерно, бывает мимо на пять процентов. Поэтому картинку сначала режем на куски по её собственным
   краям и собираем куски в дерево: камень, скала, весь берег. Потом берём из дерева то, что чат накрыл почти целиком.
   Так скала не станет водой, даже если обводка на неё залезла, а небо под обводкой не оборвётся посередине. */
(function () {
  'use strict';
  var W = 640, H = 360, N, A, FINE, KNOWN;

  // ---- простые действия над полем чисел ----
  function mean(src, r, down) { return awMean(src, W, H, r, down); }
  function map(a, b, fn) { var o = new Float32Array(N), i; for (i = 0; i < N; i++) { o[i] = fn(a[i], b[i]); } return o; }
  function mul(a, b) { return a * b; }
  function smooth(a, b, x) { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); }
  function each(m, a, b) { return map(m, m, function (v) { return smooth(a, b, v); }); }
  function known(r) {                                        // средние цвета картинки и их разброс вокруг каждой точки
    if (!KNOWN[r]) {
      var m = FINE.map(function (c) { return mean(c, r); }), v = [];
      [[0, 0], [0, 1], [0, 2], [1, 1], [1, 2], [2, 2]].forEach(function (p) {
        var both = mean(map(FINE[p[0]], FINE[p[1]], mul), r), i; for (i = 0; i < N; i++) { both[i] -= m[p[0]][i] * m[p[1]][i]; } v.push(both); });
      KNOWN[r] = { m: m, v: v };
    }
    return KNOWN[r];
  }
  function guided(mask, r, eps) {                            // сглаживание маски, которое держится границ на картинке, по всем трём цветам: зелёная скала и синее небо бывают одинаково светлыми
    var q = known(r), m = q.m, v = q.v, mm = mean(mask, r), c = FINE.map(function (f) { return mean(map(f, mask, mul), r); }), a = [0, 1, 2, 3].map(function () { return new Float32Array(N); }), i;
    for (i = 0; i < N; i++) {
      var c0 = c[0][i] - m[0][i] * mm[i], c1 = c[1][i] - m[1][i] * mm[i], c2 = c[2][i] - m[2][i] * mm[i];
      var xx = v[0][i] + eps, xy = v[1][i], xz = v[2][i], yy = v[3][i] + eps, yz = v[4][i], zz = v[5][i] + eps;
      var k0 = yy * zz - yz * yz, k1 = xz * yz - xy * zz, k2 = xy * yz - xz * yy, k3 = xx * zz - xz * xz, k4 = xy * xz - xx * yz, k5 = xx * yy - xy * xy, det = xx * k0 + xy * k1 + xz * k2;
      a[0][i] = (k0 * c0 + k1 * c1 + k2 * c2) / det; a[1][i] = (k1 * c0 + k3 * c1 + k4 * c2) / det; a[2][i] = (k2 * c0 + k4 * c1 + k5 * c2) / det;
      a[3][i] = mm[i] - a[0][i] * m[0][i] - a[1][i] * m[1][i] - a[2][i] * m[2][i];
    }
    a = a.map(function (x) { return mean(x, r); });
    for (i = 0; i < N; i++) { a[3][i] = Math.min(1, Math.max(0, a[0][i] * FINE[0][i] + a[1][i] * FINE[1][i] + a[2][i] * FINE[2][i] + a[3][i])); }
    return a[3];
  }
  function shrink(m) {                                       // на точку меньше с каждой стороны: чужой край не захватит
    var o = m.slice(), i;
    for (i = W; i < N - W; i++) { o[i] = Math.min(m[i], m[i - 1], m[i + 1], m[i - W], m[i + W]); }
    return o;
  }

  // ---- картинка в цветах, где расстояние похоже на то, что видит глаз (Lab), и чуть сглаженная ----
  function colours(px) {
    var lab = [0, 1, 2].map(function () { return new Float32Array(N); }), lin = new Float32Array(256), i, r, g, b;
    for (i = 0; i < 256; i++) { lin[i] = i / 255 <= 0.04045 ? i / 255 / 12.92 : Math.pow((i / 255 + 0.055) / 1.055, 2.4); }
    function f(t) { return t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116; }
    for (i = 0; i < N; i++) {
      r = lin[px[4 * i]]; g = lin[px[4 * i + 1]]; b = lin[px[4 * i + 2]];
      var x = f((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505), y = f(0.2126 * r + 0.7152 * g + 0.0722 * b), z = f((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089);
      lab[0][i] = 116 * y - 16; lab[1][i] = 1.5 * 500 * (x - y); lab[2][i] = 1.5 * 200 * (y - z);
    }
    FINE = lab.map(function (c) { return c.map(function (v) { return v / 100; }); }); KNOWN = {};
    return lab.map(function (c) { var o = c.slice(), x, y, k;
      for (y = 1; y < H - 1; y++) { for (x = 1; x < W - 1; x++) { k = y * W + x; o[k] = (4 * c[k] + 2 * (c[k - 1] + c[k + 1] + c[k - W] + c[k + W]) + c[k - W - 1] + c[k - W + 1] + c[k + W - 1] + c[k + W + 1]) / 16; } }
      return o; });
  }
  function apart(lab, i, j) { var l = lab[0][i] - lab[0][j], a = lab[1][i] - lab[1][j], b = lab[2][i] - lab[2][j]; return Math.sqrt(l * l + a * a + b * b); }

  // ---- мелкие куски: соседние точки одного цвета (способ Фельценшвальба и Хуттенлохера) ----
  function pieces(lab, k, least, most) {
    var up = new Int32Array(N), size = new Int32Array(N).fill(1), rough = new Float32Array(N), count = new Int32Array(1025), n = 0, i, x, y, e;
    var from = new Int32Array(N * 4), to = new Int32Array(N * 4), weight = new Float32Array(N * 4), order;
    for (i = 0; i < N; i++) { up[i] = i; }
    function find(a) { while (up[a] !== a) { up[a] = up[up[a]]; a = up[a]; } return a; }
    function join(a, b) { if (size[a] < size[b]) { var t = a; a = b; b = t; } up[b] = a; size[a] += size[b]; return a; }
    function add(a, b) { from[n] = a; to[n] = b; weight[n] = apart(lab, a, b); count[Math.min(1023, weight[n] * 16 | 0) + 1]++; n++; }
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) { i = y * W + x;
      if (x < W - 1) { add(i, i + 1); } if (y < H - 1) { add(i, i + W); if (x < W - 1) { add(i, i + W + 1); } if (x) { add(i, i + W - 1); } } } }
    for (i = 0; i < 1024; i++) { count[i + 1] += count[i]; }
    order = new Int32Array(n);
    for (i = 0; i < n; i++) { order[count[Math.min(1023, weight[i] * 16 | 0)]++] = i; }
    for (i = 0; i < n; i++) { e = order[i]; var a = find(from[e]), b = find(to[e]);
      if (a !== b && size[a] + size[b] <= most && weight[e] <= Math.min(rough[a] + k / size[a], rough[b] + k / size[b])) { rough[join(a, b)] = weight[e]; } }
    for (i = 0; i < n; i++) { e = order[i]; a = find(from[e]); b = find(to[e]); if (a !== b && (size[a] < least || size[b] < least)) { join(a, b); } }
    var names = new Int32Array(N).fill(-1), label = new Int32Array(N), all = 0;
    for (i = 0; i < N; i++) { a = find(i); if (names[a] < 0) { names[a] = all++; } label[i] = names[a]; }
    return { label: label, n: all };
  }

  // ---- дерево: каждый раз сливаем двух самых похожих соседей ----
  function tree(lab, p) {
    var BINS = 16, n = p.n, all = 2 * n - 1, area = new Float64Array(all), hist = new Float32Array(all * BINS * 3), near = [], left = new Int32Array(all).fill(-1), right = new Int32Array(all).fill(-1), gone = new Uint8Array(all), heap = [], i, c, x, y;
    for (i = 0; i < all; i++) { near.push(null); }
    for (i = 0; i < n; i++) { near[i] = new Map(); }
    for (i = 0; i < N; i++) { var l = p.label[i]; area[l]++;
      hist[(l * 3) * BINS + Math.min(BINS - 1, lab[0][i] / 100 * BINS | 0)]++;
      for (c = 1; c < 3; c++) { hist[(l * 3 + c) * BINS + Math.min(BINS - 1, (Math.tanh(lab[c][i] / 25) * 0.5 + 0.5) * BINS | 0)]++; } }
    function touch(a, b, edge) { var t = near[a].get(b); if (!t) { t = [0, 0]; near[a].set(b, t); near[b].set(a, t); } t[0]++; t[1] += edge; }
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) { i = y * W + x;
      if (x < W - 1 && p.label[i] !== p.label[i + 1]) { touch(p.label[i], p.label[i + 1], apart(lab, i - (x ? 1 : 0), i + (x < W - 2 ? 2 : 1))); }
      if (y < H - 1 && p.label[i] !== p.label[i + W]) { touch(p.label[i], p.label[i + W], apart(lab, i - (y ? W : 0), i + (y < H - 2 ? 2 * W : W))); } } }
    function differ(a, b) {                                  // 0: одно и то же, 1: ничего общего
      var d = 0, k, u, v, t = near[a].get(b);
      for (k = 0; k < BINS * 3; k++) { u = hist[a * BINS * 3 + k] / area[a]; v = hist[b * BINS * 3 + k] / area[b]; if (u + v > 0) { d += (u - v) * (u - v) / (u + v); } }
      return (0.6 * d / 6 + 0.4 * Math.min(1, t[1] / t[0] / 30)) * Math.pow(Math.min(area[a], area[b]) / N, 0.13);
    }
    function push(a, b) { var item = [differ(a, b), a, b], j = heap.push(item) - 1, up; while (j && heap[up = (j - 1) >> 1][0] > item[0]) { heap[j] = heap[up]; j = up; } heap[j] = item; }
    function pop() { var top = heap[0], item = heap.pop(), j = 0, k; if (heap.length) { while ((k = 2 * j + 1) < heap.length) { if (k + 1 < heap.length && heap[k + 1][0] < heap[k][0]) { k++; } if (heap[k][0] >= item[0]) { break; } heap[j] = heap[k]; j = k; } heap[j] = item; } return top; }
    for (i = 0; i < n; i++) { near[i].forEach(function (_, b) { if (b > i) { push(i, b); } }); }
    var next = n;
    while (next < all && heap.length) {
      var t = pop(), a = t[1], b = t[2];
      if (gone[a] || gone[b]) { continue; }
      gone[a] = gone[b] = 1; left[next] = a; right[next] = b; area[next] = area[a] + area[b]; near[next] = new Map();
      for (i = 0; i < BINS * 3; i++) { hist[next * BINS * 3 + i] = hist[a * BINS * 3 + i] + hist[b * BINS * 3 + i]; }
      [a, b].forEach(function (from) { near[from].forEach(function (e, to) { if (gone[to]) { return; }
        near[to].delete(from); var old = near[next].get(to); if (old) { old[0] += e[0]; old[1] += e[1]; } else { old = [e[0], e[1]]; near[next].set(to, old); near[to].set(next, old); } }); near[from] = null; });
      near[next].forEach(function (_, to) { push(next, to); });
      next++;
    }
    return { label: p.label, n: n, all: next, area: area, left: left, right: right };
  }
  // Какие куски взять. want: насколько каждая точка внутри обводки, от 0 до 1. price: сколько точек ошибки стоит ещё один отдельный кусок
  function choose(t, want, price) {
    var got = new Float64Array(t.all), best = new Float64Array(t.all), whole = new Uint8Array(t.all), take = new Uint8Array(t.all), i, out = new Float32Array(N);
    for (i = 0; i < N; i++) { got[t.label[i]] += want[i]; }
    for (i = 0; i < t.all; i++) {
      if (i >= t.n) { got[i] = got[t.left[i]] + got[t.right[i]]; }
      best[i] = Math.min(got[i], t.area[i] - got[i]) + price; whole[i] = 1;
      if (i >= t.n && best[t.left[i]] + best[t.right[i]] < best[i]) { best[i] = best[t.left[i]] + best[t.right[i]]; whole[i] = 0; }
      take[i] = got[i] > t.area[i] / 2 ? 1 : 0;
    }
    for (i = t.all - 1; i >= t.n; i--) { if (whole[i]) { [t.left[i], t.right[i]].forEach(function (c) { take[c] = take[i]; whole[c] = 1; }); } }
    for (i = 0; i < N; i++) { out[i] = take[t.label[i]]; }
    return out;
  }

  // ---- какие цвета внутри области, а какие вокруг ----
  function palette(lab) {
    var n = 16, bin = new Uint16Array(N), i;
    function hue(v) { return Math.min(n - 1, (Math.tanh(v / 25) * 0.5 + 0.5) * n | 0); }
    for (i = 0; i < N; i++) { bin[i] = (Math.min(n - 1, lab[0][i] / 100 * n | 0) * n + hue(lab[1][i])) * n + hue(lab[2][i]); }
    return { n: n, bin: bin, grain: grain(), lie: lie() };
  }
  function grain() {                                         // насколько пёстро вокруг точки: небо и туман гладкие, камни, снег на склонах и лес нет
    var l = mean(FINE[0], 2), d = mean(map(FINE[0], l, function (a, b) { return Math.abs(a - b) / (b + 0.1); }), 3), o = new Uint8Array(N), i;
    for (i = 0; i < N; i++) { o[i] = Math.min(15, Math.max(0, Math.round(Math.log2(d[i] + 0.0005) * 2 + 21))); }
    return o;
  }
  function lie() {                                           // куда вытянут рисунок: рябь и отражения лежат полосами, камни нет
    var l = FINE[0], a = new Float32Array(N), b = new Float32Array(N), o = new Uint8Array(N), i;
    for (i = W; i < N - W; i++) { a[i] = Math.abs(l[i + 1] - l[i - 1]); b[i] = Math.abs(l[i + W] - l[i - W]); }
    a = mean(a, 4); b = mean(b, 4);
    for (i = 0; i < N; i++) { o[i] = Math.min(15, Math.max(0, Math.round(Math.log2((a[i] + 0.001) / (b[i] + 0.001)) * 3 + 9))); }
    return o;
  }
  function others(q, zone) { return map(q, zone, function (a, b) { return b > 0.004 ? 1 - a : 0; }); }
  function likely(c, q, o, t, more) {                        // логарифм: во сколько раз цвета этого куска чаще внутри (q), чем снаружи (o). more: на что ещё смотреть, пестроту или направление рисунка
    var n = c.n, h = [new Float32Array(n * n * n), new Float32Array(n * n * n)], sum = [1, 1], i, pass, was, x, y, z, k, whole = new Float64Array(t.n), out = new Float32Array(N);
    for (i = 0; i < N; i++) { h[0][c.bin[i]] += q[i]; sum[0] += q[i]; h[1][c.bin[i]] += o[i]; sum[1] += o[i]; }
    for (pass = 0; pass < 2; pass++) { h.forEach(function (g) { was = g.slice();
      for (x = 0; x < n; x++) { for (y = 0; y < n; y++) { for (z = 0; z < n; z++) { k = (x * n + y) * n + z;
        g[k] = was[k] * 2 + (x ? was[k - n * n] : 0) + (x < n - 1 ? was[k + n * n] : 0) + (y ? was[k - n] : 0) + (y < n - 1 ? was[k + n] : 0) + (z ? was[k - 1] : 0) + (z < n - 1 ? was[k + 1] : 0); } } } }); }
    for (i = 0; i < N; i++) { whole[t.label[i]] += Math.max(-4, Math.min(4, Math.log((h[0][c.bin[i]] / 64 / sum[0] + 2e-5) / (h[1][c.bin[i]] / 64 / sum[1] + 2e-5)))); }
    (more || []).forEach(function (kind) {
      var r = [new Float32Array(16), new Float32Array(16)];
      for (i = 0; i < N; i++) { r[0][c[kind][i]] += q[i]; r[1][c[kind][i]] += o[i]; }
      r = r.map(function (g, side) { return g.map(function (v, j) { return (2 * v + (g[j - 1] || 0) + (g[j + 1] || 0)) / 4 / sum[side] + 0.004; }); });
      for (i = 0; i < N; i++) { whole[t.label[i]] += Math.max(-2.5, Math.min(1, Math.log(r[0][c[kind][i]] / r[1][c[kind][i]]))); }
    });
    for (i = 0; i < N; i++) { out[i] = whole[t.label[i]] / t.area[t.label[i]]; }
    return out;
  }
  function level(m) {                                        // верх обводки ровный: озеро или море. У реки он горбом, и прямой линии там нет
    var tops = [], x, y;
    for (x = 0; x < W; x++) { for (y = 0; y < H; y++) { if (m[y * W + x] > 0.5) { tops.push(y); break; } } }
    tops.sort(function (a, b) { return a - b; });
    return tops[tops.length * 0.8 | 0] - tops[tops.length * 0.2 | 0] < 0.1 * H;
  }
  // Дальний край воды почти всегда прямая линия поперёк картинки: горизонт или берег. Ищем её рядом с краем обводки
  function horizon(lab, m) {
    var tops = [], x, y, c, i, best = 0, at = -1, all = [], sum = 0;
    for (i = 0; i < N; i++) { sum += m[i]; }
    for (x = 0; x < W; x++) { for (y = 0; y < H; y++) { if (m[y * W + x] > 0.5) { tops.push([y, x]); break; } } }
    tops.sort(function (a, b) { return a[0] - b[0]; });
    if (tops.length < W * 0.25) { return -1; }
    var middle = tops[tops.length >> 1][0], near = tops.filter(function (p) { return Math.abs(p[0] - middle) < H * 0.09; });
    for (y = Math.max(9, Math.round(middle - H * 0.09)); y < Math.min(H - 9, middle + Math.min(H * 0.09, 0.35 * sum / tops.length)); y++) {
      var thin = [0, 0, 0], thick = [0, 0, 0], k;              // перепад на самой линии и разница между полосами над ней и под ней
      near.forEach(function (p) { for (c = 0; c < 3; c++) { for (k = 1; k <= 8; k++) { i = lab[c][(y - k) * W + p[1]] - lab[c][(y + k - 1) * W + p[1]]; thick[c] += i / 8; if (k < 3) { thin[c] += i / 2; } } } });
      var edge = Math.sqrt(Math.hypot.apply(null, thin) * Math.hypot.apply(null, thick)) / near.length;
      all.push(edge); if (edge > best) { best = edge; at = y; }
    }
    all.sort(function (a, b) { return a - b; });
    return best > 1 && best > 1.8 * all[all.length >> 1] ? at : -1;
  }

  // ---- маска для каждого движения ----
  function polys(area) { return !area || !area.length ? [] : typeof area[0][0] === 'number' ? [area] : area; }
  function raster(g, list) {
    var m = new Float32Array(N), d, i;
    g.fillStyle = '#000'; g.fillRect(0, 0, W, H); g.fillStyle = '#fff';
    list.forEach(function (poly) { g.beginPath(); poly.forEach(function (p) { g.lineTo(p[0] * W, p[1] * H); }); g.fill(); });
    d = g.getImageData(0, 0, W, H).data;
    for (i = 0; i < N; i++) { m[i] = d[4 * i] / 255; }
    return m;
  }
  function tint(px, q) {                                     // насколько оттенок точки обычен для этой области
    var sum = 0, m = [0, 0], v = [0, 0], i, k, r, a = [new Float32Array(N), new Float32Array(N)], out = new Float32Array(N);
    for (i = 0; i < N; i++) { r = 24 + px[4 * i] + px[4 * i + 1] + px[4 * i + 2]; a[0][i] = (px[4 * i] - px[4 * i + 1]) / r; a[1][i] = (px[4 * i + 2] - px[4 * i + 1]) / r; sum += q[i]; m[0] += q[i] * a[0][i]; m[1] += q[i] * a[1][i]; }
    for (k = 0; k < 2; k++) { m[k] /= sum || 1; for (i = 0; i < N; i++) { v[k] += q[i] * Math.min(Math.pow(a[k][i] - m[k], 2), 0.01); } v[k] = Math.max(v[k] / (sum || 1), 0.0004); }
    for (i = 0; i < N; i++) { out[i] = 1.6 - 0.5 * (Math.pow(a[0][i] - m[0], 2) / v[0] + Math.pow(a[1][i] - m[1], 2) / v[1]); }
    return out;
  }
  function spots(m, keep) {                                  // оставить только те пятна, которые прошли проверку
    var out = new Float32Array(N);
    awPieces(m.map(function (v) { return v < 0.08 ? 0 : 1; }), W, H).forEach(function (s) { if (keep(s.list)) { s.list.forEach(function (j) { out[j] = m[j]; }); } });
    return out;
  }
  // За стеклом мокнет всё: фонари, дома, прохожие. Вещь из комнаты выдаёт себя тем, что доходит до края окна: стоит на подоконнике, свисает сверху
  function behind(m, area, cut, told, lab) {                      // told: чат уже назвал, что загораживает окно, значит у верха картинки и у её боков чужого нет
    var gap = map(m, area, function (a, b) { return b > 0.5 && a < 0.6 ? 1 : 0; });
    function out(x, y) { return x >= 0 && y >= 0 && x < W && y < H && area[y * W + x] < 0.5; }
    if (lab) { gap = gap.map(function (v, j) { var x = j % W, y = j / W | 0; return v && !(out(x, y + 2) || out(x - 2, y) || out(x + 2, y) || out(x, y - 2)) ? 1 : 0; }); }      // узкая полоска вдоль рамы не должна связывать разные предметы
    var wet = spots(gap, lab ? function (list) {             // фонарь за окном кончается у рамы, а кресло перед окном продолжается и за ней
      var touch = 0, same = 0;
      if (list.some(function (j) { var x = j % W, y = j / W | 0; return cut[j] > 0.35 || y > H - 4 || !told && (x < 3 || y < 3 || x > W - 4); })) { return false; }
      list.forEach(function (j) { var x = j % W, y = j / W | 0; [[0, 4], [-4, 0], [4, 0], [0, -4]].forEach(function (d) {
        if (!out(x + d[0], y + d[1])) { return; }
        for (var i = 1, near = 99; i <= 4; i++) { var u = x + d[0] * (1 + i / 4) | 0, v = y + d[1] * (1 + i / 4) | 0, k = Math.min(H - 1, Math.max(0, v)) * W + Math.min(W - 1, Math.max(0, u)); if (m[k] > 0.5) { return; } near = Math.min(near, apart(lab, j, k)); }
        touch++; same += near < 12;
      }); });
      return same < 0.3 * touch || !touch;
    } : function (list) { return !list.some(function (j) { var x = j % W, y = j / W | 0;
      return cut[j] > 0.35 || out(x, y + 3) || y > H - 4 || out(x - 3, y) || out(x + 3, y) || out(x, y - 3) || !told && (x < 3 || y < 3 || x > W - 4); }); });
    wet = mean(wet, 2);
    return map(m, map(wet, area, function (a, b) { return a > 0 && b > 0.5 ? 1 : 0; }), Math.max);
  }
  function depth(m, from, to) {                              // насколько точка в глубине области: 0 у края, 1 глубже to точек. Край самой картинки не край области
    var d = new Float32Array(N), i, x, y;
    function near(x, y, more) { return x < 0 || y < 0 || x >= W || y >= H ? 99 : d[y * W + x] + more; }
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) { d[y * W + x] = m[y * W + x] < 0.97 ? 0 : Math.min(near(x - 1, y, 1), near(x, y - 1, 1), near(x - 1, y - 1, 1.4), near(x + 1, y - 1, 1.4)); } }
    for (y = H - 1; y >= 0; y--) { for (x = W - 1; x >= 0; x--) { i = y * W + x; d[i] = Math.min(d[i], near(x + 1, y, 1), near(x, y + 1, 1), near(x + 1, y + 1, 1.4), near(x - 1, y + 1, 1.4)); } }
    return each(d, from, to);
  }
  function aura(lab, m) {                                    // нарисованный луч шире обводки: берём и то рядом, что светится тем же цветом
    var near = mean(m, 34), by = 0, glow = new Float32Array(N), mid = [1, 2].map(function (ch) {
      var a = 0, b = 0, p = 1e-6, q = 1e-6, i; for (i = 0; i < N; i++) { p += m[i]; a += m[i] * lab[ch][i]; if (near[i] > 0.004 && m[i] < 0.02) { q++; b += lab[ch][i]; } }
      return { sky: b / q, by: a / p - b / q };
    });
    mid.forEach(function (c, k) { by += c.by * c.by; for (var i = 0; i < N; i++) { if (near[i] > 0.004) { glow[i] += (lab[k + 1][i] - c.sky) * c.by; } } });
    glow = mean(mean(glow, 3), 3); var all = map(each(mean(mean(m, 8), 8), 0.02, 0.2), glow, function (a, b) { return by > 9 ? Math.max(a, smooth(0.1, 0.25, b / by)) : a; });
    all = spots(all, function (list) { return list.some(function (j) { return m[j] > 0.5; }); });      // такого же цвета пятна в стороне от луча не в счёт
    return by > 9 ? map(all, each(mean(mean(all, 6), 6), 0.01, 0.2), Math.max) : all;      // и ещё чуть шире: у луча бывает едва заметный край
  }
  function creep(lab, m, cut) {                              // чат обводит башню шире, чем она есть: полоску неба рядом с ней возвращаем небу, до настоящего края
    var taken = new Uint8Array(N), all = mean(m, 30), mid = lab.map(function (c) { return mean(map(c, m, mul), 30); }), edge = [], i, turn;
    for (i = 0; i < N; i++) { if (m[i] > 0.5) { taken[i] = 1; edge.push(i); } }
    function step(a, b) { return Math.hypot(lab[0][a] - lab[0][b], lab[1][a] - lab[1][b], lab[2][a] - lab[2][b]); }
    for (turn = 0; turn < 18 && edge.length; turn++) {
      var next = [];
      edge.forEach(function (i) { var x = i % W, y = i / W | 0; [x ? i - 1 : -1, x < W - 1 ? i + 1 : -1, y ? i - W : -1, y < H - 1 ? i + W : -1].forEach(function (j) {
        if (j < 0 || taken[j] || cut[j] < 0.05 || all[j] < 0.22 || step(i, j) > 2.5) { return; }
        if (Math.hypot(lab[0][j] - mid[0][j] / all[j], lab[1][j] - mid[1][j] / all[j], lab[2][j] - mid[2][j] / all[j]) < 9) { taken[j] = 1; next.push(j); }
      }); });
      edge = next;
    }
    return each(mean(Float32Array.from(taken), 1), 0.4, 1).map(function (v, i) { return cut[i] < 0.02 ? 0 : v; });
  }
  function crest(image) {                                    // насколько точка светлее соседей с двух противоположных сторон: у тонкой линии заметно, у края облака нет. Смотрим вдвое мельче
    var w = 2 * W, h = 2 * H, cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), v = new Float32Array(w * h), o = new Float32Array(N), D = [[1, 0], [0, 1], [1, 1], [1, -1]], x, y, i, j, k, r, a, b;
    cv.width = w; cv.height = h; g.imageSmoothingQuality = 'high'; g.drawImage(image, 0, 0, w, h); g = g.getImageData(0, 0, w, h).data;
    for (i = 0; i < w * h; i++) { v[i] = (g[4 * i] * 0.3 + g[4 * i + 1] * 0.59 + g[4 * i + 2] * 0.11) / 255; }
    for (y = 0; y < h; y++) { for (x = 0; x < w; x++) { i = y * w + x; j = (y >> 1) * W + (x >> 1); for (k = 0; k < 8; k++) {
      r = k < 4 ? 3 : 5; a = D[k & 3][0] * r; b = D[k & 3][1] * r;
      if (x - a >= 0 && x + a < w && y - Math.abs(b) >= 0 && y + Math.abs(b) < h) { o[j] = Math.max(o[j], v[i] - Math.max(v[i + b * w + a], v[i - b * w - a])); }
    } } }
    return o;
  }
  // Сама молния: тонкая линия, светлее всего вокруг с обеих сторон. Чат обводит её неточно, поэтому идём по ней и за обводку, но только по небу: гребни волн и край луны ей не продолжение
  function bolt(g, e, image, effects, taken) {
    var m = raster(g, polys(e.area)), near = mean(mean(m, 16), 12), wide = mean(mean(m, 30), 30), line = crest(image), air = new Float32Array(N).fill(1), sky = null, way = [], turn = [-W - 1, -W, -W + 1, -1, 1, W - 1, W, W + 1], i;
    effects.forEach(function (l) {
      if (l.type === 'clouds' || l.type === 'stars') { var a = raster(g, polys(l.area)); sky = sky ? map(sky, a, Math.max) : a; }
      if (l.type === 'water' || l.type === 'fire' || l.type === 'sway') { air = map(air, raster(g, polys(l.area)), function (a, b) { return a * (1 - b); }); }
    });
    if (sky) { air = map(air, map(sky, m, Math.max), mul); }
    for (i = 0; i < N; i++) { m[i] = 0; if (air[i] < 0.5 || taken[i] > 0.2) { line[i] = 0; } else if (near[i] > 0.05 && line[i] > 0.15) { m[i] = 1; way.push(i); } }
    while (way.length) { i = way.pop(); turn.forEach(function (d) { [i + d, i + 2 * d].forEach(function (j) { if (!m[j] && line[j] > 0.09 && wide[j] > 0.002) { m[j] = 1; way.push(j); } }); }); }
    return each(mean(mean(spots(mean(m, 1), function (list) { return list.length > 60; }), 2), 2), 0.02, 0.2);      // звёзды рядом не в счёт. И свет вплотную к молнии: иначе остался бы её след
  }
  // Нарисованная молния залила светом и небо рядом, а между вспышками его быть не должно. Сравниваем с небом на той же высоте, но подальше: во сколько раз темнее оно в красном, зелёном и синем
  function dusk(m, air, px) {
    var near = mean(mean(m, 22), 22), zone = each(near, 0.004, 0.05), close = map(m, air, function (a, b) { return a > 0.02 ? 0 : b; }), out = map(near, air, function (a, b) { return a < 0.004 ? b : 0; });
    function level(ch, w, r, down) { var a = mean(mean(w.map(function (v, i) { return v * px[4 * i + ch]; }), r, down), r, down), b = mean(mean(w, r, down), r, down); return map(a, b, function (a, b) { return b > 0.002 ? a / b + 2 : -1; }); }
    var k = [1, 2].map(function (ch) {
      var here = level(ch, close, 5, 5), there = level(ch, out, 70, 5);
      return mean(here.map(function (v, i) { return v < 0 || there[i] < 0 ? 1 : 1 - zone[i] * air[i] * (1 - Math.min(1, Math.max(0.2, there[i] / v))); }), 2);
    });
    return [map(k[0], k[1], function (g, b) { return Math.min(1, g * g / b); }), k[0], k[1]];      // красный хранить негде, движок считает его так же
  }
  function darker(image, dark) {                             // картинка, на которой этого света нет
    var w = image.naturalWidth, h = image.naturalHeight, small = document.createElement('canvas'), big = document.createElement('canvas'), g = small.getContext('2d'), d, i;
    small.width = W; small.height = H; d = g.createImageData(W, H); for (i = 0; i < 4 * N; i++) { d.data[i] = i % 4 > 2 ? 255 : 255 * dark[i % 4][i >> 2] + 0.5; } g.putImageData(d, 0, 0);
    big.width = big.naturalWidth = w; big.height = big.naturalHeight = h; g = big.getContext('2d'); g.drawImage(image, 0, 0); g.globalCompositeOperation = 'multiply'; g.imageSmoothingQuality = 'high'; g.drawImage(small, 0, 0, w, h);
    return big;
  }
  function skyline(m, grain) {                               // у скал, крыш и деревьев облака доходят до самого края. Где за краем такое же гладкое небо, облако или дымка, они сходят на нет понемногу
    var r = 14, all = mean(m, r), far = new Float32Array(N), slow = depth(m, 2, 14), rough = mean(m.map(function (v, i) { return grain[i] * (1 - v); }), r);
    FINE.forEach(function (f) { var a = mean(map(f, m, mul), r), b = mean(f, r), i, d; for (i = 0; i < N; i++) { if (all[i] > 0.02 && all[i] < 0.98) { d = a[i] / all[i] - (b[i] - a[i]) / (1 - all[i]); far[i] += d * d; } } });
    return far.map(function (v, i) { v = smooth(0.05, 0.12, Math.sqrt(v)) * smooth(6.5, 9, rough[i] / Math.max(0.001, 1 - all[i])); return v + slow[i] * (1 - v); });
  }
  function twigs(m) {                                        // тонкие верхушки и веточки: рядом с кроной и заметно отличаются от того, что за ней
    var near = mean(m, 7), back = near.map(function (v) { return v > 0 ? 0 : 1; }), all = mean(back, 15), behind = FINE.map(function (f) { return mean(map(f, back, mul), 15); }), stack = [], o = m.slice(), i, j;
    for (i = 0; i < N; i++) { if (m[i] > 0.5) { stack.push(i); } }
    while (stack.length) { i = stack.pop(); [i - 1, i + 1, i - W, i + W, i - W - 1, i - W + 1].forEach(function (k) {
      if (k < 0 || k >= N || o[k] > 0.5 || !near[k] || all[k] < 0.03) { return; }
      for (var c = 0, far = 0; c < 3; c++) { far += Math.pow(FINE[c][k] - behind[c][k] / all[k], 2); }
      if (far > 0.07) { o[k] = 1; stack.push(k); } }); }
    return o;
  }
  function plain(px, m, c, b) {                              // цвет неба без облаков: гладкая поверхность x, y, x2, xy, y2, y3 по самым ровным местам. Она стоит, а облака плывут по ней
    var T = 7, a, w = new Float32Array(N), fit = null, i, j, k, ch, pass, v, x, y;
    if (!b) { return null; }
    function terms(i) { x = ((i % W + 0.5) / W - (b[0] + b[2]) / 2) / (b[2] - b[0]) * 2; y = (((i / W | 0) + 0.5) / H - (b[1] + b[3]) / 2) / (b[3] - b[1]) * 2; return [1, x, y, x * x, x * y, y * y, y * y * y]; }
    function value(f, v) { for (var s = 0, k = 0; k < T; k++) { s += f[k] * v[k]; } return s; }
    for (i = 0; i < N; i++) { w[i] = m[i] > 0.6 ? (c.grain[i] < 6 ? 1 : 0.3) : 0; }
    for (pass = 0; pass < 7; pass++) {
      a = []; for (k = 0; k < T; k++) { a.push(new Float64Array(T + 3)); a[k][k] = 1e-3; }
      for (i = 0; i < N; i += 3) { if (!w[i]) { continue; } v = terms(i); for (k = 0; k < T; k++) { for (j = 0; j < T; j++) { a[k][j] += w[i] * v[k] * v[j]; } for (ch = 0; ch < 3; ch++) { a[k][T + ch] += w[i] * v[k] * px[4 * i + ch] / 255; } } }
      for (k = 0; k < T; k++) { for (j = k, i = k + 1; i < T; i++) { if (Math.abs(a[i][k]) > Math.abs(a[j][k])) { j = i; } } v = a[k]; a[k] = a[j]; a[j] = v;
        for (i = 0; i < T; i++) { if (i !== k) { var by = a[i][k] / a[k][k]; for (j = k; j < T + 3; j++) { a[i][j] -= by * a[k][j]; } } } }
      fit = [0, 1, 2].map(function (ch) { return a.map(function (row, k) { return row[T + ch] / row[k]; }); });
      for (i = 0; i < N; i += 3) { if (m[i] > 0.6) { v = terms(i); for (j = 0, ch = 0; ch < 3; ch++) { j += Math.pow(px[4 * i + ch] / 255 - value(fit[ch], v), 2); } w[i] = 1 / (1 + j / 0.004); } }
    }
    return fit;
  }
  function growing(e, m, cut, t, c) {
    var b = edges(m), size, far = new Float32Array(N), q = new Float32Array(N), o = new Float32Array(N), ring = map(mean(m, 22), mean(m, 9), function (a, b) { return a > 0.02 && b < 0.02 ? 1 : 0; }), prior = mean(mean(m, 11), 11), i, x, y, step, l, all = 0, out = 0, got = 0, part;
    if (!b) { return m; }
    for (i = 0; i < N; i++) { x = i % W / W; y = (i / W | 0) / H;
      far[i] = e.anchor === 'top' ? (y - b[1]) / (b[3] - b[1]) : e.anchor === 'left' ? (x - b[0]) / (b[2] - b[0]) : e.anchor === 'right' ? (b[2] - x) / (b[2] - b[0]) : (b[3] - y) / (b[3] - b[1]);
      m[i] *= 1 - cut[i]; prior[i] -= 0.8 * cut[i]; all += m[i];
      q[i] = m[i] * (1 - smooth(0.3, 0.55, far[i])); o[i] = ring[i] * smooth(0.2, 0.4, far[i]); out += o[i]; }      // обводка неточная, поэтому фон берём чуть поодаль от неё
    if (out > 60) {                                        // за дальним краем обводки виден фон: по нему и отличаем
      for (step = 0; step < 3; step++) {
        l = likely(c, q, o, t, ['grain']);
        for (i = 0; i < N; i++) { q[i] = prior[i] < 0.05 ? 0 : 1 / (1 + Math.exp(-1.3 * (4 * (prior[i] - 0.5) + 1.2 * l[i]))); }
        part = choose(t, q, N * 0.0006);
        for (i = 0; i < N; i++) { q[i] = part[i] * Math.min(1, prior[i] * 2); o[i] = part[i] ? 0 : Math.max(ring[i], m[i]); }
      }
      part = spots(part, function (list) { return list.length > 40 && list.some(function (j) { return far[j] < 0.4; }); });
      for (i = 0; i < N; i++) { got += part[i] * m[i]; }
      if (got > 0.12 * all) {
        part = map(part, spots(part.map(function (v) { return 1 - v; }), function (list) { return list.length < 0.015 * N; }), Math.max);      // тени и просветы внутри кроны качаются вместе с ней
        part = twigs(part);
        return each(guided(part, 4, 0.0006), 0.15, 0.5);     // край берём с запасом: полоска неба вокруг ветки незаметна, а обрезанная ветка видна
      }
    }
    e.power = new Float32Array(N).fill(0.35);                // отличить от фона не вышло: пусть едва дышит
    return mean(mean(m, 6), 6);
  }
  function edges(m) {                                        // рамка вокруг области: без случайных точек по краям
    var rows = new Float32Array(H), cols = new Float32Array(W), sum = 0, i;
    for (i = 0; i < N; i++) { rows[i / W | 0] += m[i]; cols[i % W] += m[i]; sum += m[i]; }
    function ends(line) { var a = 0, left = 0, b = line.length - 1, right = 0; while (a < b && (left += line[a]) < sum * 0.004) { a++; } while (b > a && (right += line[b]) < sum * 0.004) { b--; } return [a / line.length, (b + 1) / line.length]; }
    var x = ends(cols), y = ends(rows);
    return sum > 8 ? [x[0], y[0], x[1], y[1]] : null;
  }
  function framed(lab, list, m, area) {                            // стекло кончается прямой рамой. Если маска местами дошла ровно до неё, а местами вылезла, лишнее отрезаем: на подоконник дождь не попадёт
    var L = lab[0], o = m.slice();
    list.forEach(function (poly) {
      var turn = 0; poly.forEach(function (p, i) { var q = poly[(i + 1) % poly.length]; turn += p[0] * q[1] - q[0] * p[1]; });
      poly.forEach(function (p, i) {
        var q = poly[(i + 1) % poly.length], ax = p[0] * W, ay = p[1] * H, dx = q[0] * W - ax, dy = q[1] * H - ay, len = Math.hypot(dx, dy), nx = -dy / len * (turn < 0 ? -1 : 1), ny = dx / len * (turn < 0 ? -1 : 1), best = null, rim = [], a, b, k, x, y;
        if (len < 40) { return; }
        for (k = 3; k < len - 2; k += 2) { for (a = -14; a < 22; a++) { x = Math.round(ax + dx * k / len + nx * a); y = Math.round(ay + dy * k / len + ny * a); if (x >= 0 && y >= 0 && x < W && y < H && m[y * W + x] > 0.5) { break; } } rim[k] = a; }
        for (a = -9; a <= 17; a++) { for (b = Math.max(-9, a - 9); b <= Math.min(17, a + 9); b++) {
          var up = 0, down = 0, n = 0, own = 0, far = 0, t, inside, outside;
          for (k = 3; k < len - 2; k += 2) { t = k / len; x = ax + dx * t + nx * (a + (b - a) * t); y = ay + dy * t + ny * (a + (b - a) * t); inside = Math.round(y + 1.6 * ny) * W + Math.round(x + 1.6 * nx); outside = Math.round(y - 1.6 * ny) * W + Math.round(x - 1.6 * nx);
            if (x < 3 || y < 3 || x > W - 4 || y > H - 4) { continue; } n++; t = rim[k] - a - (b - a) * t; own += Math.abs(t) < 1.6; far += t < -10; t = L[inside] - L[outside]; if (t > 2.5) { up++; } else if (t < -2.5) { down++; } }
          t = Math.max(up, down) / Math.max(n, 1); if (n > len * 0.3 && t > 0.6 && own > 0.12 * n && far < 0.04 * n && (!best || a + b + 8 * t > best[2])) { best = [a, b, a + b + 8 * t]; }
        } }
        if (!best) { return; }
        for (k = 0; k < N; k++) { x = k % W - ax; y = (k / W | 0) - ay; a = (x * dx + y * dy) / len / len; b = x * nx + y * ny - best[0] - (best[1] - best[0]) * a; if (a > -0.03 && a < 1.03 && b < 1 && b > -24) { o[k] = area[k] = 0; } }
      });
    });
    return o;
  }
  function shape(g, e, px, guide, t, c, lab, disc) {       // disc: где луна и солнце
    var i, list = polys(e.area), m, cut, want, near;
    if (!list.length) { return new Float32Array(N).fill(1); }
    m = raster(g, list); cut = raster(g, polys(e.except));
    if (e.type === 'fog') { return mean(mean(map(m, cut, function (a, b) { return a * (1 - b); }), 14), 14); }
    if (e.type === 'sway') { return growing(e, m, mean(mean(cut, 2), 2), t, c); }
    if (e.edge === 'soft') { i = e.fan ? 26 : 6; return mean(mean(map(m, cut, function (a, b) { return a * (1 - b); }), i), i); }
    near = mean(mean(m, 16), 12);
    if (e.type === 'fire') {                                 // самое горячее рядом с обводкой: по нему движок пускает языки. Стены, которые огонь только освещает, не горят
      var heat = new Float32Array(N), core = new Float32Array(N), levels = [], top;
      for (i = 0; i < N; i++) {
        if (near[i] < 0.02) { continue; }
        heat[i] = (px[4 * i] * 0.6 + px[4 * i + 1] * 0.7) / 255 * smooth(1.15, 1.7, (px[4 * i] + 20) / (px[4 * i + 2] + 20)); if (heat[i] > 0) { levels.push(heat[i]); }
        core[i] = heat[i] > 0.4 ? 1 : px[4 * i] > 240 && px[4 * i + 1] > 210 ? 0.5 : 0;
      }
      levels.sort(function (a, b) { return a - b; }); top = Math.max(0.4, levels[levels.length * 0.985 | 0] || 0);
      core = spots(core, function (list) { return list.filter(function (j) { return core[j] === 1; }).length > 0.15 * list.length; });
      for (i = 0; i < N; i++) { if (core[i] === 0.5) { heat[i] = top; } }      // середина большого пламени белая. Горит она или это светлая стена, видно по тому, что вокруг
      for (i = 0; i < N; i++) { m[i] = smooth(0.02, 0.2, near[i]) * smooth(top * 0.62, top * 0.9, heat[i]); }
      return each(mean(spots(m, function (list) { return list.some(function (j) { return heat[j] >= top; }); }), 2), 0.05, 0.4);
    }
    var sky = e.edge === 'sky', wave = e.type === 'water', area, zone = mean(mean(m, 40), 40), prior = mean(mean(m, sky ? 20 : 9), sky ? 20 : 9), sum = 0, step, l, line = -1;
    cut = mean(mean(cut, 3), 3); area = m.slice();
    if (sky) { cut = map(cut, disc, function (a, b) { return a * (1 - b); }); }      // луну вырежем ровным кругом, а сияние вокруг неё тоже небо
    for (i = 0; i < N; i++) { sum += m[i]; m[i] *= 1 - cut[i]; prior[i] -= 0.8 * cut[i]; }        // что чат велел обойти, обходим, если и цвет там другой
    if (sum > 0.7 * N && (e.type === 'snow' || e.type === 'rain' && !e.glass)) { return mean(mean(m, 4), 4); }      // под открытым небом: снег и дождь идут перед всем
    if (sky) {                                               // у туч своих чётких краёв нет: где край не виден, пусть сходит на нет плавно
      for (step = 0; step < 4; step++) {
        l = likely(c, m, others(m, zone), t, ['grain']);
        for (i = 0; i < N; i++) { m[i] = zone[i] < 0.004 ? 0 : 1 / (1 + Math.exp(-1.3 * (5.2 * (prior[i] - 0.5) + l[i] + 1.5 * Math.min(0, l[i] + 0.5)))); }
        m = guided(m, step < 3 ? 6 : 4, 0.0012);
      }
      m = map(each(guided(behind(each(m, 0.4, 0.8), area, cut, true), 14, 0.002), 0.35, 0.95), creep(lab, m, cut), Math.max);      // светлое облако посреди неба тоже небо. Где края не видно, маска сходит на нет широко
      if (polys(e.except).length) {                          // тонкие тёмные ветки/иголки, торчащие из-за грубого except, не замазываем облаками
        var skyLum = mean(guide, 16), nearObj = mean(m.map(function (v) { return v < 0.35 ? 1 : 0; }), 8);
        for (i = 0; i < N; i++) {
          if (m[i] > 0.08 && nearObj[i] > 0.04 && guide[i] < skyLum[i] - 0.13) { m[i] = 0; }
        }
      }
      return map(m, mean(m, 1), Math.min);
    }
    for (step = 0; step < 3; step++) {
      l = likely(c, m, others(m, zone), t, wave ? ['grain', 'lie'] : []); want = new Float32Array(N);
      for (i = 0; i < N; i++) { want[i] = zone[i] < 0.004 || (i / W | 0) < line ? 0 : 1 / (1 + Math.exp(-1.3 * ((wave ? 3.8 : 5.2) * (prior[i] - 0.5) + (wave ? 1.2 : 0.9) * l[i]))); }
      m = choose(t, want, Math.min(N * 0.002, sum * 0.004) / (wave ? 3 : 1));      // у воды мелкие камни тоже считаются
      if (wave && level(area)) { line = horizon(lab, m); for (i = 0; i < line * W; i++) { m[i] = 0; } }
    }
    if (e.type === 'rain' || e.type === 'snow') {            // стекло: у него свой оттенок, рама и переплёт другого
      var hue = tint(px, m), thick;
      m = behind(map(m, hue, function (a, h) { return a * smooth(-1.6, 0.2, h); }), area, cut, polys(e.except).length);
      m = each(guided(m, 2, 0.0012), 0.5, 0.85); if (e.glass) { m = framed(lab, list, m, area); m = behind(m, area, cut, polys(e.except).length, lab); } thick = mean(m, 5);
      return map(shrink(m), thick, function (a, b) { return a * smooth(0.3, 0.42, b); });
    }
    m = shrink(each(guided(m, 3, 0.0008), 0.3, 0.75));
    if (wave) {                                              // у берега и там, где похоже на камень, вода движется слабее: если край взят неточно, он не поплывёт
      e.power = mean(map(depth(m, 0, 2 + 11 * (1 - 0.8 * (e.waves || 0.2))), l, function (d, v) { return (0.2 + 0.8 * d) * (0.35 + 0.65 * smooth(-1.2, 0.8, v)); }), 2);
    }
    return m;
  }

  // Свеча, лампа, луна: чат показал рядом, ставим точно на место
  function moon(L, e) {                                      // круг, внутри которого заметно светлее, чем снаружи
    var r0 = (e.size || 0.05) * H, cx = e.at[0] * W, cy = e.at[1] * H, best = 4, found = null, turns = [], i, pass, span = Math.max(0.06 * H, r0), step = span / 5, from = [cx, cy, r0 * 1.1], wide = r0 * 0.6;
    for (i = 0; i < 40; i++) { turns.push([Math.cos(i * Math.PI / 20), Math.sin(i * Math.PI / 20)]); }
    function at(x, y) { x = Math.round(x); y = Math.round(y); return x < 0 || y < 0 || x >= W || y >= H ? NaN : L[y * W + x]; }
    for (pass = 0; pass < 3; pass++) {
      for (var dx = -5; dx <= 5; dx++) { for (var dy = -5; dy <= 5; dy++) { for (var k = -5; k <= 5; k++) {
        var x = from[0] + dx * step, y = from[1] + dy * step, r = from[2] + k * wide / 5, all;
        if (r < 3) { continue; }
        all = turns.map(function (t) { return at(x + t[0] * (r - 1.5), y + t[1] * (r - 1.5)) - at(x + t[0] * (r + 2), y + t[1] * (r + 2)); }).filter(function (v) { return v === v; }).sort(function (a, b) { return a - b; });
        var middle = all.slice(all.length >> 2, all.length - (all.length >> 3)), sum = 0;       // четверть края может быть за тучей
        middle.forEach(function (v) { sum += v; });
        if (middle.length > 15 && sum / middle.length > best) { best = sum / middle.length; found = [x, y, r]; }
      } } }
      if (!found) { return null; }
      from = found; step /= 4; wide /= 4;
    }
    return { at: [found[0] / W, found[1] / H], size: found[2] / H };
  }
  function snapColor(px, cx, cy, r) {
    var r0 = Math.max(2, r * 1.15), r1 = Math.max(r0 + 3, r * 2.4), x, y, sr = 0, sg = 0, sb = 0, sw = 0;
    for (y = Math.max(0, Math.floor(cy - r1)); y <= Math.min(H - 1, Math.ceil(cy + r1)); y++) {
      for (x = Math.max(0, Math.floor(cx - r1)); x <= Math.min(W - 1, Math.ceil(cx + r1)); x++) {
        var d = Math.hypot(x - cx, y - cy), j = y * W + x, pr = px[4 * j], pg = px[4 * j + 1], pb = px[4 * j + 2], mx = Math.max(pr, pg, pb), mn = Math.min(pr, pg, pb), sat = mx > 1 ? (mx - mn) / mx : 0;
        if (d >= r0 && d <= r1 && mx > 75) { var w = (mx / 255) * (0.25 + 1.8 * sat); sr += pr * w; sg += pg * w; sb += pb * w; sw += w; }
      }
    }
    if (sw < 1.5) { return null; }
    var mr = sr / sw, mg = sg / sw, mb = sb / sw, m = Math.max(mr, mg, mb, 1), k = m < 230 ? Math.min(245 / m, 1.8) : 1;
    return '#' + [mr, mg, mb].map(function (v) { var z = Math.min(255, Math.max(0, Math.round(v * k))); return (z < 16 ? '0' : '') + z.toString(16).toUpperCase(); }).join('');
  }
  function snap(lab, px, e) {
    if (!e.at || e.size > 0.1) { return null; }
    if (e.kind === 'moon' || e.kind === 'sun') { return moon(lab[0], e); }
    var cx = e.at[0] * W, cy = e.at[1] * H;
    var R = e.exact ? Math.min(0.03 * H, Math.max(4, (e.size || 0.015) * H * 1.15)) : Math.max(0.055, (e.size || 0) * 1.4) * H;
    var E = new Float32Array(N), i, x, y;
    var x0 = Math.max(0, Math.floor(cx - R * 2.4)), x1 = Math.min(W - 1, Math.ceil(cx + R * 2.4));
    var y0 = Math.max(0, Math.floor(cy - R * 2.4)), y1 = Math.min(H - 1, Math.ceil(cy + R * 2.4));
    for (y = y0; y <= y1; y++) { for (x = x0; x <= x1; x++) { i = y * W + x; E[i] = Math.max(px[4 * i], px[4 * i + 1], px[4 * i + 2]) / 255 * 100; } }
    var best = -99, from = -1, sum = 0, n = 0, far, ring = [];
    for (y = Math.max(0, Math.ceil(cy - R)); y < Math.min(H, cy + R); y++) { for (x = Math.max(0, Math.ceil(cx - R)); x < Math.min(W, cx + R); x++) {
      far = Math.hypot(x - cx, y - cy) / R; if (far > 1) { continue; }
      i = y * W + x; sum += E[i]; n++;
      var score = E[i] - (e.exact ? 28 : 34) * far * far;
      if (score > best) { best = score; from = i; }
    } }
    if (from < 0 || E[from] < sum / (n || 1) + 10) { return null; }
    var px0 = from % W, py0 = from / W | 0;
    for (y = y0; y <= y1; y++) { for (x = x0; x <= x1; x++) {
      var d0 = Math.hypot(x - px0, y - py0);
      if (d0 >= R * 1.2 && d0 <= R * 2.2) { ring.push(E[y * W + x]); }
    } }
    ring.sort(function (a, b) { return a - b; });
    var bg = ring.length ? ring[ring.length >> 2] : sum / (n || 1);
    var peak = E[from], cut = bg + 0.55 * (peak - bg), maxDist = Math.max(6, R * 1.5);
    var seen = new Uint8Array(N), stack = [from], area = 0, sx = 0, sy = 0, sw = 0; seen[from] = 1;
    while (stack.length) {
      i = stack.pop(); x = i % W; y = i / W | 0;
      var wt = Math.max(0.5, E[i] - bg); wt *= wt;
      area++; sx += x * wt; sy += y * wt; sw += wt;
      [x ? i - 1 : -1, x < W - 1 ? i + 1 : -1, y ? i - W : -1, y < H - 1 ? i + W : -1].forEach(function (j) {
        if (j >= 0 && !seen[j] && E[j] >= cut && Math.hypot(j % W - px0, (j / W | 0) - py0) <= maxDist) { seen[j] = 1; stack.push(j); }
      });
    }
    if (area > 4 * R * R) { return null; }                     // светло везде: это не лампа, а день
    var fx = sx / sw, fy = sy / sw, rad = Math.max(0.006, Math.sqrt(area / Math.PI) * 1.25 / H);
    var out = { at: [(fx + 0.5) / W, (fy + 0.5) / H], size: rad };
    if (!e.color) { var col = snapColor(px, fx, fy, rad * H); if (col) { out.color = col; } }
    return out;
  }

  // Запечённая карта огоньков для twinkle (гирлянды, огни города, окна, вывески):
  // R = область/огоньки, G (power) = уникальный ID каждого связного огонька (0..1), B (tint) = ядро + мягкий ореол.
  function twinkleMap(e, m, px) {
    var E = new Float32Array(N), i, x, y;
    for (i = 0; i < N; i++) { E[i] = Math.max(px[4 * i], px[4 * i + 1], px[4 * i + 2]); }
    var bgS = mean(E, 4), bgM = mean(E, 12), bgL = mean(E, 22), peaks = new Uint8Array(N);
    for (i = 0; i < N; i++) {
      if (m[i] < 0.08) { continue; }
      var hp = Math.max(E[i] - bgS[i], E[i] - bgM[i], 0.85 * (E[i] - bgL[i]));
      if ((E[i] > 152 && hp > 24) || (E[i] > 212 && hp > 14)) { peaks[i] = 1; }
    }
    var list = awPieces(peaks, W, H).filter(function (s) { return s.list.length >= 1 && s.list.length <= 0.015 * N; });
    if (!list.length) { return m; }
    var idMap = new Float32Array(N), halo = new Float32Array(N), dist = new Int16Array(N).fill(-1), ownRad = new Float32Array(N);
    var q = new Int32Array(N), qh = 0, qt = 0, maxR = 14;
    list.forEach(function (s, idx) {
      var cx = (s.x0 + s.x1) / 2, cy = (s.y0 + s.y1) / 2;
      var id = 0.06 + 0.90 * (((idx + 1) * 0.6180339887 + cx * 0.0137 + cy * 0.0293) % 1);
      var rad = Math.max(2.2, Math.min(9, Math.sqrt(s.list.length / Math.PI) * 1.65));
      s.list.forEach(function (j) {
        idMap[j] = id; halo[j] = 1; dist[j] = 0; ownRad[j] = rad; q[qt++] = j;
      });
    });
    while (qh < qt) {
      i = q[qh++]; var d0 = dist[i]; if (d0 >= maxR) { continue; }
      x = i % W; y = i / W | 0;
      var nb = [x ? i - 1 : -1, x < W - 1 ? i + 1 : -1, y ? i - W : -1, y < H - 1 ? i + W : -1];
      for (var k = 0; k < 4; k++) {
        var j = nb[k];
        if (j >= 0 && dist[j] < 0) {
          dist[j] = d0 + 1; idMap[j] = idMap[i]; ownRad[j] = ownRad[i];
          var sigma = ownRad[i];
          halo[j] = Math.exp(-((d0 + 1) * (d0 + 1)) / (2 * sigma * sigma)) * 0.85;
          q[qt++] = j;
        }
      }
    }
    var outM = new Float32Array(N);
    for (i = 0; i < N; i++) {
      var region = Math.min(1, m[i] * 1.6);
      outM[i] = Math.max(m[i] * 0.45, Math.min(1, halo[i] * region));
      halo[i] *= region;
      if (region < 0.05) { idMap[i] = 0; }
    }
    e.power = idMap; e.tint = halo;
    return outM;
  }

  function most(m, r, sign) {                                // самое большое (sign 1) или самое маленькое (-1) значение вокруг каждой точки, в квадрате
    var a = new Float32Array(N), b = new Float32Array(N), x, y, k, v;
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) { for (v = m[y * W + x], k = Math.max(0, x - r); k <= x + r && k < W; k++) { if (sign * (m[y * W + k] - v) > 0) { v = m[y * W + k]; } } a[y * W + x] = v; } }
    for (y = 0; y < H; y++) { for (x = 0; x < W; x++) { for (v = a[y * W + x], k = Math.max(0, y - r); k <= y + r && k < H; k++) { if (sign * (a[k * W + x] - v) > 0) { v = a[k * W + x]; } } b[y * W + x] = v; } }
    return b;
  }

  // Уточнение карты глубины (guided filter по цвету картинки), запекание псевдо-3D нормалей (G=Nx, B=Ny) и inpainting разрывов глубины
  function bakeDepth(depthImg, px) {
    if (!depthImg) { return null; }
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), i, x, y;
    cv.width = W; cv.height = H; g.drawImage(depthImg, 0, 0, W, H);
    var raw = g.getImageData(0, 0, W, H).data, d0 = new Float32Array(N);
    for (i = 0; i < N; i++) { d0[i] = raw[4 * i] / 255; }
    var dRef = guided(d0, 4, 0.0012), dSm = mean(dRef, 2);
    var out = g.createImageData(W, H), hole = new Uint8Array(N), cliff = 0;
    for (y = 0; y < H; y++) {
      for (x = 0; x < W; x++) {
        i = y * W + x;
        var xl = x ? i - 1 : i, xr = x < W - 1 ? i + 1 : i, yu = y ? i - W : i, yd = y < H - 1 ? i + W : i;
        var gx = (dSm[xr] - dSm[xl]) * 4.5, gy = (dSm[yd] - dSm[yu]) * 4.5, nz = 0.32, nl = Math.hypot(gx, gy, nz) || 1;
        out.data[4 * i] = Math.min(255, Math.max(0, Math.round(dRef[i] * 255)));
        out.data[4 * i + 1] = Math.min(255, Math.max(0, Math.round(128 + 127 * (-gx / nl))));
        out.data[4 * i + 2] = Math.min(255, Math.max(0, Math.round(128 + 127 * (-gy / nl))));
        out.data[4 * i + 3] = 255;
        // отмечаем ближнюю сторону резких разрывов глубины для 2.5D-параллакса
        var x2l = Math.max(0, x - 3), x2r = Math.min(W - 1, x + 3), y2u = Math.max(0, y - 3), y2d = Math.min(H - 1, y + 3);
        var minNb = Math.min(dRef[y * W + x2l], dRef[y * W + x2r], dRef[y2u * W + x], dRef[y2d * W + x]);
        if (dRef[i] - minNb > 0.13) { hole[i] = 1; cliff++; }
      }
    }
    g.putImageData(out, 0, 0);
    var mapUrl = cv.toDataURL('image/png'), backUrl = '', backCut = null;
    if (cliff > 30 && window.awInpaint) {
      // за ближним откроется самое большее 0,02 ширины картинки: на столько и дорисовываем, а цвет берём только со стороны дальнего
      var reach = Math.round(0.02 * W) + 1, low = most(dRef, reach, -1), cliffs = most(Float32Array.from(hole), reach, 1), wide = new Uint8Array(N);
      for (i = 0; i < N; i++) { wide[i] = hole[i] || cliffs[i] && dRef[i] - low[i] > 0.13 ? 1 : 0; }
      wide = most(Float32Array.from(wide), 2, 1);              // у самого края дальнее ещё размыто с ближним
      var lowest = most(dRef, reach + 5, -1), highest = most(dRef, reach + 5, 1);
      var filled = window.awInpaint(px, wide, W, H, reach + 6, null, function (n) { return dRef[n] > (lowest[n] + highest[n]) / 2; });
      if (filled) { backUrl = filled.url; backCut = filled.cut; }
    }
    return { map: mapUrl, back: backUrl, bcut: backCut, raw: dRef };
  }

  function blend(m) {                                        // цвет неба вокруг, продолженный под луну и скалы: от 0 до 1
    var near = mean(mean(m, 16), 16), far = mean(mean(m, 60), 60);
    return function (px, ch) {
      var a = m.map(function (v, i) { return v * px[4 * i + ch] / 255; }), b = mean(mean(a, 16), 16), c = mean(mean(a, 60), 60);
      return b.map(function (v, i) { var k = Math.min(1, near[i] * 4), all = c[i] / Math.max(1e-4, far[i]); return near[i] > 1e-3 ? v / near[i] * k + all * (1 - k) : all; });
    };
  }

  // ---- живой человек: что нашёл people.js, превращаем в маски его движений ----
  var ALIVE = { breath: 1, gaze: 1, blink: 1 };
  function alive(e) { return !!ALIVE[e.type] || e.type === 'sway' && (e.kind === 'hair' || e.kind === 'cloth'); }
  function whose(e, who, areaMask) {                         // чат может обвести кого-то одного из многих: сначала ищем точное попадание, и только если пусто — берём с запасом
    var shapes = polys(e.area).filter(function (p) { return p && p.length; });
    var list = shapes.map(function (p) { var x = p.map(function (q) { return q[0] * A; }), y = p.map(function (q) { return q[1]; }); return [Math.min.apply(null, x), Math.min.apply(null, y), Math.max.apply(null, x), Math.max.apply(null, y)]; });
    var eligible = who.people.filter(function (h) { return (h.eyes.length || e.type === 'breath' || e.type === 'sway' && h.hair) && (e.kind !== 'hair' || h.hair); });
    if (!list.length) { return eligible; }
    function anchors(h) {
      var pts = [h.at];
      if (e.type === 'breath' && h.root) {
        pts.push(h.root);
        if (h.down && h.body) {
          pts.push([h.root[0] + h.down[0] * h.body[0] * h.size, h.root[1] + h.down[1] * h.body[0] * h.size]);
          if (h.animal) { pts.push([h.root[0] + h.down[0] * h.body[2] * h.size * 0.75, h.root[1] + h.down[1] * h.body[2] * h.size * 0.75]); }
        }
      }
      return pts;
    }
    function inMask(pt) {
      var gx = Math.min(W - 1, Math.max(0, Math.round(pt[0] / A * W))), gy = Math.min(H - 1, Math.max(0, Math.round(pt[1] * H)));
      return areaMask[gy * W + gx] > 0.25;
    }
    function inBox(pt, b, pad) { return pt[0] > b[0] - pad && pt[0] < b[2] + pad && pt[1] > b[1] - pad && pt[1] < b[3] + pad; }
    if (e.type === 'breath') {
      var strict = eligible.filter(function (h) {
        var pts = anchors(h);
        return areaMask ? pts.some(inMask) : list.some(function (b) { return pts.some(function (pt) { return inBox(pt, b, 0.18 * h.size); }); });
      });
      if (strict.length) { return strict; }
    }
    return eligible.filter(function (h) {
      var pad = h.size * (e.type === 'breath' ? 1.2 : 1), pts = anchors(h);
      return list.some(function (b) { return pts.some(function (pt) { return inBox(pt, b, pad); }); });
    });
  }
  function around(h, i) { var x = (i % W + 0.5) / W * A - h.at[0], y = ((i / W | 0) + 0.5) / H - h.at[1], c = Math.cos(h.turn), n = Math.sin(h.turn); return [(c * x + n * y) / h.size, (c * y - n * x) / h.size]; }      // место точки в осях этого лица
  function person(e, who, t, c, lab, g, px, guide, disc) {
    var shapes = e.type === 'breath' ? polys(e.area).filter(function (p) { return p && p.length > 2; }) : [];
    var areaMask = shapes.length && g ? raster(g, shapes) : null;
    var list = whose(e, who, areaMask), m = new Float32Array(N), i, u = 0; list.forEach(function (h) { u = Math.max(u, h.size); });
    if (!list.length) { return { mask: m, put: { people: [] } }; }
    var r = Math.max(2, Math.round(0.1 * u * H)), soft = each(mean(mean(who.figure, r), r), 0.03, 0.45);
    var put = { people: list.map(function (h) {
      var o = { at: [h.at[0] / A, h.at[1]], size: h.size, turn: h.turn, neck: h.neck, eyes: h.eyes, root: [h.root[0] / A, h.root[1]], down: h.down, body: h.body, from: [h.at[0] / A, h.at[1]] };
      if (h.mouth && e.type === 'gaze') { o.mouth = h.mouth; }
      if (e.type === 'breath') {
        if (h.pose) { o.pose = h.pose.map(function (p) { return [p[0] / A, p[1], p[2]]; }); }
        if (h.parts) { o.parts = h.parts; }
        if (h.animal) { o.animal = true; }
      }
      return o;
    }) };
    if (e.type === 'breath') {
      m = soft.slice(); e.power = each(mean(shrink(who.figure), 2), 0.25, 0.75);
      if (areaMask) {
        var inArea = 0, allFig = 0, areaSum = 0;
        for (i = 0; i < N; i++) { allFig += m[i]; inArea += m[i] * areaMask[i]; areaSum += areaMask[i]; }
        if (list.some(function (h) { return h.animal; }) && areaSum > 0 && inArea < 0.18 * areaSum && px && guide) {
          var seg = shape(g, e, px, guide, t, c, lab, disc);
          m = each(mean(seg, Math.max(2, Math.round(0.05 * u * H))), 0.08, 0.55);
          e.power = each(mean(shrink(seg), 2), 0.25, 0.75);
        } else if (who.people.length > list.length || allFig > 0 && inArea > 0.12 * allFig && inArea < 0.78 * allFig) {
          var clip = each(mean(areaMask, Math.max(4, Math.round(0.08 * u * H))), 0.10, 0.60);
          for (i = 0; i < N; i++) { m[i] *= clip[i]; e.power[i] *= clip[i]; }
        }
      }
    }
    if (e.type === 'gaze') { list.forEach(function (h) { for (i = 0; i < N; i++) { var z = around(h, i); m[i] = Math.max(m[i], soft[i] * smooth(2.1, 1.5, Math.hypot(z[0] / 0.9, z[1] / 1.1))); } }); }
    if (e.type === 'blink') { list.forEach(function (h) { h.eyes.forEach(function (x) { var cx = (x[0] + x[2]) / 2, cy = (x[1] + x[3] + x[5] - x[4]) / 2, w = (x[2] - x[0]) * 0.72, t = (x[4] + x[5]) * 0.95; for (i = 0; i < N; i++) { var z = around(h, i); m[i] = Math.max(m[i], smooth(1.25, 0.85, Math.hypot((z[0] - cx) / w, (z[1] - cy) / t))); } }); }); }
    if (e.kind === 'cloth') { cloth(e, who, list, u, m, put, t, c, lab); }
    if (e.kind === 'hair') { hair(e, who, list, u, m, put, t, c, lab); }
    return { mask: m, put: put };
  }
  // Волосы. Первая сеть видит их хорошо только у лица, дальше путает с жилетом и плащом. Поэтому рядом с лицом берём её на слово, а дальше ищем пряди тех же цветов, и чем дальше, тем строже
  function strands(who, list, t, c) {                        // нужны и волосам, и одежде: второй раз не ищем
    var key = list.map(function (h) { return who.people.indexOf(h); }).join(); who.found = who.found || {}; if (!(key in who.found)) { who.found[key] = comb(who, list, t, c); } return who.found[key];
  }
  function comb(who, list, t, c) {
    var i, step, z, body = each(mean(who.figure, 3), 0.3, 0.7), far = new Float32Array(N).fill(9), low = new Float32Array(N), q = new Float32Array(N), o = new Float32Array(N), all = 0, need = 0, l, m;
    list.forEach(function (h) { need += 0.12 * h.size * h.size * H * H; for (i = 0; i < N; i++) { z = around(h, i); var d = Math.hypot(z[0], z[1]); if (d < far[i]) { far[i] = d; low[i] = z[1]; } } });
    for (i = 0; i < N; i++) { q[i] = far[i] < 1.35 && low[i] > -0.5 && low[i] < 1 ? smooth(0.5, 0.8, who.hair[i]) : 0; all += q[i]; }
    if (all < need) { return null; }                         // лысый, в шлеме или в капюшоне
    var sure = q.slice(); for (i = 0; i < N; i++) { o[i] = far[i] < 5 ? smooth(0.25, 0.05, who.hair[i]) : 0; }
    for (step = 0; step < 3; step++) {
      l = likely(c, q, o, t, ['grain']);
      for (i = 0; i < N; i++) {
        var hope = (far[i] < 1 ? 7 : 3.4) * (who.hair[i] - 0.5) - (0.5 + 1.1 * body[i]) * Math.pow(Math.max(0, far[i] - 1.3), 1.2) - (far[i] > 1.2 ? 1.5 * who.cloth[i] : 0) + (low[i] < -0.7 ? -1 : 0) - 4 * (1 - body[i]) * Math.max(0, low[i] - 1.7);      // выше бровей волосы всё равно стоят, а шляпу за них принять легко. Далеко под подбородком и не на теле уже земля
        q[i] = far[i] > 3.6 ? 0 : 1 / (1 + Math.exp(-1.5 * (0.9 * Math.min(l[i], who.hair[i] < 0.2 ? 2.6 : 4) + hope)));
      }
      m = choose(t, q, N * 0.0002); for (i = 0; i < N; i++) { q[i] = Math.max(sure[i], q[i] * m[i]); o[i] = far[i] < 5 && !m[i] ? 1 : 0; }
    }
    m = spots(map(m, q, function (a, b) { return a && b > 0.25 ? 1 : 0; }), function (l) { return l.some(function (j) { return sure[j] > 0.5; }); });
    m = each(guided(m, 3, 0.0006), 0.2, 0.6); l = m.slice(); for (i = W; i < N - W; i++) { l[i] = Math.max(m[i], m[i - 1], m[i + 1], m[i - W], m[i + W]); }      // с обводкой вместе: иначе она останется на месте, когда прядь уйдёт
    return { mask: l, far: far, low: low, body: body };
  }
  function reach(m) {                                        // сколько точек от каждого места до ближайшего, где m не ноль
    var d = new Float32Array(N), i, x, y; function at(x, y, more) { return x < 0 || y < 0 || x >= W || y >= H ? 999 : d[y * W + x] + more; }
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) { d[i] = m[i] ? 0 : Math.min(999, at(x - 1, y, 1), at(x, y - 1, 1), at(x - 1, y - 1, 1.4), at(x + 1, y - 1, 1.4)); } }
    for (y = H - 1; y >= 0; y--) { for (x = W - 1; x >= 0; x--) { i = y * W + x; d[i] = Math.min(d[i], at(x + 1, y, 1), at(x, y + 1, 1), at(x + 1, y + 1, 1.4), at(x - 1, y + 1, 1.4)); } }
    return d;
  }
  // Где маска оборвалась посреди пряди: по обе стороны её края один цвет. Рядом с таким местом движение сходит на нет, иначе прядь разрежет пополам
  function broken(m, lab, far) {
    var edge = new Float32Array(N), cut = new Float32Array(N), i, x, y;
    for (y = 3, i = 3 * W; y < H - 3; y++) { for (x = 0; x < W; x++, i++) {
      if (x < 3 || x > W - 4 || m[i] < 0.5) { continue; }
      [-3, 3, -3 * W, 3 * W].forEach(function (d) { if (m[i + d] < 0.3) { edge[i] = 1; if (apart(lab, i, i + d) < 11) { cut[i] = 1; } } }); } }
    edge = mean(edge, 4); cut = mean(cut, 4); return each(reach(map(cut, edge, function (a, b) { return a > 0.04 && a > 0.5 * b ? 1 : 0; })), 1, far);
  }
  // У самой головы волосы стоят, к кончикам качаются всё сильнее. Прядь, за которой виден фон, свободна, а лежащая на плечах почти стоит. Тонкая и та, что летит по воздуху, качается вовсю, а толстое на теле вдали от лица может оказаться и рукавом: ему чуть-чуть. Выше глаз не трогаем: там макушка или шляпа
  function hair(e, who, list, u, m, put, t, c, lab) {
    var i, r = Math.max(2, Math.round(0.22 * u * H)), got = strands(who, list, t, c), power = new Float32Array(N), free; put.much = 0.16 * u; e.power = power; if (!got) { return; }
    var k = 0.2 * u * H, inner = reach(got.mask.map(function (v) { return v < 0.4 ? 1 : 0; })), core = reach(inner.map(function (v) { return v > k ? 1 : 0; })), thin = mean(core.map(function (v) { return v > k + 1.5 ? 1 : 0; }), Math.max(1, r >> 1));
    var whole = broken(got.mask, lab, 0.4 * u * H);
    free = mean(mean(who.figure.map(function (v, i) { return v > 0.5 || got.mask[i] > 0.5 ? 0 : 1; }), r), r);
    for (i = 0; i < N; i++) { m[i] = got.mask[i]; power[i] = Math.min(1, Math.max(0, got.far[i] - 0.5) / 1.7) * Math.max(smooth(-0.05, 0.5, got.low[i] - 0.14), smooth(1.7, 2.5, got.far[i])) * (0.25 + 0.75 * smooth(0.04, 0.35, free[i])) * (1 - 0.7 * smooth(1.3, 1.9, got.far[i]) * smooth(0.6, 0.2, thin[i]) * got.body[i]) * whole[i]; }
    visible(m, power, put.much, u);
  }

  // Одежда. Ткань первая сеть видит только на груди и плечах, поэтому дальше ищем те же цвета внутри фигуры: пенёк, меч и кот рядом
  // с человеком к ним не относятся. Качаются свободные края: рукава, плащ, подол, и чем ниже, тем сильнее. На груди и на поясе ткань стоит
  function cloth(e, who, list, u, m, put, t, c, lab) {
    var i, step, k = u * H, got = strands(who, list, t, c), low = new Float32Array(N).fill(9), trunk = new Uint8Array(N), loose = new Float32Array(N), sheet = new Float32Array(N), q = new Float32Array(N), o = new Float32Array(N), l, z, whole, edge, tied, all = 0;
    e.power = new Float32Array(N); put.much = 0.09 * u; put.people.forEach(function (h) { h.from = h.root; });
    list.forEach(function (h) { for (i = 0; i < N; i++) { var x = (i % W + 0.5) / W * A - h.root[0], y = ((i / W | 0) + 0.5) / H - h.root[1]; if (Math.hypot(x, y) > 5 * u) { continue; } var down = (x * h.down[0] + y * h.down[1]) / u, side = Math.abs(x * h.down[1] - y * h.down[0]) / u / h.body[1]; low[i] = Math.min(low[i], down); if (side < 1.15 && down > 0) { trunk[i] = 1; } loose[i] = Math.max(loose[i], smooth(1.4, 2.8, down), smooth(0.95, 1.3, side) * smooth(0.2, 1.6, down)); sheet[i] = Math.max(sheet[i], smooth(1.3, 2, side)); } });
    function out(i) { return who.figure[i] < 0.5 || low[i] > 8 || who.skin[i] > 0.4 || got && got.mask[i] > 0.3; }
    for (i = 0; i < N; i++) { q[i] = out(i) || low[i] < 0 ? 0 : smooth(0.5, 0.85, who.cloth[i]); o[i] = low[i] < 8 && out(i) ? 1 : 0; all += q[i]; }
    if (all < 0.3 * k * k) { return; }                       // ткани не видно
    var sure = q.slice(); for (step = 0; step < 2; step++) {
      l = likely(c, q, o, t, ['grain']); for (i = 0; i < N; i++) { q[i] = out(i) ? 0 : 1 / (1 + Math.exp(-1.5 * (0.9 * Math.min(l[i], 3) + 3 * (who.cloth[i] - 0.4) - 0.25 * Math.max(0, low[i] - 1)))); }
      z = choose(t, q, N * 0.0003); for (i = 0; i < N; i++) { q[i] = Math.max(sure[i], q[i] * z[i]); }
    }
    q = spots(map(z, q, function (a, b) { return a && b > 0.3 ? 1 : 0; }), function (l) {      // отдельное пятно сбоку от тела не одежда: это кот, мешок или подушка
      var on = 0; l.forEach(function (j) { on += trunk[j]; }); return (on > 0.25 * k * k || on > 0.25 * l.length) && l.some(function (j) { return sure[j] > 0.5; }); }); q = each(guided(q, 3, 0.0008), 0.25, 0.65);
    edge = reach(who.figure.map(function (v) { return v < 0.5 ? 1 : 0; })); tied = reach(map(who.figure, q, function (f, v) { return f > 0.5 && v < 0.4 ? 1 : 0; })); whole = broken(q, lab, 0.4 * k);      // край у фона свободен, а у руки или пояса ткань пришита. Плащ вдали от тела полощется весь
    for (i = 0; i < N; i++) { m[i] = low[i] > 8 ? 0 : q[i] * smooth(0.1, 0.4, low[i]); e.power[i] = Math.max(0.8 * sheet[i], smooth(0.6, 0.05, edge[i] / k)) * loose[i] * whole[i] * smooth(0, 0.3, tied[i] / k); }
    visible(m, e.power, put.much, u);
  }
  function visible(m, power, much, u) {                      // ползунок, от которого ничего не меняется, хуже, чем никакого: такое движение убираем. Видно, когда на экране 1920 на 1080 хоть что-то сдвинется на точку с лишним
    var n = 0, i, dots = 0.6 * much * Math.max(1080, 1920 / A); for (i = 0; i < N; i++) { if (m[i] * power[i] * dots > 1.2) { n++; } } if (n < 0.06 * u * u * H * H) { m.fill(0); }
  }

  // Готово: картинка с масками, одна под другой, и рамки областей в долях. Красный: где движется, зелёный: насколько сильно
  window.awFindMasks = function (image, effects, who, depthImg) {      // у движения edge: какой край искать (scene.py, EDGES). who: люди от people.js, { people, maps: картинка в два ряда }
    A = image.naturalWidth / image.naturalHeight; H = Math.round(W / A); N = W * H;
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), i, guide, taken, disc, masks = [], pane = null, flash = null, beam = null, dark = null;
    cv.width = W; cv.height = H; g.drawImage(image, 0, 0, W, H);
    var px = g.getImageData(0, 0, W, H).data, lab = colours(px), t = tree(lab, pieces(lab, 30, 14, 700));
    var c = palette(lab); guide = new Float32Array(N); taken = new Float32Array(N); disc = new Float32Array(N);
    for (i = 0; i < N; i++) { guide[i] = (px[4 * i] * 0.3 + px[4 * i + 1] * 0.59 + px[4 * i + 2] * 0.11) / 255; }
    var depthOut = depthImg ? bakeDepth(depthImg, px) : null;
    var lights = effects.map(function (e) { return e.type === 'light' ? snap(lab, px, e) : null; });
    if (who) {
      var ts = Math.max(32, who.maps.naturalHeight - 2 * H);
      cv.height = 2 * H + ts; g.drawImage(who.maps, 0, 0); var rows = g.getImageData(0, 0, W, 2 * H).data, eyes = g.getImageData(0, 2 * H, W, ts).data; cv.height = H; who = { people: who.people };
      ['figure', 'hair', 'cloth', 'skin'].forEach(function (name, k) { who[name] = new Float32Array(N); for (i = 0; i < N; i++) { who[name][i] = rows[4 * (k > 2 ? N + i : i) + k % 3] / 255; } });
      effects.forEach(function (e, n) { if (alive(e)) { var made = person(e, who, t, c, lab, g, px, guide, disc), empty = !made.mask.some(function (v) { return v > 0.1; }); if (empty && e.type === 'sway' && e.area) { return; } masks[n] = made.mask; lights[n] = made.put; if (empty) { made.put.lost = true; }      // двигать нечего: движение уберёт scene.py. А волосы, которые показал чат, качнём как ветку
       if (e.type === 'gaze' || e.type === 'blink') {
         made.put.tile = ts; e.power = new Float32Array(N); e.tint = new Float32Array(N);
         for (i = 0; i < ts * W; i++) { e.power[i] = eyes[4 * i] / 255; e.tint[i] = eyes[4 * i + 1] / 255; e.power[i + ts * W] = eyes[4 * i + 2] / 255; }
       } } });      // карты глаз едут в G (R, под ним B) и B (G) каналах маски: до 96×96 на тайл
    }
    effects = effects.map(function (e, n) { return Object.assign({}, e, lights[n] || {}); });
    effects.forEach(function (e, n) {
      if (e.type === 'light' && (e.kind === 'moon' || e.kind === 'sun') && e.at) { for (i = 0; i < N; i++) { var far = Math.hypot(((i % W + 0.5) / W - e.at[0]) * A, (i / W | 0) / H - e.at[1]) / (e.size || 0.05); taken[i] = Math.max(taken[i], 1 - smooth(1.02, 1.12, far)); disc[i] = Math.max(disc[i], 1 - smooth(1.7, 2.2, far)); } }
      else if (e.type === 'light' && e.at) { for (i = 0; i < N; i++) { taken[i] = Math.max(taken[i], 1 - smooth(0.015, 0.13, Math.hypot(((i % W + 0.5) / W - e.at[0]) * A, (i / W | 0) / H - e.at[1]) - (e.size || 0.05))); } }      // свет вокруг фонаря остаётся у него, облака его не уносят
      if (e.type === 'rays') {
        masks[n] = shape(g, e, px, guide, t, c, lab, disc);
        if (!e.fan) {                                          // дальний конец луча тает: иначе облака обходили бы его по видимому краю
          var from = e.from || polys(e.area)[0][0], long = function (x, y) { return Math.hypot((x - from[0]) * A, y - from[1]); }, end = Math.max.apply(null, polys(e.area)[0].map(function (p) { return long(p[0], p[1]); }));
          var glow = aura(lab, masks[n]); beam = beam ? map(beam, glow, Math.max) : glow;
          taken = map(taken, glow.map(function (v, i) { return v * (1 - smooth(0.7, 1.25, long((i % W + 0.5) / W, ((i / W | 0) + 0.5) / H) / end)); }), Math.max);
        }
      }
      if (e.type === 'rain' && e.glass) { pane = masks[n] = shape(g, e, px, guide, t, c, lab, disc); }
    });
    effects.forEach(function (e, n) { if (e.type === 'lightning' && !e.fresh) { masks[n] = bolt(g, e, image, effects, taken); flash = flash ? map(flash, masks[n], Math.max) : masks[n]; } });
    effects.forEach(function (e, n) {
      if (masks[n]) { return; }
      var m = shape(g, e, px, guide, t, c, lab, disc), all = 0, seen = 0;
      if (e.type === 'clouds') { m = each(m, 0.15, 0.85); m = map(m, spots(m.map(function (v) { return 1 - v; }), function (list) { return list.length < 0.0008 * N; }), function (a, b) { return b > 0 ? 1 : a; }); }      // светлое облако у светлой скалы: мелкие просветы не застывают
      var whole = m;                                         // где небо, если бы луна и фонарь не светили
      if (e.type === 'clouds' || e.type === 'stars') { m = map(m, taken, function (a, b) { return a * (1 - b); }); }      // луна и луч стоят, облака проходят мимо них
      if (e.type === 'stars' && flash) { m = map(m, flash, function (a, b) { return a * (1 - b); }); }      // молния не звезда: она не мерцает
      if (flash && (e.type === 'clouds' || e.type === 'stars')) { var night = dusk(flash, map(whole, taken, function (a, b) { return a * (1 - b); }), px); dark = dark ? dark.map(function (v, ch) { return map(v, night[ch], Math.min); }) : night; }
      if (pane && e.area) { for (i = 0; i < N; i++) { all += m[i]; seen += m[i] * pane[i]; } if (seen > 0.5 * all) { m = map(m, pane, mul); } }      // это тоже за окном: на раму и мебель не заходит
      if (e.type === 'twinkle') { m = twinkleMap(e, m, px); }
      if (e.type === 'clouds' && !e.still) {
        var free = beam ? map(m, beam, function (a, b) { return a * (1 - b); }) : m;      // небо без луча и молнии: его и несёт ветер
        if (flash) { var by = mean(m, 6), cut = each(mean(flash, 4), 0.02, 0.2); free = map(free, cut, function (a, b) { return a * (1 - b); }); m = m.map(function (v, i) { return Math.max(v, flash[i] * smooth(0.2, 0.5, by[i])); }); }      // тучи идут и там, где была молния
        var sober = dark ? px.map(function (v, i) { return i % 4 > 2 ? v : v * dark[i % 4][i >> 2]; }) : px;
        e.power = skyline(whole, c.grain); var poly = plain(sober, free, c, edges(m)), under = blend(free), near = effects.filter(function (l) { return l.type === 'light' && (l.kind === 'moon' || l.kind === 'sun') && l.at; });
        lights[n] = Object.assign({ calm: poly }, window.awFillSky(dark ? darker(image, dark) : image, edges(m), poly, near, free, e.power, [0, 1, 2].map(function (ch) { return under(sober, ch); }), W, H));
      }
      masks[n] = m;
    });
    // умный inpainting фона за качающимися объектами (sway: ветки, шторы, волосы, одежда) вместо мыльного spread()
    if (window.awInpaint) {
      effects.forEach(function (e, n) {
        if (e.type !== 'sway' || !masks[n] || (lights[n] && lights[n].lost)) { return; }
        var m = masks[n], b = edges(m); if (!b) { return; }
        var hole = new Uint8Array(N), cnt = 0;
        for (i = 0; i < N; i++) { if (m[i] > 0.22) { hole[i] = 1; cnt++; } }
        if (cnt < 30 || cnt > 0.65 * N) { return; }
        var filled = window.awInpaint(px, hole, W, H, 16, b);
        if (filled) { lights[n] = Object.assign(lights[n] || {}, { back: filled.url, bcut: filled.cut }); }
      });
    }
    effects.forEach(function (e) { if (e.type === 'lightning' && !e.fresh) { e.power = dark ? dark[1] : new Float32Array(N).fill(1); e.tint = dark ? dark[2] : e.power; } });      // у молнии зелёный и синий: насколько темнее рядом с ней между вспышками
    cv.height = H * effects.length;
    masks.forEach(function (m, n) { var d = g.createImageData(W, H); for (i = 0; i < N; i++) { d.data[4 * i] = d.data[4 * i + 2] = Math.round(255 * m[i]); d.data[4 * i + 1] = effects[n].power ? Math.round(255 * effects[n].power[i]) : d.data[4 * i]; if (effects[n].tint) { d.data[4 * i + 2] = Math.round(255 * effects[n].tint[i]); } d.data[4 * i + 3] = 255; } g.putImageData(d, 0, H * n); });
    return { masks: cv.toDataURL('image/png'), boxes: masks.map(function (m, n) { return effects[n].area ? edges(m) : null; }), lights: lights, depth: depthOut ? { map: depthOut.map, back: depthOut.back, bcut: depthOut.bcut } : null };
  };
})();
