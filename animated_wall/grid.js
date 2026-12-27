/* Animated Wall: общее для страниц, которые разбирают картинку (look.js, people.js, masks.js). Картинка здесь поле чисел w на h. */
(function () {
  'use strict';
  window.awMean = function (src, w, h, r, down) {            // среднее по прямоугольнику: бегущая сумма по строкам и столбцам
    var tmp = new Float32Array(w * h), out = new Float32Array(w * h), x, y, sum, n;
    for (y = 0; y < h; y++) { sum = 0; n = 0;
      for (x = -r; x < w; x++) { if (x + r < w) { sum += src[y * w + x + r]; n++; } if (x - r > 0) { sum -= src[y * w + x - r - 1]; n--; } if (x >= 0) { tmp[y * w + x] = sum / n; } } }
    r = down === undefined ? r : down;
    for (x = 0; x < w; x++) { sum = 0; n = 0;
      for (y = -r; y < h; y++) { if (y + r < h) { sum += tmp[(y + r) * w + x]; n++; } if (y - r > 0) { sum -= tmp[(y - r - 1) * w + x]; n--; } if (y >= 0) { out[y * w + x] = sum / n; } } }
    return out;
  };
  window.awPieces = function (m, w, h) {                     // связные пятна, где m не ноль: [{ list, x0, y0, x1, y1 }]
    var seen = new Uint8Array(w * h), out = [], i, j, x, y, s, st;
    for (i = 0; i < w * h; i++) {
      if (seen[i] || !m[i]) { continue; }
      s = { list: [], x0: w, y0: h, x1: 0, y1: 0 }; st = [i]; seen[i] = 1;
      while (st.length) { j = st.pop(); x = j % w; y = j / w | 0; s.list.push(j); s.x0 = Math.min(s.x0, x); s.x1 = Math.max(s.x1, x); s.y0 = Math.min(s.y0, y); s.y1 = Math.max(s.y1, y);
        if (x && m[j - 1] && !seen[j - 1]) { seen[j - 1] = 1; st.push(j - 1); } if (x < w - 1 && m[j + 1] && !seen[j + 1]) { seen[j + 1] = 1; st.push(j + 1); }
        if (y && m[j - w] && !seen[j - w]) { seen[j - w] = 1; st.push(j - w); } if (y < h - 1 && m[j + w] && !seen[j + w]) { seen[j + w] = 1; st.push(j + w); } }
      out.push(s);
    }
    return out;
  };
})();
