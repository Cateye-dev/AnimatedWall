/* Animated Wall: что за скалами, крышами и луной. Работает один раз, при сборке обоев, в сами обои не попадает.
   Облака плывут, и из-за скалы выходит кусок неба, которого на картинке нет. Берём для него похожие куски настоящего
   неба с той же картинки и сшиваем так, чтобы швов не было видно. */
(function () {
  'use strict';
  function board(w, h) { var c = document.createElement('canvas'); c.width = w; c.height = h; return c.getContext('2d', { willReadFrequently: true }); }
  // Подгоняет вставленные куски к настоящему небу и друг к другу: ищет поправку v, гладкую внутри. state: 0 ищем, 1 известна, 2 не нужна.
  // X и Y: насколько она должна отличаться от соседа справа и снизу, это только на стыках. Сначала грубо, потом всё мельче
  function settle(v, state, X, Y, w, h) {
    var W = w + 1 >> 1, H = h + 1 >> 1, n = W * H, V = new Float32Array(3 * n), P = new Float32Array(3 * n), Q = new Float32Array(3 * n), S = new Uint8Array(n).fill(2), N = new Uint8Array(n), gaps = [], x, y, i, j, c, t, k, l, sum;
    for (y = 0, i = 0; y < h; y++) { for (x = 0; x < w; x++, i++) {
      j = (y >> 1) * W + (x >> 1);
      if (state[i] === 1) { N[j]++; for (c = 0; c < 3; c++) { V[3 * j + c] += v[3 * i + c]; } } else if (!state[i]) { gaps.push(i); S[j] = 0; }
      for (c = 0; c < 3; c++) {
        if (k = X[3 * i + c]) { if (x & 1) { P[3 * j + c] += k / 2; } else { P[3 * j + c] += k / 4; if (x) { P[3 * j - 3 + c] += k / 4; } } }
        if (k = Y[3 * i + c]) { if (y & 1) { Q[3 * j + c] += k / 2; } else { Q[3 * j + c] += k / 4; if (y) { Q[3 * (j - W) + c] += k / 4; } } }
      }
    } }
    if (!gaps.length) { return; }
    for (j = 0; j < n; j++) { if (N[j]) { S[j] = 1; for (c = 0; c < 3; c++) { V[3 * j + c] /= N[j]; } } }
    if (n > 1) { settle(V, S, P, Q, W, H); }
    for (l = 0; l < gaps.length; l++) {
      i = gaps[l]; x = (i % w) / 2 - 0.25; y = (i / w | 0) / 2 - 0.25; var a = Math.floor(x), b = Math.floor(y), all = 0, r = 0, g = 0, d = 0;
      for (k = 0; k < 4; k++) { var u = a + (k & 1), q = b + (k >> 1), m = (k & 1 ? x - a : 1 - x + a) * (k >> 1 ? y - b : 1 - y + b); j = q * W + u; if (u >= 0 && q >= 0 && u < W && q < H && S[j] < 2) { all += m; r += m * V[3 * j]; g += m * V[3 * j + 1]; d += m * V[3 * j + 2]; } }
      if (all) { v[3 * i] = r / all; v[3 * i + 1] = g / all; v[3 * i + 2] = d / all; }
    }
    for (t = 0; t < (w * h > 60000 ? 4 : 8); t++) { for (l = 0; l < gaps.length; l++) {
      i = gaps[t & 1 ? gaps.length - 1 - l : l]; x = i % w;
      var left = x && state[i - 1] < 2, right = x < w - 1 && state[i + 1] < 2, up = i >= w && state[i - w] < 2, down = i + w < w * h && state[i + w] < 2; k = left + right + up + down;
      if (k) { for (c = 0; c < 3; c++) { j = 3 * i + c; sum = 0; if (left) { sum += v[j - 3] - X[j - 3]; } if (right) { sum += v[j + 3] + X[j]; } if (up) { sum += v[j - 3 * w] - Y[j - 3 * w]; } if (down) { sum += v[j + 3 * w] + Y[j]; } v[j] = sum / k; } }
    } }
  }
  // Облака за скалой или башней: подходящие куски настоящего неба. good: где небо видно
  function hidden(out, good, W, H) {
    var k = Math.max(4, Math.round(W / 96)), w = Math.floor(W / k), h = Math.floor(H / k), half = k >> 1, from = new Int32Array(W * H), x, y, i, j, c, off = [0], side = [0];      // from: номер куска
    var sum, full, real, rough, total, typical, hole = new Int32Array(w * h), holes = [];
    function survey() {                                      // небо клетками: где оно видно целиком, какой в клетке цвет и сколько в ней подробностей
      sum = new Float32Array(w * h); full = new Float32Array(w * h); real = new Float32Array(w * h); rough = new Float32Array(w * h); total = typical = 0;
      var x, y, i, j, n = 0;
      for (y = 0; y < h * k; y++) { for (x = 0; x < w * k; x++) { i = y * W + x; j = (y / k | 0) * w + (x / k | 0);
        if (good[i] || from[i]) { full[j]++; sum[j] += out[4 * i] * 0.3 + out[4 * i + 1] * 0.59 + out[4 * i + 2] * 0.11; }
        if (good[i]) { real[j]++; if (x % k < half && y % k < half) { rough[j] += Math.abs(out[4 * i + 1] - out[4 * (i + half) + 1]) + Math.abs(out[4 * i + 1] - out[4 * (i + half * W) + 1]); } }
      } }
      for (j = 0; j < w * h; j++) { sum[j] /= full[j] || 1; full[j] = full[j] > k * k * 0.97 ? 1 : 0; real[j] = real[j] > k * k * 0.97 ? 1 : 0; total += Math.abs(sum[j]) / (w * h); if (real[j]) { typical += rough[j]; n++; } }
      total += 1e-4; typical = typical / (n || 1) + 1e-4;
    }
    function around(j) { var x = j % w; return [x ? j - 1 : -1, x < w - 1 ? j + 1 : -1, j - w, j + w < w * h ? j + w : -1]; }
    function fill(id, turn, first) {                          // один кусок для одной дыры. Правда, если нашёлся
      var gaps = [], edge = {}, ring, best = null, high = 0, lively = 0, dx, dy, near;
      for (j = 0; j < w * h; j++) { if (hole[j] === id && !full[j]) { gaps.push(j); around(j).forEach(function (n) { if (n >= 0 && full[n]) { edge[n] = 1; } }); } }
      ring = Object.keys(edge).map(Number); ring.forEach(function (j) { lively += rough[j] / ring.length; }); lively = Math.max(lively, 0.35 * typical);
      if (gaps.length < 3 || !ring.length || first && lively <= 0.35 * typical) { return false; }      // вокруг чистое небо: за скалой оно такое же гладкое
      function look(dx, dy, step) {                          // чем больше закрывает кусок, тем лучше, но важны и его вид, и высота над горизонтом
        var cover = 0, miss = 0, met = 0, life = 0, i, j, x, y;
        for (i = 0; i < gaps.length; i += step) { j = gaps[i]; x = j % w + dx; y = (j / w | 0) + dy; if (x >= 0 && x < w && y >= 0 && y < h && real[y * w + x]) { cover += step; life += step * rough[y * w + x]; } }
        if (cover <= high) { return; }
        for (i = 0; i < ring.length; i += step) { j = ring[i]; x = j % w + dx; y = (j / w | 0) + dy; if (x >= 0 && x < w && y >= 0 && y < h && real[y * w + x]) { met++; miss += Math.abs(sum[j] - sum[y * w + x]); } }
        cover *= 1 - 0.6 * (1 - Math.min(1, life / cover / lively)) - 0.25 * Math.min(2, met ? miss / met / total : 2) - 0.7 * Math.abs(dy) / h - 0.05 * Math.abs(dx) / w;      // гладкий кусок среди пёстрых облаков смотрелся бы заплаткой
        if (cover > high) { high = cover; best = [dx, dy]; }
      }
      for (dy = -(h >> 2) * 2; dy <= h >> 1; dy += 2) { for (dx = -(w >> 1) * 2; dx < w; dx += 2) { look(dx, dy, gaps.length > 300 ? 5 : gaps.length > 40 ? 2 : 1); } }
      if (best) { near = best; high = 0; for (dy = -1; dy < 2; dy++) { for (dx = -1; dx < 2; dx++) { look(near[0] + dx, near[1] + dy, 1); } } }
      if (high < Math.max(2, 0.04 * gaps.length)) { return false; }
      dx = best[0] * k; dy = best[1] * k; off[turn] = dy * W + dx; side[turn] = dx;
      gaps.forEach(function (j) {
        for (y = (j / w | 0) * k; y < ((j / w | 0) + 1) * k; y++) { for (x = j % w * k; x < (j % w + 1) * k; x++) {
          i = y * W + x; if (good[i] || from[i] || x + dx < 0 || x + dx >= W || y + dy < 0 || y + dy >= H || !good[i + off[turn]]) { continue; }
          from[i] = turn; for (c = 0; c < 3; c++) { out[4 * i + c] = out[4 * (i + off[turn]) + c]; }
        } }
      });
      return true;
    }
    survey();
    for (y = 0; y < h; y++) {                                // каждая скала и башня сама по себе, даже если внизу они сходятся: рядом с одной облака, рядом с другой чистое небо
      for (x = 0; x < w; x++) {
        if (full[y * w + x]) { continue; }
        for (var end = x, ids = {}, big = 0, n; end < w && !full[y * w + end]; end++) { n = y ? hole[(y - 1) * w + end] : 0; if (n) { ids[n] = 1; } }
        Object.keys(ids).forEach(function (n) { if (!big || holes[n - 1][0] > holes[big - 1][0]) { big = +n; } });
        if (!big) { holes.push([0, holes.length + 1]); big = holes.length; }
        for (i = y * w + x; i < y * w + end; i++) { n = y ? hole[i - w] : 0; if (!n || holes[n - 1][0] < 8) { n = 0; for (c = 1; c < end - x && !n; c++) { [i - c, i + c].forEach(function (q) { var up = y && q >= y * w + x && q < y * w + end ? hole[q - w] : 0; if (!n && up && holes[up - 1][0] >= 8) { n = up; } }); } } hole[i] = n || big; }
        for (i = y * w + x; i < y * w + end; i++) { holes[hole[i] - 1][0]++; }
        x = end;
      }
    }
    holes.sort(function (a, b) { return b[0] - a[0]; }).slice(0, 12).forEach(function (one) { for (var n = 0; n < 8 && fill(one[1], off.length, !n); n++) { survey(); } });
    // что осталось без куска, будет гладким
    var v = new Float32Array(3 * W * H), X = new Float32Array(3 * W * H), Y = new Float32Array(3 * W * H), state = new Uint8Array(W * H).fill(2), met = new Uint8Array(W * H);
    function other(i, n) { var q = i + off[n], x = i % W + side[n]; return n && x >= 0 && x < W && q >= 0 && q < W * H && good[q] ? 4 * q : -1; }      // точка i глазами куска n
    function edge(i, j, to, at) {                            // разница, какой она была в самих кусках
      if (good[i] && good[j] || from[i] === from[j] && !good[i] && !good[j]) { return; }
      var a = good[i] ? 0 : from[i], b = good[j] ? 0 : from[j], p, q, c, n, s;
      if (good[i] || good[j]) {                              // край настоящего неба: здесь поправка известна
        p = good[i] ? i : j; q = good[i] ? j : i; n = other(p, from[q]); if (n < 0 && from[q]) { n = 4 * q; }
        met[p]++; state[p] = 1; for (c = 0; c < 3; c++) { v[3 * p + c] += out[4 * p + c] - (n < 0 ? 0 : out[n + c]); }
        return;
      }
      p = other(j, a); q = other(i, b); n = (p >= 0) + (q >= 0);
      for (c = 0; c < 3; c++) { s = 0; if (p >= 0) { s += out[4 * i + c] - out[p + c]; } if (q >= 0) { s += out[q + c] - out[4 * j + c]; } to[at + c] = (n ? s / n : 0) - out[4 * i + c] + out[4 * j + c]; }
    }
    for (i = 0; i < W * H; i++) { if (!good[i]) { state[i] = 0; if (!from[i]) { out[4 * i] = out[4 * i + 1] = out[4 * i + 2] = 0; } } }
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) { if (x < W - 1) { edge(i, i + 1, X, 3 * i); } if (y < H - 1) { edge(i, i + W, Y, 3 * i); } } }
    for (i = 0; i < W * H; i++) { if (met[i] > 1) { for (c = 0; c < 3; c++) { v[3 * i + c] /= met[i]; } } }
    settle(v, state, X, Y, W, H);
    for (c = 0; c < 3; c++) {                                // темнее и светлее настоящих облаков дорисованные не бывают
      var seen = []; for (i = c; i < W * H; i += 61) { if (good[i]) { seen.push(out[4 * i + c]); } }
      seen.sort(function (a, b) { return a - b; }); var low = seen[seen.length * 0.01 | 0] || 0, top = seen[seen.length * 0.99 | 0] || 0;
      for (i = 0; i < W * H; i++) { if (!good[i]) { j = 4 * i + c; out[j] += v[3 * i + c]; out[j] = out[j] < low ? low + (out[j] - low) / 5 : out[j] > top ? top + (out[j] - top) / 5 : out[j]; } }
    }
  }
  // Небо без скал и луны, картинкой. mask и power: где облака и насколько сильно, glow: сияние вокруг луны, всё полем MW на MH.
  // Облака считаем отдельно от чистого неба, а при луне и солнце в долях яркости неба: уплыв от луны, облако темнеет
  window.awFillSky = function (image, b, poly, near, mask, power, glow, MW, MH) {
    var wide = image.naturalWidth, A = wide / image.naturalHeight, w = Math.min(1920, wide), h = Math.round(w / A), g = board(w, h), small = board(MW, MH), data = small.createImageData(MW, MH);
    var x0 = Math.max(0, Math.floor((b[0] - 0.01) * w)), y0 = Math.max(0, Math.floor((b[1] - 0.01) * h)), W = Math.min(w, Math.ceil((b[2] + 0.01) * w)) - x0, H = Math.min(h, Math.ceil((b[3] + 0.01) * h)) - y0;
    var out = new Float32Array(4 * W * H), good = new Uint8Array(W * H), open = new Uint8Array(W * H), D = Math.max(5, Math.round(W * 0.005)), v = [0, 0, 0], x, y, i, c;
    function read(src) { g.clearRect(0, 0, w, h); g.drawImage(src, 0, 0, w, h); return g.getImageData(x0, y0, W, H).data; }
    function sheet(fields) { for (i = 0; i < MW * MH; i++) { for (c = 0; c < 3; c++) { data.data[4 * i + c] = fields[c][i] * 255 + 0.5; } data.data[4 * i + 3] = 255; } small.putImageData(data, 0, 0); return read(small.canvas); }
    function calm(x, y, light, j) {                          // чистое небо в этой точке: гладкая поверхность, а вокруг луны её сияние
      var u = (x + x0 + 0.5) / w, t = (y + y0 + 0.5) / h, q = (u - (b[0] + b[2]) / 2) / (b[2] - b[0]) * 2, r = (t - (b[1] + b[3]) / 2) / (b[3] - b[1]) * 2, by = 0, k;
      near.forEach(function (l) { by = Math.max(by, Math.exp(-(Math.pow((u - l.at[0]) * A, 2) + Math.pow(t - l.at[1], 2)) / Math.pow(l.size * 3 + 0.08, 2))); });
      for (k = 0; k < 3; k++) { var p = poly[k], s = p[0] + q * (p[1] + q * p[3] + r * p[4]) + r * (p[2] + r * (p[5] + r * p[6])); v[k] = Math.max(0, by > 0.002 ? s + (light[j + k] / 255 - s) * by : s); }
      return near.length ? 1 / (v[0] * 0.3 + v[1] * 0.59 + v[2] * 0.11 + 0.04) : 1;
    }
    var px = read(image), where = sheet([mask, power, mask]), light = sheet(glow);
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) {      // у самой луны небо светится: это сияние остаётся у неё, с облаками не уплывает
      open[i] = where[4 * i] > 215 && where[4 * i + 1] > 90 && !near.some(function (l) { var dx = ((x + x0) / w - l.at[0]) * A, dy = (y + y0) / h - l.at[1], r = l.size * 1.7 + 0.01; return dx * dx + dy * dy < r * r; }) ? 1 : 0;
    } }
    // Отбрасываем торчащие кончики веток/иголок/проводов вокруг объектов (!open): в поясе до 2.6% ширины ищем тёмные/чужеродные выступы
    var maxReach = Math.max(14, Math.round(W * 0.026)), dist = new Int16Array(W * H).fill(-1), q = new Int32Array(W * H), qh = 0, qt = 0;
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) {
      if (!open[i] && ((x > 0 && open[i - 1]) || (x < W - 1 && open[i + 1]) || (y > 0 && open[i - W]) || (y < H - 1 && open[i + W]))) { dist[i] = 0; q[qt++] = i; }
    } }
    while (qh < qt) {
      i = q[qh++]; var d0 = dist[i]; if (d0 >= maxReach) { continue; }
      x = i % W; y = i / W | 0;
      var nbs = [x > 0 ? i - 1 : -1, x < W - 1 ? i + 1 : -1, y > 0 ? i - W : -1, y < H - 1 ? i + W : -1];
      for (c = 0; c < 4; c++) {
        var j = nbs[c];
        if (j >= 0 && open[j] && dist[j] < 0) { dist[j] = d0 + 1; q[qt++] = j; }
      }
    }
    var spike = new Uint8Array(W * H), hasSpike = false;
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) {
      if (!open[i] || dist[i] <= 0) { continue; }
      if (dist[i] <= D) { spike[i] = 1; continue; }
      calm(x, y, light, 4 * i);
      var pr = px[4 * i] / 255, pg = px[4 * i + 1] / 255, pb = px[4 * i + 2] / 255;
      var vLum = 0.3 * v[0] + 0.59 * v[1] + 0.11 * v[2], pLum = 0.3 * pr + 0.59 * pg + 0.11 * pb;
      var cDiff = Math.max(Math.abs(pr - v[0]), Math.abs(pg - v[1]), Math.abs(pb - v[2]));
      // тёмная иголка/ветка на более светлом небе или резкий цветовой выброс у края объекта (например зелёная хвоя или красная игрушка на синем небе)
      if (vLum - pLum > 0.105 || (cDiff > 0.24 && pLum < vLum + 0.04)) { spike[i] = 2; hasSpike = true; }
    } }
    if (hasSpike) {
      var pad = Math.max(5, Math.round(W * 0.004)), sx, sy, ex, ey;
      for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) {
        if (spike[i] !== 2) { continue; }
        ey = Math.min(H - 1, y + pad); ex = Math.min(W - 1, x + pad);
        for (sy = Math.max(0, y - pad); sy <= ey; sy++) { for (sx = Math.max(0, x - pad); sx <= ex; sx++) { if (!spike[sy * W + sx]) { spike[sy * W + sx] = 1; } } }
      } }
    }
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) {      // у самых краёв скал и торчащих иголок небо дорисовываем
      if (!open[i] || spike[i]) { continue; }
      var k = calm(x, y, light, 4 * i); good[i] = 1; for (c = 0; c < 3; c++) { out[4 * i + c] = (px[4 * i + c] / 255 - v[c]) * k; }
    } }
    hidden(out, good, W, H);
    var ready = board(W, H), d = ready.createImageData(W, H);
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) { 
      k = calm(x, y, light, 4 * i); var less = 1; for (c = 0; c < 3; c++) { var by = out[4 * i + c] / k; less = Math.min(less, by > 0 ? (0.98 - v[c]) / by : by < 0 ? v[c] / -by : 1); }      // ярче белого и темнее чёрного картинка не вмещает: облако там слабее, но того же цвета
      less = Math.max(0, less); for (c = 0; c < 3; c++) { d.data[4 * i + c] = good[i] ? px[4 * i + c] : (v[c] + out[4 * i + c] / k * less) * 255 + 0.5; } d.data[4 * i + 3] = 255;
    } }
    ready.putImageData(d, 0, 0);
    return { sky: ready.canvas.toDataURL('image/jpeg', 0.92), cut: [x0 / w, y0 / h, (x0 + W) / w, (y0 + H) / h] };
  };

  // Умный inpainting узкой каймы за краями веток, волос, одежды и разрывов глубины:
  // копирует ближайшие похожие куски известного фона и бесшовно сводит их тем же решателем Пуассона settle().
  // Возвращает { url: dataURL JPEG, cut: [x0, y0, x1, y1] } или null, если дорисовывать нечего.
  window.awInpaint = function (px, hole, W, H, maxBand, box, alien) {      // alien(точка): отсюда цвет не берём, это сам ближний предмет
    var N = W * H, dist = new Int16Array(N).fill(-1), q = new Int32Array(N), qh = 0, qt = 0, i, x, y, c;
    var band = maxBand || 16, x0 = W, y0 = H, x1 = -1, y1 = -1;
    var limX0 = box ? Math.max(0, Math.floor((box[0] - 0.03) * W)) : 0;
    var limY0 = box ? Math.max(0, Math.floor((box[1] - 0.03) * H)) : 0;
    var limX1 = box ? Math.min(W - 1, Math.ceil((box[2] + 0.03) * W)) : W - 1;
    var limY1 = box ? Math.min(H - 1, Math.ceil((box[3] + 0.03) * H)) : H - 1;
    for (y = limY0; y <= limY1; y++) {
      for (x = limX0; x <= limX1; x++) {
        i = y * W + x;
        if (!hole[i] && !(alien && alien(i))) {
          if ((x > 0 && hole[i - 1]) || (x < W - 1 && hole[i + 1]) || (y > 0 && hole[i - W]) || (y < H - 1 && hole[i + W])) {
            dist[i] = 0; q[qt++] = i;
          }
        }
      }
    }
    if (!qt) { return null; }
    var nearSrc = new Int32Array(N).fill(-1);
    for (i = 0; i < qt; i++) { nearSrc[q[i]] = q[i]; }
    while (qh < qt) {
      i = q[qh++]; var d0 = dist[i]; if (d0 >= band) { continue; }
      x = i % W; y = i / W | 0;
      var nb = [x > limX0 ? i - 1 : -1, x < limX1 ? i + 1 : -1, y > limY0 ? i - W : -1, y < limY1 ? i + W : -1];
      for (c = 0; c < 4; c++) {
        var j = nb[c];
        if (j >= 0 && hole[j] && dist[j] < 0) {
          dist[j] = d0 + 1; nearSrc[j] = nearSrc[i]; q[qt++] = j;
          var jx = j % W, jy = j / W | 0;
          if (jx < x0) { x0 = jx; } if (jx > x1) { x1 = jx; } if (jy < y0) { y0 = jy; } if (jy > y1) { y1 = jy; }
        }
      }
    }
    if (x1 < x0) { return null; }
    // расширяем рабочее окно на 6px, чтобы граница Пуассона имела опорные известные пиксели со всех сторон
    var bx0 = Math.max(0, x0 - 6), by0 = Math.max(0, y0 - 6), bx1 = Math.min(W - 1, x1 + 6), by1 = Math.min(H - 1, y1 + 6);
    var bw = bx1 - bx0 + 1, bh = by1 - by0 + 1, bn = bw * bh;
    var out = new Float32Array(3 * bn), state = new Uint8Array(bn).fill(2);
    var v = new Float32Array(3 * bn), X = new Float32Array(3 * bn), Y = new Float32Array(3 * bn);
    var fromId = new Int32Array(bn).fill(-1);
    // копируем со смещением от ближайшей граничной точки (отступаем на 3px вглубь известного фона, чтобы не тянуть размытый край объекта)
    for (y = 0; y < bh; y++) {
      for (x = 0; x < bw; x++) {
        var gx = bx0 + x, gy = by0 + y, gi = gy * W + gx, li = y * bw + x;
        if (!hole[gi]) {
          state[li] = alien && alien(gi) ? 2 : 1;
          for (c = 0; c < 3; c++) { out[3 * li + c] = px[4 * gi + c] / 255; }
        } else if (dist[gi] > 0) {
          state[li] = 0;
          var src = nearSrc[gi], sx = src % W, sy = src / W | 0;
          var dx = sx - gx, dy = sy - gy, dl = Math.hypot(dx, dy) || 1;
          // шаг внутрь известного фона вдоль вектора от дыры к фону (текстура фона продолжается вглубь дыры зеркально-направленно)
          var step = Math.min(band, dist[gi] + 2);
          var tx = Math.min(W - 1, Math.max(0, Math.round(sx + (dx / dl) * step)));
          var ty = Math.min(H - 1, Math.max(0, Math.round(sy + (dy / dl) * step)));
          var ti = ty * W + tx;
          if (hole[ti]) { ti = src; }
          fromId[li] = ti;
          for (c = 0; c < 3; c++) { out[3 * li + c] = px[4 * ti + c] / 255; }
        }
      }
    }
    // Пуассон-сведение поправки v: граница известного фона v=0 (state=1), внутри дыры гладкое слияние градиентов перенесённой текстуры
    for (y = 0; y < bh; y++) {
      for (x = 0; x < bw; x++) {
        var li = y * bw + x;
        if (state[li] === 2) { continue; }
        if (x < bw - 1 && state[li + 1] < 2) {
          var same = state[li] === 0 && state[li + 1] === 0;
          for (c = 0; c < 3; c++) { X[3 * li + c] = same ? (out[3 * li + c] - out[3 * (li + 1) + c]) * 0.65 : 0; }
        }
        if (y < bh - 1 && state[li + bw] < 2) {
          var sameY = state[li] === 0 && state[li + bw] === 0;
          for (c = 0; c < 3; c++) { Y[3 * li + c] = sameY ? (out[3 * li + c] - out[3 * (li + bw) + c]) * 0.65 : 0; }
        }
        if (state[li] === 1) {
          for (c = 0; c < 3; c++) { v[3 * li + c] = out[3 * li + c]; }
        }
      }
    }
    settle(v, state, X, Y, bw, bh);
    var ready = board(bw, bh), d = ready.createImageData(bw, bh);
    for (i = 0; i < bn; i++) {
      for (c = 0; c < 3; c++) {
        var val = state[i] === 0 ? v[3 * i + c] : state[i] === 1 ? out[3 * i + c] : px[4 * ((by0 + (i / bw | 0)) * W + bx0 + (i % bw)) + c] / 255;
        d.data[4 * i + c] = Math.min(255, Math.max(0, Math.round(val * 255)));
      }
      d.data[4 * i + 3] = 255;
    }
    ready.putImageData(d, 0, 0);
    return { url: ready.canvas.toDataURL('image/jpeg', 0.86), cut: [bx0 / W, by0 / H, (bx1 + 1) / W, (by1 + 1) / H] };
  };
})();
