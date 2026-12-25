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
    var out = new Float32Array(4 * W * H), good = new Uint8Array(W * H), open = new Uint8Array(W * H), D = 4, v = [0, 0, 0], x, y, i, c;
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
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i++) {      // у самых краёв скал цвет смешан с камнем: там небо тоже дорисовываем
      if (!(open[i] && (x < D || open[i - D]) && (x >= W - D || open[i + D]) && (y < D || open[i - D * W]) && (y >= H - D || open[i + D * W]))) { continue; }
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
})();
