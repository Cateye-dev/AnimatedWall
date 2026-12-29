/* Animated Wall: люди и животные на картинке. Где фигура, уже знает look.js. Здесь поэтапно грузятся лёгкие сети:
   parts.onnx (волосы/глаза/кожа/одежда), points.onnx (28 точек аниме-лица), face.onnx + iris.onnx (MediaPipe: 478 точек лица,
   точные веки, радужка и губы), pose.onnx (RTMPose-s: 17 точек скелета человека), animal.onnx (RTMPose-m AP-10K: 17 точек животного). */
(function () {
  'use strict';
  var SIDE = 512, SURE = 0.55, MOST = 3, HAIR = 1, EYE = 2, FACE = 4, SKIN = 5, CLOTH = 6, W = 640, H, N, A, PW, PH, pic, parts, points, face, iris, pose, animal, ran;
  var PAIRS = [[0, 4], [1, 3], [5, 10], [6, 9], [7, 8], [11, 19], [12, 18], [13, 17], [14, 22], [15, 21], [16, 20], [24, 26]];      // какая точка чем становится в зеркале
  var MP_TO_28 = [234, 172, 152, 397, 454, 70, 105, 107, 336, 334, 300, 246, 159, 157, 163, 145, 154, 398, 386, 466, 381, 374, 390, 1, 61, 0, 291, 17];
  var MP_EYES = [
    { up: [33, 246, 161, 160, 159, 158, 157, 173, 133], low: [33, 7, 163, 144, 145, 153, 154, 155, 133], iris: [468, 469, 470, 471, 472], brow: [[70, 46], [105, 52], [107, 55]] },
    { up: [362, 398, 384, 385, 386, 387, 388, 466, 263], low: [362, 382, 381, 380, 374, 373, 390, 249, 263], iris: [473, 474, 475, 476, 477], brow: [[336, 285], [334, 282], [300, 276]] }
  ];

  // ---- сети ----
  function crop(x, y, side, n, mirror) {                     // квадрат картинки, n на n точек. За её краем серое
    var cv = document.createElement('canvas'), g; cv.width = cv.height = n; g = cv.getContext('2d', { willReadFrequently: true });
    g.fillStyle = '#6E6E6E'; g.fillRect(0, 0, n, n); g.imageSmoothingQuality = 'high'; if (mirror) { g.translate(n, 0); g.scale(-1, 1); }
    g.scale(n / side, n / side); g.translate(-x, -y); g.drawImage(pic, 0, 0); return g.getImageData(0, 0, n, n).data;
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
  function trust(q) {                                        // уверенность по лицу: если густая чёлка закрыла брови и верх век, но низ лица и часть глаз видны чётко, лицо всё равно засчитываем
    var c = q.map(function (p) { return p[2]; }).sort(function (a, b) { return a - b; }), base = (c[9] + c[10]) / 2;
    var low = [0, 1, 2, 3, 4, 14, 15, 16, 20, 21, 22, 23, 24, 25, 26, 27].map(function (i) { return q[i][2]; }).sort(function (a, b) { return a - b; });
    var eyes = [11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22].map(function (i) { return q[i][2]; }).sort(function (a, b) { return b - a; });
    return Math.max(base, low[3] > 0.58 && eyes[2] > 0.48 ? Math.min(0.75, low[5]) : 0);
  }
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
  async function runPose(x0, y0, bw, bh) {                   // RTMPose-s: 17 точек скелета COCO [x, y, уверенность] в точках картинки
    if (!pose || bw < 8 || bh < 8) { return null; }
    var cx = x0 + bw / 2, cy = y0 + bh / 2, sw = bw * 1.25, sh = bh * 1.25;
    if (sw / sh > 192 / 256) { sh = sw * 256 / 192; } else { sw = sh * 192 / 256; }
    var bx0 = cx - sw / 2, by0 = cy - sh / 2, cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true });
    cv.width = 192; cv.height = 256; g.fillStyle = '#6E6E6E'; g.fillRect(0, 0, 192, 256); g.imageSmoothingQuality = 'high';
    g.scale(192 / sw, 256 / sh); g.translate(-bx0, -by0); g.drawImage(pic, 0, 0);
    var d = g.getImageData(0, 0, 192, 256).data, n = 192 * 256, t = new Float32Array(3 * n), i, k;
    for (i = 0; i < n; i++) { t[i] = (d[4 * i] - 123.675) / 58.395; t[n + i] = (d[4 * i + 1] - 116.28) / 57.12; t[2 * n + i] = (d[4 * i + 2] - 103.53) / 57.375; }
    ran.pose++; var res = await pose.run({ input: new ort.Tensor('float32', t, [1, 3, 256, 192]) }), sx = res.simcc_x.data, sy = res.simcc_y.data, out = [];
    for (k = 0; k < 17; k++) {
      var bx = -1e9, ix = 0, by = -1e9, iy = 0, ox = k * 384, oy = k * 512;
      for (i = 0; i < 384; i++) { if (sx[ox + i] > bx) { bx = sx[ox + i]; ix = i; } }
      for (i = 0; i < 512; i++) { if (sy[oy + i] > by) { by = sy[oy + i]; iy = i; } }
      var wSum = 0, xSum = 0, ySum = 0, j;
      for (j = Math.max(0, ix - 1); j <= Math.min(383, ix + 1); j++) { var wx = Math.max(0, sx[ox + j]); wSum += wx; xSum += wx * j; }
      var fx = wSum > 0 ? xSum / wSum : ix; wSum = 0;
      for (j = Math.max(0, iy - 1); j <= Math.min(511, iy + 1); j++) { var wy = Math.max(0, sy[oy + j]); wSum += wy; ySum += wy * j; }
      var fy = wSum > 0 ? ySum / wSum : iy;
      out.push([bx0 + (fx / 2) * sw / 192, by0 + (fy / 2) * sh / 256, Math.min(bx, by)]);
    }
    return out;
  }
  async function runAnimal(x0, y0, bw, bh) {                 // RTMPose-m AP-10K: 17 точек скелета животного [x, y, уверенность] в точках картинки
    if (!animal || bw < 12 || bh < 12) { return null; }
    var cx = x0 + bw / 2, cy = y0 + bh / 2, side = Math.max(bw, bh) * 1.25;
    var bx0 = cx - side / 2, by0 = cy - side / 2, cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true });
    cv.width = cv.height = 256; g.fillStyle = '#6E6E6E'; g.fillRect(0, 0, 256, 256); g.imageSmoothingQuality = 'high';
    g.scale(256 / side, 256 / side); g.translate(-bx0, -by0); g.drawImage(pic, 0, 0);
    var d = g.getImageData(0, 0, 256, 256).data, n = 256 * 256, t = new Float32Array(3 * n), i, k;
    for (i = 0; i < n; i++) { t[i] = (d[4 * i] - 123.675) / 58.395; t[n + i] = (d[4 * i + 1] - 116.28) / 57.12; t[2 * n + i] = (d[4 * i + 2] - 103.53) / 57.375; }
    ran.animal++; var res = await animal.run({ input: new ort.Tensor('float32', t, [1, 3, 256, 256]) }), sx = res.simcc_x.data, sy = res.simcc_y.data, out = [];
    for (k = 0; k < 17; k++) {
      var bx = -1e9, ix = 0, by = -1e9, iy = 0, ox = k * 512, oy = k * 512;
      for (i = 0; i < 512; i++) { if (sx[ox + i] > bx) { bx = sx[ox + i]; ix = i; } if (sy[oy + i] > by) { by = sy[oy + i]; iy = i; } }
      var wSum = 0, xSum = 0, ySum = 0, j;
      for (j = Math.max(0, ix - 1); j <= Math.min(511, ix + 1); j++) { var wx = Math.max(0, sx[ox + j]); wSum += wx; xSum += wx * j; }
      var fx = wSum > 0 ? xSum / wSum : ix; wSum = 0;
      for (j = Math.max(0, iy - 1); j <= Math.min(511, iy + 1); j++) { var wy = Math.max(0, sy[oy + j]); wSum += wy; ySum += wy * j; }
      var fy = wSum > 0 ? ySum / wSum : iy;
      out.push([bx0 + (fx / 2) * side / 256, by0 + (fy / 2) * side / 256, Math.min(bx, by)]);
    }
    return out;
  }
  async function runFace(cx, cy, side, ang) {                // MediaPipe Face Landmarker на выровненном по наклону (-ang) кропе 256×256
    if (!face || side < 16) { return null; }
    ang = ang || 0;
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), ca = Math.cos(ang), sa = Math.sin(ang);
    cv.width = cv.height = 256; g.fillStyle = '#6E6E6E'; g.fillRect(0, 0, 256, 256); g.imageSmoothingQuality = 'high';
    g.translate(128, 128); g.rotate(-ang); g.scale(256 / side, 256 / side); g.translate(-cx, -cy); g.drawImage(pic, 0, 0);
    var d = g.getImageData(0, 0, 256, 256).data, n = 256 * 256, t = new Float32Array(3 * n), i, k;
    for (i = 0; i < n; i++) { t[3 * i] = d[4 * i] / 255; t[3 * i + 1] = d[4 * i + 1] / 255; t[3 * i + 2] = d[4 * i + 2] / 255; }
    ran.face++; var res = await face.run({ input_12: new ort.Tensor('float32', t, [1, 256, 256, 3]) }), raw = res.Identity.data, sc = res.Identity_1.data[0], pts = [];
    for (k = 0; k < 478; k++) { var u = (raw[3 * k] - 128) * side / 256, v = (raw[3 * k + 1] - 128) * side / 256; pts.push([cx + ca * u - sa * v, cy + sa * u + ca * v]); }
    return { pts: pts, score: sc };
  }
  function mpEyeSpan(pts) { return Math.hypot(pts[263][0] - pts[33][0], pts[263][1] - pts[33][1]); }
  async function refineFace(cx, cy, side, ang) {             // два прохода с выравниванием наклона головы (как в пайплайне MediaPipe)
    ang = ang || 0;
    var r = await runFace(cx, cy, side, ang);
    if ((!r || r.score < 0.8) && Math.abs(ang) > 0.08) { var r0 = await runFace(cx, cy, side, 0); if (r0 && (!r || r0.score > r.score)) { r = r0; } }
    if (!r || r.score < 0.8) { return null; }
    var ang2 = Math.atan2(r.pts[263][1] - r.pts[33][1], r.pts[263][0] - r.pts[33][0]), ca = Math.cos(ang2), sa = Math.sin(ang2);
    var minU = 1e9, maxU = -1e9, minV = 1e9, maxV = -1e9, k;
    for (k = 0; k < 468; k++) {
      var dx = r.pts[k][0] - cx, dy = r.pts[k][1] - cy, u = ca * dx + sa * dy, v = -sa * dx + ca * dy;
      minU = Math.min(minU, u); maxU = Math.max(maxU, u); minV = Math.min(minV, v); maxV = Math.max(maxV, v);
    }
    var ed = mpEyeSpan(r.pts), bw = maxU - minU, bh = maxV - minV, ns = Math.max(bw, bh, ed * 2.05) * 1.28;
    if (ns < 24 || ed < 8) { return null; }
    var cu = (minU + maxU) / 2, cv2 = (minV + maxV) / 2;
    var r2 = await runFace(cx + ca * cu - sa * cv2, cy + sa * cu + ca * cv2, ns, ang2);
    return r2 && r2.score > r.score - 2.5 ? r2 : r;
  }
  function eyeContrast(pts) {                                // защита от ложных срабатываний на затылке: в настоящих глазах есть контраст белок/радужка/ресницы
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), best = 0;
    cv.width = cv.height = 32;
    [[33, 133, 159, 145], [362, 263, 386, 374]].forEach(function (idx) {
      var x0 = Math.min(pts[idx[0]][0], pts[idx[1]][0]), x1 = Math.max(pts[idx[0]][0], pts[idx[1]][0]), ew = x1 - x0;
      var cy = (pts[idx[2]][1] + pts[idx[3]][1]) / 2, eh = Math.max(ew * 0.45, Math.abs(pts[idx[3]][1] - pts[idx[2]][1]) * 1.6);
      if (ew < 6 || x1 < 4 || x0 > PW - 4 || cy + eh < 4 || cy - eh > PH - 4) { return; }
      g.fillStyle = '#808080'; g.fillRect(0, 0, 32, 32); g.save(); g.scale(32 / ew, 32 / (2 * eh)); g.translate(-x0, -(cy - eh)); g.drawImage(pic, 0, 0); g.restore();
      var d = g.getImageData(0, 0, 32, 32).data, lum = [];
      for (var i = 0; i < 1024; i++) { lum.push(0.3 * d[4 * i] + 0.59 * d[4 * i + 1] + 0.11 * d[4 * i + 2]); }
      lum.sort(function (a, b) { return a - b; }); best = Math.max(best, lum[940] - lum[80]);
    });
    return best;
  }
  function mpTo28(pts) {                                     // переводим 478 точек MediaPipe в 28-точечный формат для head() и совместимости
    return MP_TO_28.map(function (idx) {
      var p = pts[idx], inside = p[0] >= -0.05 * PW && p[0] <= 1.05 * PW && p[1] >= -0.05 * PH && p[1] <= 1.05 * PH;
      return [p[0], p[1], inside ? 0.85 : 0.45];
    });
  }
  function mpAgreePoints(pts, q) {                           // проверяем, что face.onnx нашёл те же самые глаза, что и points.onnx
    var lMP = [(pts[33][0] + pts[133][0]) / 2, (pts[159][1] + pts[145][1]) / 2], rMP = [(pts[362][0] + pts[263][0]) / 2, (pts[386][1] + pts[374][1]) / 2];
    var lPT = middle(q, 11, 17), rPT = middle(q, 17, 23), span = Math.max(12, Math.hypot(rPT[0] - lPT[0], rPT[1] - lPT[1]));
    return Math.hypot(lMP[0] - lPT[0], lMP[1] - lPT[1]) < 0.42 * span && Math.hypot(rMP[0] - rPT[0], rMP[1] - rPT[1]) < 0.42 * span;
  }
  async function runIris(h, cx, cy, ew, isRight) {           // MediaPipe Iris: 16 точек века + 5 точек радужки на выровненном кропе 64×64
    if (!iris || ew < 0.04) { return null; }
    var side = ew * 2.3, k = side * h.size * PH / 64, cs = Math.cos(h.turn), sn = Math.sin(h.turn);
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }); cv.width = cv.height = 64;
    g.fillStyle = '#6E6E6E'; g.fillRect(0, 0, 64, 64); g.imageSmoothingQuality = 'high';
    g.translate(32, 32); if (isRight) { g.scale(-1, 1); } g.rotate(-h.turn); g.scale(1 / k, 1 / k);
    g.drawImage(pic, -(h.at[0] + (cs * cx - sn * cy) * h.size) * PH, -(h.at[1] + (sn * cx + cs * cy) * h.size) * PH);
    var d = g.getImageData(0, 0, 64, 64).data, n = 4096, t = new Float32Array(3 * n), i;
    for (i = 0; i < n; i++) { t[i] = d[4 * i] / 255; t[n + i] = d[4 * i + 1] / 255; t[2 * n + i] = d[4 * i + 2] / 255; }
    ran.iris++; var res = await iris.run({ input_1: new ort.Tensor('float32', t, [1, 3, 64, 64]) });
    var rawC = res.output_eyes_contours_and_brows.data, rawI = res.output_iris.data;
    function pt(arr, idx) { var x = arr[3 * idx], y = arr[3 * idx + 1]; if (isRight) { x = 64 - x; } return [cx + (x / 64 - 0.5) * side, cy + (y / 64 - 0.5) * side]; }
    var c0 = pt(rawC, 0), c8 = pt(rawC, 8), low = [], up = [];
    for (i = 1; i <= 7; i++) { low.push(pt(rawC, i)); }
    for (i = 9; i <= 15; i++) { up.push(pt(rawC, i)); }
    if (c0[0] > c8[0]) { var tmp = c0; c0 = c8; c8 = tmp; low.reverse(); up.reverse(); }
    var ic = pt(rawI, 0), rSum = 0; for (i = 1; i <= 4; i++) { var rp = pt(rawI, i); rSum += Math.hypot(rp[0] - ic[0], rp[1] - ic[1]); }
    return { x0: c0[0], y0: c0[1], x1: c8[0], y1: c8[1], up: up, low: low, iris: [ic[0], ic[1], rSum / 4] };
  }
  function fitArcPts(pts, x0, y0, x1, y1, way) {             // параметрическая подгонка асимметричной дуги [h, p, alpha] к точкам MediaPipe
    var w = x1 - x0, best = null, maxH = 0;
    function line(x) { return y0 + (y1 - y0) * (x - x0) / w; }
    pts.forEach(function (p) { maxH = Math.max(maxH, way * (line(p[0]) - p[1])); });
    maxH = Math.max(maxH, 0.04 * w);
    var alphas = [0.60, 0.70, 0.80, 0.90, 1.0, 1.12, 1.26, 1.42, 1.62];
    for (var ai = 0; ai < alphas.length; ai++) {
      var al = alphas[ai];
      for (var a = 0.88; a <= 1.14; a += 0.04) { for (var b = 0.42; b <= 0.92; b += 0.06) {
        var err = 0.008 * maxH * Math.abs(Math.log(al)) * pts.length;
        pts.forEach(function (p) {
          var s = near((p[0] - x0) / w, 0.02, 0.98), u = Math.pow(s, al), cand = line(p[0]) - way * maxH * a * Math.pow(Math.max(0, 4 * u * (1 - u)), b);
          err += Math.abs(cand - p[1]);
        });
        if (!best || err < best[3]) { best = [maxH * a, b, al, err]; }
      } }
    }
    return best ? [best[0], best[1], best[2]] : [maxH, 0.65, 1.0];
  }
  async function mpEye(h, mpPts, isRight) {                  // глаз по MediaPipe Face (+ уточнение MediaPipe Iris без прогиба верхнего века вниз)
    var spec = MP_EYES[isRight ? 1 : 0], c = Math.cos(h.turn), n = Math.sin(h.turn);
    function toLoc(p) { var x = p[0] / PH - h.at[0], y = p[1] / PH - h.at[1]; return [(c * x + n * y) / h.size, (c * y - n * x) / h.size]; }
    var up = spec.up.map(function (i) { return toLoc(mpPts[i]); }), low = spec.low.map(function (i) { return toLoc(mpPts[i]); });
    var x0 = up[0][0], y0 = up[0][1], x1 = up[8][0], y1 = up[8][1], w = x1 - x0;
    if (w < 0.05) { return null; }
    var ic = toLoc(mpPts[spec.iris[0]]), rFace = 0, k;
    for (k = 1; k <= 4; k++) { var rp = toLoc(mpPts[spec.iris[k]]); rFace += Math.hypot(rp[0] - ic[0], rp[1] - ic[1]) / 4; }
    var mpIris = [ic[0], ic[1], rFace], upPts = up.slice(1, 8), lowPts = low.slice(1, 8);
    function archH(pts, way) { var m = 0; pts.forEach(function (p) { var l = y0 + (y1 - y0) * (p[0] - x0) / w; m = Math.max(m, way * (l - p[1])); }); return m; }
    var fUpH = archH(upPts, 1), fLowH = archH(lowPts, -1);
    // уточняем радужку и (если не занижает дугу) контур век через MediaPipe Iris 64×64
    var ir = await runIris(h, (x0 + x1) / 2, (y0 + y1) / 2, w, isRight);
    if (ir && Math.hypot((ir.x0 + ir.x1) / 2 - (x0 + x1) / 2, (ir.y0 + ir.y1) / 2 - (y0 + y1) / 2) < 0.25 * w && ir.x1 - ir.x0 > 0.6 * w && ir.x1 - ir.x0 < 1.5 * w) {
      x0 = 0.72 * x0 + 0.28 * ir.x0; y0 = 0.72 * y0 + 0.28 * ir.y0; x1 = 0.72 * x1 + 0.28 * ir.x1; y1 = 0.72 * y1 + 0.28 * ir.y1; w = x1 - x0;
      if (archH(ir.up, 1) >= 0.88 * fUpH) { upPts = upPts.concat(upPts, ir.up); }
      if (archH(ir.low, -1) >= 0.85 * fLowH) { lowPts = lowPts.concat(lowPts, ir.low); }
      if (Math.hypot(ir.iris[0] - ic[0], ir.iris[1] - ic[1]) < 0.30 * w && ir.iris[2] > 0.12 * w && ir.iris[2] < 0.46 * w) {
        mpIris = [0.45 * ic[0] + 0.55 * ir.iris[0], 0.45 * ic[1] + 0.55 * ir.iris[1], Math.max(0.75 * rFace + 0.25 * ir.iris[2], ir.iris[2])];
      }
    }
    var fu = fitArcPts(upPts, x0, y0, x1, y1, 1), fd = fitArcPts(lowPts, x0, y0, x1, y1, -1);
    if (fu[0] + fd[0] < 0.14 * w || fu[0] + fd[0] > 2.2 * w) { return null; }
    var br = spec.brow.map(function (pair) { var a = toLoc(mpPts[pair[0]]), b = toLoc(mpPts[pair[1]]); return [0.5 * (a[0] + b[0]), Math.max(a[1], b[1]), 0.85]; }).sort(function (a, b) { return a[0] - b[0]; });
    return { x0: x0, y0: y0, x1: x1, y1: y1, up: fu[0], down: fd[0], pu: fu[1], pd: fd[1], au: fu[2], ad: fd[2], brow: Math.max(br[0][1], br[1][1], br[2][1]), brows: br, sure: 0.9, occluded: false, mpIris: mpIris, fromMP: true };
  }
  function fuseEye(ePT, eMP, mpScore) {                      // MediaPipe главный для полуреализма/фото/артов; points.onnx расширяет только настоящие крупные 2D-аниме глаза
    if (!ePT) { return eMP; }
    if (!eMP) { return ePT; }
    var cxP = (ePT.x0 + ePT.x1) / 2, wP = ePT.x1 - ePT.x0, hP = ePT.up + ePT.down, topP = (ePT.y0 + ePT.y1) / 2 - ePT.up, midP = (ePT.y0 + ePT.y1 + ePT.down - ePT.up) / 2;
    var cxM = (eMP.x0 + eMP.x1) / 2, wM = eMP.x1 - eMP.x0, hM = eMP.up + eMP.down, topM = (eMP.y0 + eMP.y1) / 2 - eMP.up, midM = (eMP.y0 + eMP.y1 + eMP.down - eMP.up) / 2;
    var close = Math.hypot(cxP - cxM, midP - midM) < 0.32 * Math.max(wP, wM);
    if (!close) { return mpScore > 3.0 ? eMP : ePT; }
    // points.onnx на полуреализме часто опускает верхнее веко в зрачок (topP > topM) и уводит нижнее на щеку —
    // доверяем points.onnx только когда глаз явно крупный 2D-аниме (и шире, и выше MediaPipe, и верхнее веко не съехало вниз)
    if (ePT.sure > 0.70 && !ePT.occluded && topP <= topM + 0.14 * hM && wP > 1.28 * wM && hP > 1.20 * hM) {
      ePT.x0 = Math.min(ePT.x0, eMP.x0); ePT.x1 = Math.max(ePT.x1, eMP.x1);
      ePT.up = Math.max(ePT.up, eMP.up); ePT.down = Math.max(ePT.down, eMP.down);
      ePT.au = ePT.au || 1; ePT.ad = ePT.ad || 1;
      ePT.mpIris = eMP.mpIris; return ePT;
    }
    return mpScore > 3.0 ? eMP : ePT;
  }

  // ---- пятна ----
  function thick(m, w, h, r) {                               // расширить на r точек; r меньше нуля: сузить
    var o = m, t, i, j, k, on = r > 0 ? 1 : 0; for (k = 0; k < Math.abs(r); k++) {
      t = o.slice(); for (i = 0; i < w * h; i++) { if (t[i] === on) { continue; } j = i % w; if (j && t[i - 1] === on || j < w - 1 && t[i + 1] === on || i >= w && t[i - w] === on || i < w * (h - 1) && t[i + w] === on) { if (o === m) { o = m.slice(); } o[i] = on; } } }
    return o;
  }
  function blobs(m, w, h) { return awPieces(m, w, h).sort(function (a, b) { return b.list.length - a.list.length; }); }      // от большого к маленькому
  function mean(src, r) { return awMean(awMean(src, W, H, r), W, H, r); }      // дважды подряд: мягкий край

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
  function eye(z, k, h, facePaint) {                         // просвет глаза по точкам: уголки, насколько вверх и вниз от линии между ними и насколько дуга полная. k: первая из шести точек
    var a = z[k], t = z[k + 1], b = z[k + 2], c = z[k + 3], d = z[k + 4], e = z[k + 5], x0 = Math.min(a[0], c[0]), x1 = Math.max(b[0], e[0]), w = x1 - x0, y0 = (a[1] + c[1]) / 2, y1 = (b[1] + e[1]) / 2;
    var cs = [a, t, b, c, d, e].map(function (p) { return p[2]; }).sort(function (p, q) { return p - q; }), sure = cs[2], top2 = (cs[4] + cs[5]) / 2, occluded = false;
    x0 -= 0.07 * w; x1 += 0.07 * w; w = x1 - x0; function line(x) { return y0 + (y1 - y0) * (x - x0) / (x1 - x0); }
    var up = Math.max(line(t[0]) - t[1], 0), down = Math.max(d[1] - line(d[0]), 0);
    if (w < 0.05 || up + down > 2.2 * w) { return null; }
    if (sure < 0.4) {                                        // верх глаза может быть под чёлкой: спасаем, если часть точек уверена и первая сеть видит там глаз
      if (sure < 0.16 || top2 < 0.46 || !facePaint || !h) { return null; }
      var c0 = Math.cos(h.turn), s0 = Math.sin(h.turn), ey = 0, ha = 0, ix, iy;
      for (iy = -2; iy <= 2; iy++) { for (ix = 1; ix <= 5; ix++) {
        var gx = x0 + w * ix / 6, gy = line(gx) + iy * 0.12 * w;
        var ox = (h.at[0] + (c0 * gx - s0 * gy) * h.size) * PH, oy = (h.at[1] + (s0 * gx + c0 * gy) * h.size) * PH;
        var u = (ox - facePaint.x) / facePaint.side * SIDE | 0, v = (oy - facePaint.y) / facePaint.side * SIDE | 0;
        if (u >= 0 && v >= 0 && u < SIDE && v < SIDE) {
          if (facePaint.p[EYE * SIDE * SIDE + v * SIDE + u] > 0.35) { ey++; }
          if (facePaint.p[HAIR * SIDE * SIDE + v * SIDE + u] > 0.4) { ha++; }
        }
      } }
      if (ey < 2 || ha < 1) { return null; }
      occluded = true;
    }
    if (!occluded && up + down < 0.2 * w) { return null; }   // закрыт, прищурен или его не видно
    function full(p, r, way, most) {                         // степень, при которой дуга проходит и через крайние точки. 1: острые уголки, 0.45: почти круг
      return near([p, r].reduce(function (sum, q) { var s = (q[0] - x0) / (x1 - x0), h = near(way * (line(q[0]) - q[1]) / (most || 1), 0.05, 0.95); return sum + Math.log(h) / Math.log(near(4 * s * (1 - s), 0.05, 0.95)) / 2; }, 0), 0.42, 0.92);
    }
    var br = [z[k < 14 ? 5 : 8], z[k < 14 ? 6 : 9], z[k < 14 ? 7 : 10]].sort(function (p, q) { return p[0] - q[0]; });
    return { x0: x0, y0: y0, x1: x1, y1: y1, up: Math.max(up, 0.06 * w), down: Math.max(down, 0.04 * w), pu: full(a, b, 1, up), pd: full(c, e, -1, down), brow: Math.max(br[0][1], br[1][1], br[2][1]), brows: br, sure: sure, occluded: occluded };
  }
  // Точки точные, но не до волоска. Дальше глаз уточняет сам рисунок: где кончается белок, какой толщины ресницы, где бровь,
  // нет ли поверх глаза прядей чёлки и где точно лежит радужка (чтобы двигать её без нарезки и двоения)
  function measure(h, e, facePaint) {
    var n = 128, w = e.x1 - e.x0, all = e.up + e.down, cx = (e.x0 + e.x1) / 2, cy = (e.y0 + e.y1 + e.down - e.up) / 2, big = Math.max(2.15 * w, 2.6 * all), k = big * h.size * PH / n, cv = document.createElement('canvas'), g, d, cs = Math.cos(h.turn), sn = Math.sin(h.turn), i, j, o;
    var L = new Float32Array(n * n), U = new Float32Array(n * n), V = new Float32Array(n * n); cv.width = cv.height = n; g = cv.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high';
    g.translate(n / 2, n / 2); g.rotate(-h.turn); g.scale(1 / k, 1 / k); g.drawImage(pic, -(h.at[0] + (cs * cx - sn * cy) * h.size) * PH, -(h.at[1] + (sn * cx + cs * cy) * h.size) * PH); d = g.getImageData(0, 0, n, n).data;
    for (i = 0; i < n * n; i++) { L[i] = 0.3 * d[4 * i] + 0.59 * d[4 * i + 1] + 0.11 * d[4 * i + 2]; U[i] = d[4 * i] - L[i]; V[i] = d[4 * i + 2] - L[i]; }
    function px(x, y) { return near(((y - cy) / big + 0.5) * n | 0, 0, n - 1) * n + near(((x - cx) / big + 0.5) * n | 0, 0, n - 1); }
    var au = e.au || 1, ad = e.ad || 1;
    function arc(s, p, al) { var u = Math.pow(near(s, 0, 1), al); return Math.pow(Math.max(0, 4 * u * (1 - u)), p); }
    function line(s) { return e.y0 + (e.y1 - e.y0) * s; }
    function top(s) { return line(s) - e.up * arc(s, e.pu, au); }
    function low(s) { return line(s) + e.down * arc(s, e.pd, ad); }
    function half(a) { a = a.slice().sort(function (p, q) { return p - q; }); return a[a.length >> 1]; }
    function part(a, q) { a = a.slice().sort(function (p, q) { return p - q; }); return a[Math.min(a.length - 1, a.length * q | 0)]; }
    function seg(ch, x, y) {                                 // вероятности первой сети в этой точке глаза (в координатах лица)
      if (!facePaint) { return 0; }
      var ox = (h.at[0] + (cs * x - sn * y) * h.size) * PH, oy = (h.at[1] + (sn * x + cs * y) * h.size) * PH;
      var u = (ox - facePaint.x) / facePaint.side * SIDE - 0.5, v = (oy - facePaint.y) / facePaint.side * SIDE - 0.5;
      if (u < 0 || v < 0 || u >= SIDE - 1 || v >= SIDE - 1) { return 0; }
      var x0 = u | 0, y0 = v | 0, fx = u - x0, fy = v - y0, off = ch * SIDE * SIDE;
      return (facePaint.p[off + y0 * SIDE + x0] * (1 - fx) + facePaint.p[off + y0 * SIDE + x0 + 1] * fx) * (1 - fy) +
             (facePaint.p[off + (y0 + 1) * SIDE + x0] * (1 - fx) + facePaint.p[off + (y0 + 1) * SIDE + x0 + 1] * fx) * fy;
    }
    var x, y, s; function put(i) { x = cx + ((i % n + 0.5) / n - 0.5) * big; y = cy + (((i / n | 0) + 0.5) / n - 0.5) * big; s = (x - e.x0) / w; }
    var pHair = new Float32Array(n * n), pEye = new Float32Array(n * n);
    for (i = 0; i < n * n; i++) { put(i); pHair[i] = seg(HAIR, x, y); pEye[i] = seg(EYE, x, y); }
    var S = [], step = big / n, skin; for (i = 0; i < 19; i++) { S.push(0.05 + 0.05 * i); }
    var under = [[], [], []]; S.forEach(function (s) { for (o = 0.12 * w; o < 0.4 * w; o += step) { i = px(e.x0 + w * s, low(s) + o); if (pHair[i] < 0.35) { under[0].push(L[i]); under[1].push(U[i]); under[2].push(V[i]); } } });
    if (under[0].length < 16) { S.forEach(function (s) { for (o = 0.12 * w; o < 0.4 * w; o += step) { i = px(e.x0 + w * s, low(s) + o); under[0].push(L[i]); under[1].push(U[i]); under[2].push(V[i]); } }); }
    skin = under.map(half);      // кожа: та, что под глазом
    var rough = half(under[0].map(function (v) { return Math.abs(v - skin[0]); })), limit = near(3.5 * rough, 18, 34);
    function far(i) { return Math.sqrt(Math.pow(L[i] - skin[0], 2) + 2 * Math.pow(U[i] - skin[1], 2) + 2 * Math.pow(V[i] - skin[2], 2)); }
    function apart(i, q) { return Math.sqrt(Math.pow(L[i] - q[0], 2) + 2 * Math.pow(U[i] - q[1], 2) + 2 * Math.pow(V[i] - q[2], 2)); }
    function apartPx(i, j) { return Math.sqrt(Math.pow(L[i] - L[j], 2) + 2 * Math.pow(U[i] - U[j], 2) + 2 * Math.pow(V[i] - V[j], 2)); }
    function browAt(s) {
      var bx = e.x0 + w * s, br = e.brows;
      if (bx <= br[0][0]) { return br[0][1]; } if (bx >= br[2][0]) { return br[2][1]; }
      return bx <= br[1][0] ? br[0][1] + (br[1][1] - br[0][1]) * (bx - br[0][0]) / Math.max(br[1][0] - br[0][0], 1e-4)
        : br[1][1] + (br[2][1] - br[1][1]) * (bx - br[1][0]) / Math.max(br[2][0] - br[1][0], 1e-4);
    }
    // проверяем, не обрезаны ли уголки глаза (только для points.onnx; у MediaPipe уголки уже точные по 9+9 точкам)
    if (!e.fromMP) {
      var ex0 = e.x0, ex1 = e.x1, slope = (e.y1 - e.y0) / w;
      for (o = step; o <= 0.14 * w; o += step) {
        var xi = e.x0 - o, yi = e.y0 - slope * o, pi = px(xi, yi);
        if (pEye[pi] > 0.3 && pHair[pi] < 0.35 && far(pi) > 1.15 * limit && L[pi] > 0.55 * skin[0] && Math.hypot(U[pi], V[pi]) < 34) { ex0 = xi; } else { break; }
      }
      for (o = step; o <= 0.14 * w; o += step) {
        var xr = e.x1 + o, yr = e.y1 + slope * o, pr = px(xr, yr);
        if (pEye[pr] > 0.3 && pHair[pr] < 0.35 && far(pr) > 1.15 * limit && L[pr] > 0.55 * skin[0] && Math.hypot(U[pr], V[pr]) < 34) { ex1 = xr; } else { break; }
      }
      if (ex0 !== e.x0 || ex1 !== e.x1) { e.y0 -= slope * (e.x0 - ex0); e.y1 += slope * (ex1 - e.x1); e.x0 = ex0; e.x1 = ex1; w = e.x1 - e.x0; }
      function fit(seen, was, way, a0, a1, b0, b1, upperEnv) { // дуга, которая ближе всего к тому, что видно на рисунке; upperEnv не даёт тёмной верхней радужке прогнуть верхнее веко внутрь глаза
        var best = null; if (seen.length < 5) { return was; }
        for (var a = a0; a <= a1 + 1e-4; a += 0.05) { for (var b = b0; b <= b1 + 1e-4; b += 0.06) {
          var err = (upperEnv ? 0.025 : 0.04) * all * Math.abs(a - 1) * seen.length;
          seen.forEach(function (p) {
            var cand = line(p[0]) + way * was[0] * a * Math.pow(4 * p[0] * (1 - p[0]), b), d0 = cand - p[1], wt = p[2] || 1;
            if (upperEnv) { err += Math.min(0.32 * all, d0 > 0 ? d0 * 2.8 * wt : -d0 * 0.22 * wt); }
            else { err += Math.min(0.25 * all, Math.abs(d0)) * wt; }
          });
          if (!best || err < best[2]) { best = [was[0] * a, b, err]; }
        } }
        return best;
      }
      var seen = []; S.forEach(function (s) {                  // низ: ниже него только кожа (пропускаем пряди чёлки)
        var x0s = e.x0 + w * s; if (pHair[px(x0s, low(s))] > 0.45) { return; }
        for (var y = low(s) - 0.14 * all, to = low(s) + 0.30 * all; y < to; y += step) { for (i = 0; i < 4 && far(px(x0s, y + i * step)) < limit; i++) { /* кожа подряд */ } if (i > 3) { seen.push([s, y, 1]); return; } }
      });
      var f = fit(seen, [e.down, e.pd], 1, 0.85, 1.38, 0.45, 0.90, false); e.down = f[0]; e.pd = f[1];
      seen = []; S.forEach(function (s) {
        var x0s = e.x0 + w * s, brY = browAt(s), yStart = Math.min(low(s) - 0.08 * all, line(s) + 0.12 * e.down);
        var yStop = Math.max(brY + 0.08 * all, top(s) - 0.55 * all);
        if (pHair[px(x0s, top(s))] > 0.52 && pHair[px(x0s, top(s))] > pEye[px(x0s, top(s))]) { return; }
        var sawBright = false, brightMax = 0, at = 0, isScl = false;
        for (var y = yStart; y > yStop; y -= step) {
          var pi = px(x0s, y), piDn = px(x0s, y + 1.5 * step), piUp = px(x0s, y - 1.5 * step);
          if (L[pi] > 0.48 * skin[0]) { sawBright = true; if (L[pi] > brightMax) { brightMax = L[pi]; } }
          if (!sawBright) { continue; }
          var v = L[piDn] - L[piUp], satDn = Math.hypot(U[piDn], V[piDn]);
          if (v > 18 && (L[piUp] < 0.45 * skin[0] || L[piUp] < 0.50 * brightMax)) {
            at = y; isScl = satDn < 34 && L[piDn] > 0.45 * skin[0]; break;
          }
        }
        if (at) { seen.push([s, at, isScl ? 2.0 : 0.35]); }
      });
      f = fit(seen, [e.up, e.pu], -1, 0.90, 1.85, 0.54, 0.86, true); e.up = f[0]; e.pu = f[1]; all = e.up + e.down;
    }
    // нижний край брови в трёх точках (s = 0.1, 0.5, 0.9): до него тянется кожа века при моргании, сама бровь не размазывается
    var ceil = [0.1, 0.5, 0.9].map(function (s) {
      var bx = e.x0 + w * s, by = browAt(s), lim = top(s) - 0.16 * all, y;
      for (y = by; y < Math.min(lim, by + 0.32 * all); y += step) { i = px(bx, y); if (L[i] > 0.78 * skin[0] && far(i) < 2.0 * limit) { break; } }
      return Math.min(lim, Math.max(by, y));
    });
    // толщина полосы ресниц (включая кончики вверх): идём вверх от края века, пока рядом есть тёмные ресницы, но ниже брови
    var lash = [[], []], thin; S.slice(2, 17).forEach(function (s, j) {
      var topY = top(s), brY = browAt(s), most = Math.min(0.55 * all, Math.max(0.14 * all, (topY - brY) * 0.52)), last = 0.08 * all;
      for (var m = 0; m < most; m += step) {
        var dark = false;
        for (var dx = -1; dx <= 1; dx++) { i = px(e.x0 + w * s + dx * step, topY - m); if (L[i] < 0.74 * skin[0] && far(i) > 1.8 * limit) { dark = true; break; } }
        if (dark) { last = m + step; } else if (m > 0.1 * all) { break; }
      }
      lash[j < 8 ? 0 : 1].push(last);
    });
    lash = lash.map(function (a) { return near(part(a, 0.7), 0.1 * all, 0.48 * all); }); thin = 2.0 * Math.min(lash[0], lash[1]); lash = lash.map(function (a) { return Math.min(a, thin); }); thin = Math.max(lash[0], lash[1]);
    var keep = new Float32Array(n * n);
    // цвет белка (по нейтральной яркости L - 2.2*chroma: светящаяся золотая или голубая радужка НЕ принимается за белок!)
    // тень на коже (та же цветность, просто темнее — для мягкого подбора оттенка верхнего века и защиты от ложной чёлки на тёмных артах)
    function dusk(i) { var ix = i % n, k0 = L[i] / (skin[0] + 1); return ix < 2 || ix > n - 3 || i < 2 * n || i >= n * (n - 2) || k0 > 1 ? 0 : rise(0.4, 0.55, k0) * rise(0.3, 0.15, (Math.abs(U[i] - k0 * skin[1]) + Math.abs(V[i] - k0 * skin[2])) / (L[i] + 1)) * rise(9, 5, Math.max(Math.abs(L[i + 2] - L[i - 2]), Math.abs(L[i + 2 * n] - L[i - 2 * n])) / 2); }
    function shadowSkin(i) {
      var k0 = L[i] / (skin[0] + 1);
      if (k0 < 0.12 || k0 > 1.08) { return false; }
      return (Math.abs(U[i] - k0 * skin[1]) + Math.abs(V[i] - k0 * skin[2])) / (L[i] + 12) < 0.22;
    }
    var hPts = [[], [], []], hPtsSide = [[], [], []], hairTop = 0, hairSide = 0, eyeSegSum = 0, eyeSegCnt = 0;
    for (i = 0; i < n * n; i++) {
      put(i); var sc = near(s, 0, 1);
      if (s > 0.12 && s < 0.88 && y > top(sc) + 0.05 * all && y < low(sc) - 0.05 * all) { eyeSegSum += pEye[i]; eyeSegCnt++; }
      if (pHair[i] > 0.65 && !shadowSkin(i)) {
        if (s > -0.04 && s < 1.04 && y < browAt(sc) - 0.08 * all) { hPts[0].push(L[i]); hPts[1].push(U[i]); hPts[2].push(V[i]); hairTop++; }
        else if (s > -0.35 && s < 1.35 && (s < -0.05 || s > 1.05)) { hPtsSide[0].push(L[i]); hPtsSide[1].push(U[i]); hPtsSide[2].push(V[i]); hairSide++; }
      }
    }
    if (hairTop < 18 && hairSide >= 18) { hPts = hPtsSide; hairTop = hairSide; }
    var segTrust = !e.mpOnly && (!e.fromMP || (eyeSegCnt > 0 && eyeSegSum / eyeSegCnt > 0.25));
    function inIrisPrior(px0, py0, s0) {
      if (!e.mpIris || s0 <= 0.06 || s0 >= 0.94) { return false; }
      var sc0 = near(s0, 0, 1);
      if (py0 <= top(sc0) || py0 >= low(sc0)) { return false; }
      return Math.hypot((px0 - e.mpIris[0]) / (e.mpIris[2] * 1.12), (py0 - e.mpIris[1]) / (e.mpIris[2] * 1.12)) < 1.0;
    }
    function pickWhite(skipHair) {
      var list = [], out = [0, 0, 0];
      for (i = 0; i < n * n; i++) {
        put(i); if (s < 0.05 || s > 0.95) { continue; }
        if (skipHair && (skipHair === 1 ? segTrust && pHair[i] > 0.45 : hairOver[i] > 0.25)) { continue; }
        if (y > top(s) + 0.08 * all && y < low(s) - 0.05 * all) {
          var sat = Math.hypot(U[i], V[i]); list.push([i, L[i] - 2.2 * sat]);
        }
      }
      if (list.length < 8) { return null; }
      list.sort(function (a, b) { return b[1] - a[1]; });
      var c0 = Math.max(1, Math.min(list.length, Math.max(6, list.length * 0.22 | 0)));
      list.slice(0, c0).forEach(function (p) { out[0] += L[p[0]] / c0; out[1] += U[p[0]] / c0; out[2] += V[p[0]] / c0; });
      return out;
    }
    var white = pickWhite(1) || pickWhite(0) || [220, 0, 0];
    // чёлка и боковые пряди волос: покрываем всю ширину тайла [-0.45..1.45] (без вертикальной стены на s=0.96),
    // не пробиваем дыры внутри густых прядей от тёплых бликов, и не даём маске затекать по ресницам или в карий зрачок
    var hairOver = new Float32Array(n * n), hairPad = new Float32Array(n * n), hCol = null, hLim = 0;
    if (segTrust && hairTop >= 18) {
      hCol = hPts.map(half); var hSp = half(hPts[0].map(function (v) { return Math.abs(v - hCol[0]); })); hLim = near(3.6 * hSp, 30, 62);
      var on = new Uint8Array(n * n), raw = new Uint8Array(n * n), eyeBand = new Uint8Array(n * n);
      for (i = 0; i < n * n; i++) {
        put(i); var iy = i / n | 0, sc0 = near(s, 0, 1), brY0 = browAt(sc0);
        var inSlit = s > 0.02 && s < 0.98 && y > top(sc0) && y < low(sc0);
        var inLash = s > -0.32 && s < 1.32 && y >= top(sc0) - 1.45 * thin && y <= (s < 0.06 || s > 0.94 ? low(sc0) + 0.14 * all : top(sc0) + 0.08 * all);
        var inIr = inIrisPrior(x, y, s);
        if (s > -0.30 && s < 1.30 && y >= top(sc0) - 1.45 * thin && y <= low(sc0) + 0.14 * all) { eyeBand[i] = 1; }
        var outLid = s < -0.30 || s > 1.30 || y < brY0 - 0.10 * all;
        var solidHair = !inSlit && !inLash && s > -0.45 && s < 1.45 && pHair[i] > 0.80 && pHair[i] > pEye[i] * 3.5 && (far(i) > 1.15 * limit || outLid && pHair[i] > 0.88);
        if (solidHair) { raw[i] = 1; }
        else if (!shadowSkin(i)) {
          if (!inSlit && !inLash && s > -0.45 && s < 1.45 && pHair[i] > 0.56 && pHair[i] > pEye[i] * 1.6 && apart(i, hCol) < hLim * 1.35) { raw[i] = 1; }
          else if (inLash && pHair[i] > 0.80 && pHair[i] > pEye[i] * 3.5 && apart(i, hCol) < hLim * 1.15) { raw[i] = 1; }
          else if (inIr && pHair[i] > 0.84 && pHair[i] > pEye[i] * 3.5 && apart(i, hCol) < hLim * 1.05) { raw[i] = 1; }
          else if (inSlit && !inIr && pHair[i] > 0.72 && pHair[i] > pEye[i] * 2.4 && apart(i, hCol) < hLim * 1.15 && apart(i, white) > 30) { raw[i] = 1; }
        }
        if (!shadowSkin(i) && s > 0.04 && s < 0.96 && (iy < 8 || pHair[i] > 0.65 && y < brY0 - 0.08 * all) && apart(i, hCol) < hLim && far(i) > Math.max(20, 1.5 * limit)) { on[i] = 1; }
      }
      // широкие пряди от parts.onnx: чёлка сверху и дальние боковые пряди; внутрь зоны глаза и внешних ресниц (eyeBand) заходим ТОЛЬКО сверху вниз (dy=+1), без боковой стены на s=-0.04/1.04
      var rawSeen = new Uint8Array(n * n), st = [];
      for (i = 0; i < n * n; i++) {
        put(i);
        if (raw[i] && !eyeBand[i] && s > -0.45 && s < 1.45 && (y < browAt(near(s, 0, 1)) - 0.14 * all || (s < -0.32 || s > 1.32) && pHair[i] > 0.72)) { rawSeen[i] = 1; st.push(i); }
      }
      while (st.length) {
        j = st.pop(); var jx = j % n, jy = j / n | 0;
        var nbs = eyeBand[j] ? [jy < n - 1 ? j + n : -1] : [jx ? j - 1 : -1, jx < n - 1 ? j + 1 : -1, jy ? j - n : -1, jy < n - 1 ? j + n : -1];
        nbs.forEach(function (nb) {
          if (nb >= 0 && raw[nb] && !rawSeen[nb] && (!eyeBand[nb] || nb === j + n && (eyeBand[j] || jx > 0 && jx < n - 1 && raw[j - 1] && raw[j + 1]))) { rawSeen[nb] = 1; st.push(nb); }
        });
      }
      // в пределах глаза [0.02..0.98] ниже брови убираем из rawSeen тонкие 1–2px «иглы» (отдельные волоски), сохраняя густые пряди (>=3px) точной ширины
      var rOpen = new Uint8Array(n * n);
      for (i = 0; i < n * n; i++) { var rx0 = i % n; if (rawSeen[i] && rx0 > 0 && rx0 < n - 1 && rawSeen[i - 1] && rawSeen[i + 1]) { rOpen[i] = 1; } }
      for (i = 0; i < n * n; i++) {
        if (!rawSeen[i]) { continue; }
        put(i); var rx1 = i % n;
        if (s > 0.02 && s < 0.98 && y > browAt(near(s, 0, 1)) - 0.05 * all && !(rOpen[i] || rx1 > 0 && rOpen[i - 1] || rx1 < n - 1 && rOpen[i + 1])) { rawSeen[i] = 0; }
      }
      // закрываем внутренние блики/просветы внутри густых прядей (вне щели глаза и ресниц), чтобы кожа века не просвечивала пятнами сквозь волосы
      var hOut = new Uint8Array(n * n), hQ = [];
      for (i = 0; i < n; i++) { [i, (n - 1) * n + i, i * n, i * n + n - 1].forEach(function (k0) { if (!rawSeen[k0] && !hOut[k0]) { hOut[k0] = 1; hQ.push(k0); } }); }
      while (hQ.length) {
        j = hQ.pop(); var hx = j % n, hy = j / n | 0;
        [hx ? j - 1 : -1, hx < n - 1 ? j + 1 : -1, hy ? j - n : -1, hy < n - 1 ? j + n : -1].forEach(function (nb) {
          if (nb >= 0 && !rawSeen[nb] && !hOut[nb]) { hOut[nb] = 1; hQ.push(nb); }
        });
      }
      for (i = 0; i < n * n; i++) {
        if (!hOut[i] && !rawSeen[i] && !eyeBand[i] && pHair[i] > 0.55) { rawSeen[i] = 1; }
      }
      // слегка дотягиваем край густой чёлки до цветового контура, но только там, где есть pHair и строго вне ресниц и радужки
      var fringe = [];
      for (i = 0; i < n * n; i++) { if (rawSeen[i]) { fringe.push(i); } }
      for (var stepF = 0; stepF < 2 && fringe.length; stepF++) {
        var nextF = [];
        fringe.forEach(function (idx) {
          var fx = idx % n, fy = idx / n | 0;
          [fx ? idx - 1 : -1, fx < n - 1 ? idx + 1 : -1, fy < n - 1 ? idx + n : -1].forEach(function (nb) {
            if (nb >= 0 && !rawSeen[nb] && !eyeBand[nb] && pHair[nb] > 0.35 && apart(nb, hCol) < hLim * 0.80 && far(nb) > Math.max(18, 1.4 * limit) && apart(nb, white) > 32) {
              put(nb);
              if (s > -0.40 && s < 1.40 && y < low(near(s, 0, 1)) - 0.05 * all && !inIrisPrior(x, y, s)) { rawSeen[nb] = 1; nextF.push(nb); }
            }
          });
        });
        fringe = nextF;
      }
      // тонкие пряди: растут сверху вниз от чёлки над бровью; для почти чёрных волос (L<42) не простреливаем зону ресниц и карего зрачка
      var darkHair = hCol[0] < 42, hMatch = new Uint8Array(n * n);
      for (i = 0; i < n * n; i++) {
        put(i);
        if (s > 0 && s < 1 && far(i) > Math.max(16, 1.2 * limit) && apart(i, white) > 30 && apart(i, hCol) <= hLim * 1.1 && (!darkHair || !eyeBand[i])) { hMatch[i] = 1; }
      }
      for (var ry = 1; ry < n; ry++) {
        for (var rx = 0; rx < n; rx++) {
          i = ry * n + rx; if (on[i] || !hMatch[i]) { continue; }
          put(i); var sc1 = near(s, 0, 1), br1 = browAt(sc1);
          var inHoriz = Math.abs(y - br1) < 0.18 * all || y >= top(sc1) - 1.35 * thin && y <= top(sc1) + 0.08 * all || darkHair && inIrisPrior(x, y, s);
          var dMin = inHoriz ? 0 : -1, dMax = inHoriz ? 0 : 1, upBest = 999;
          for (var dx = dMin; dx <= dMax; dx++) { var ux = rx + dx; if (ux >= 0 && ux < n && on[(ry - 1) * n + ux]) { upBest = Math.min(upBest, apartPx(i, (ry - 1) * n + ux)); } }
          if (upBest < 34) { on[i] = 1; continue; }
          // если прядь пересекает тёмную ресницу, бровь или яркий блик (1–4 точки строго вертикально, но не сквозь кожу в тени), перешагиваем без разрыва
          for (var dy = 2; dy <= 5 && ry - dy >= 0; dy++) {
            var hi = (ry - dy) * n + rx;
            if (!on[hi] || apartPx(i, hi) >= 34) { continue; }
            var ok = true;
            for (var mdy = 1; mdy < dy; mdy++) { var mid = (ry - mdy) * n + rx; if (far(mid) < 1.25 * limit || darkHair && shadowSkin(mid)) { ok = false; break; } }
            if (ok) { on[i] = 1; for (var fdy = 1; fdy < dy; fdy++) { on[(ry - fdy) * n + rx] = 1; } break; }
          }
        }
      }
      // отбрасываем тонкие пряди, которые не доходят хотя бы до верхних ресниц (волоски на брови не должны стать маской чёлки)
      var onClean = new Uint8Array(n * n);
      blobs(on, n, n).forEach(function (bl) {
        if (bl.list.some(function (idx) { put(idx); return s > 0.04 && s < 0.96 && y > top(near(s, 0, 1)) - 0.10 * all; })) {
          bl.list.forEach(function (idx) { onClean[idx] = 1; });
        }
      });
      var rawBin = new Uint8Array(n * n), rawMix = new Float32Array(n * n), bangsHit = 0;
      for (i = 0; i < n * n; i++) {
        rawBin[i] = onClean[i] || rawSeen[i] ? 1 : 0;
        if (rawBin[i]) { put(i); if (s > 0.02 && s < 0.98 && y > browAt(s) - 0.04 * all && y < low(s)) { bangsHit++; } }
      }
      // если настоящая чёлка не заходит в область глаза/века, очищаем hairOver/hairPad в рабочей зоне анимации (чтобы волосы у висков не давали вертикальный шов)
      if (bangsHit < 6) {
        for (i = 0; i < n * n; i++) { if (rawBin[i]) { put(i); if (s > -0.38 && s < 1.38) { rawBin[i] = 0; } } }
      }
      for (i = 0; i < n * n; i++) { rawMix[i] = rawBin[i]; }
      var hairBlur = awMean(rawMix, n, n, 1);
      for (i = 0; i < n * n; i++) { hairOver[i] = Math.max(rawMix[i], 0.72 * hairBlur[i]); }
      hairPad = awMean(Float32Array.from(thick(rawBin, n, n, 2)), n, n, 1);
      white = pickWhite(2) || white;
    }
    // отсеиваем закрытые/спящие глаза по содержимому щели (работает для всех моделей — и MediaPipe, и points.onnx):
    // в закрытом глазу внутри узкой щели только кожа века и тёмная полоска ресниц, нет ни белка, ни яркого блика/радужки
    var slitL = [], slitCnt = 0, brightCnt = 0, neutralSclCnt = 0, skinLikeCnt = 0, skinCh = Math.hypot(skin[1], skin[2]);
    for (i = 0; i < n * n; i++) {
      put(i); if (s < 0.14 || s > 0.86 || hairOver[i] > 0.35) { continue; }
      if (y > top(s) + 0.10 * all && y < low(s) - 0.08 * all) {
        slitCnt++; slitL.push(L[i]);
        var chI = Math.hypot(U[i], V[i]);
        if (L[i] > Math.max(skin[0] + 10, skin[0] * 1.16)) { brightCnt++; }
        else if (L[i] > 0.68 * skin[0] && chI < Math.min(18, 0.52 * skinCh)) { neutralSclCnt++; }
        if (far(i) < 1.35 * limit || shadowSkin(i)) { skinLikeCnt++; }
      }
    }
    if (slitCnt >= 12) {
      var ar = all / w, openFrac = (brightCnt + neutralSclCnt) / slitCnt, skinFrac = skinLikeCnt / slitCnt;
      var p92 = part(slitL, 0.92), p10 = part(slitL, 0.10), hasHi = p92 > Math.max(skin[0] + 16, skin[0] * 1.24);
      if (ar < 0.16 && !hasHi && openFrac < 0.12 ||
          !e.occluded && ar < 0.34 && openFrac < 0.05 && !hasHi && (skinFrac > 0.45 || p92 - p10 < Math.max(32, 0.48 * skin[0])) ||
          !e.occluded && openFrac < 0.025 && !hasHi && skinFrac > 0.68) { return null; }
    }
    // чистая кожа века (без бровей, ресниц и чёлки): используется только как мягкий запас при узкой брови или под прядями чёлки
    var over = [[], [], []], shade; S.slice(1, 18).forEach(function (s) { for (o = 1.5 * thin; o < 1.5 * thin + 0.16 * w && top(s) - o > browAt(s) + 0.04; o += step) { i = px(e.x0 + w * s, top(s) - o); if (hairPad[i] < 0.15) { over[0].push(L[i]); over[1].push(U[i]); over[2].push(V[i]); } } });
    shade = over[0].length > 16 ? over.map(half) : skin;
    var shRatio = shade[0] / (skin[0] + 1), shHueErr = (Math.abs(shade[1] - shRatio * skin[1]) + Math.abs(shade[2] - shRatio * skin[2])) / (shade[0] + 12);
    if (shade[0] < 0.22 * skin[0] || (shade[0] < 0.72 * skin[0] ? shHueErr > 0.26 : Math.abs(shade[1] - skin[1]) + Math.abs(shade[2] - skin[2]) > 42)) { shade = skin; }
    for (i = 0; i < n * n; i++) {
      put(i); var mid = s > 0 && s < 1, free = y > browAt(near(s, 0, 1)) + 0.04 && (s < -0.15 || s > 1.15 || y < (mid ? top(s) : line(s)) - 1.35 * thin || y > (mid ? low(s) : line(s)) + 0.1 * all);
      var notHair = (1 - hairPad[i]) * (hCol && apart(i, hCol) < hLim * 0.9 && far(i) > 1.4 * limit ? 0 : 1);
      keep[i] = free ? notHair * Math.max(rise(1.5 * limit, 0.6 * limit, apart(i, skin)), y < line(s) ? rise(1.5 * limit, 0.6 * limit, apart(i, shade)) : 0, y < line(s) ? 0.4 * dusk(i) : 0) : 0;
    }
    var lid = settle(d, keep, skin);
    // радужка: сначала находим центр и примерный размер, потом берём её реальную пиксельную маску (включая блики внутри)
    var spot = [], S2 = 2;
    function dark(i) { return near((Math.sqrt(Math.pow(L[i] - white[0], 2) + 2 * Math.pow(U[i] - white[1], 2) + 2 * Math.pow(V[i] - white[2], 2)) - 22) / 58, 0, 1); }
    for (i = 0; i < n * n; i++) {
      put(i); if (i % n % S2 || (i / n | 0) % S2 || hairOver[i] > 0.35) { continue; }
      if (s < 0.05 || s > 0.95) { spot.push([x, y, -0.3]); continue; }
      if (y < top(s) + 0.08 * all || y > low(s) - 0.04 * all) { spot.push([x, y, y < line(s) ? -0.06 : -0.2]); continue; }
      spot.push([x, y, dark(i) - 0.42]);
    }
    function round(list, was) { list.forEach(function (o) { var sum = 0, i, p, q, r; for (i = 0; i < spot.length; i++) { p = spot[i]; q = (p[0] - o[0]) / o[2]; r = (p[1] - o[1]) / o[3]; if (q * q + r * r < 1) { sum += p[2]; } } if (e.mpIris) { var dr = Math.hypot(o[0] - e.mpIris[0], o[1] - e.mpIris[1]) / Math.max(e.mpIris[2], 0.04 * w); sum -= dr * dr * 12; } if (!was || sum > was[4]) { was = [o[0], o[1], o[2], o[3], sum]; } }); return was; }
    var tries = [], iris, a, b, r, q;
    if (e.mpIris && e.mpIris[2] > 0.08 * w && e.mpIris[2] < 0.46 * w) {
      var mx = e.mpIris[0], my = e.mpIris[1], mr = e.mpIris[2];
      for (a = -3; a <= 3; a++) { for (b = -2; b <= 2; b++) { for (r = 0.88; r <= 1.24; r += 0.06) { [0.92, 1.05, 1.20, 1.38].forEach(function (q) { tries.push([mx + a * 0.025 * w, my + b * 0.04 * all, mr * r, mr * r * q]); }); } } }
      iris = round(tries);
      if (!iris || iris[4] < 0) { iris = [mx, my, mr, mr, 0]; }
    } else {
      for (a = 0.16; a < 0.86; a += 0.045) { for (b = -0.35; b < 0.4; b += 0.09) { for (r = 0.13; r < 0.46; r += 0.045) { [0.8, 1.0, 1.2, 1.45, 1.75].forEach(function (q) { tries.push([e.x0 + w * a, cy + b * all, r * w, r * w * q]); }); } } }
      iris = round(tries); tries = []; for (a = -2; a < 3; a++) { for (b = -2; b < 3; b++) { for (r = -2; r < 3; r++) { for (q = -2; q < 3; q++) { tries.push([iris[0] + a * 0.012 * w, iris[1] + b * 0.025 * all, iris[2] + r * 0.012 * w, iris[3] * (1 + q * 0.05)]); } } } } iris = round(tries, iris);
    }
    // реальная маска радужки + заполнение бликов внутри неё; с подсказкой MediaPipe светящаяся радужка гарантированно остаётся целой
    var irisBin = new Uint8Array(n * n), irisS = [];
    for (i = 0; i < n * n; i++) {
      put(i); if (s <= 0.06 || s >= 0.94 || y < top(s) + 0.06 * all || y > low(s) - 0.05 * all) { continue; }
      var er = Math.hypot((x - iris[0]) / iris[2], (y - iris[1]) / iris[3]);
      var mpIn = e.mpIris ? Math.hypot((x - e.mpIris[0]) / (e.mpIris[2] * 0.95), (y - e.mpIris[1]) / (e.mpIris[2] * 0.95)) < 1.0 : false;
      if (hairOver[i] < 0.3 && (er < 0.82 || mpIn || er < 1.15 && dark(i) > 0.32)) { irisBin[i] = 1; }
    }
    // всё внутри радужки, до чего нельзя дойти от краёв картинки снаружи (яркие блики), тоже часть радужки
    var outSeen = new Uint8Array(n * n), fillQ = [];
    for (i = 0; i < n; i++) { [i, (n - 1) * n + i, i * n, i * n + n - 1].forEach(function (k0) { if (!irisBin[k0] && !outSeen[k0]) { outSeen[k0] = 1; fillQ.push(k0); } }); }
    while (fillQ.length) {
      j = fillQ.pop(); var jx = j % n, jy = j / n | 0;
      [jx ? j - 1 : -1, jx < n - 1 ? j + 1 : -1, jy ? j - n : -1, jy < n - 1 ? j + n : -1].forEach(function (nb) {
        if (nb >= 0 && !irisBin[nb] && !outSeen[nb]) { outSeen[nb] = 1; fillQ.push(nb); }
      });
    }
    for (i = 0; i < n * n; i++) {
      if (!outSeen[i]) { irisBin[i] = 1; }
      if (irisBin[i]) { put(i); irisS.push(s); }
    }
    var irisMask = awMean(Float32Array.from(irisBin), n, n, 1);
    var sL = near((iris[0] - iris[2] - e.x0) / w, 0.04, 0.85), sR = near((iris[0] + iris[2] - e.x0) / w, sL + 0.1, 0.96);
    if (irisS.length > 20) {
      irisS.sort(function (p, q) { return p - q; });
      sL = near(irisS[irisS.length * 0.04 | 0] - 0.025, 0.04, 0.82);
      sR = near(irisS[Math.min(irisS.length - 1, irisS.length * 0.96 | 0)] + 0.025, sL + 0.14, 0.96);
    }
    var maxL = near(0.38 * sL, 0.015, 0.10), maxR = near(0.38 * (1 - sR), 0.015, 0.10);
    // вспомогательная карта 128×128: R = чёлка поверх глаза, G = реальная маска радужки, B = чёлка с запасом 2px (чтобы кайма прядей не копировалась в глаз)
    var aux = new Uint8ClampedArray(4 * n * n);
    for (i = 0; i < n * n; i++) { aux[4 * i] = Math.round(255 * hairOver[i]); aux[4 * i + 1] = Math.round(255 * irisMask[i]); aux[4 * i + 2] = Math.round(255 * hairPad[i]); aux[4 * i + 3] = 255; }
    var scl = [white[0] + white[1], white[0] - (0.3 * white[1] + 0.11 * white[2]) / 0.59, white[0] + white[2]].map(function (v) { return near(v / 255, 0.1, 1); });
    return { cells: [lid, aux], at: (sL + sR) / 2 - 0.5,
      numbers: [e.x0, e.y0, e.x1, e.y1, e.up, e.down, e.pu, e.pd, lash[0], lash[1], maxL, maxR, 0, sL, sR, iris[1], iris[3], cx, cy, big, 0, ceil[0], ceil[1], ceil[2], scl[0], scl[1], scl[2], au, ad] };
  }
  // Плавно продолжить известные точки туда, где их нет: сначала всё мельчим, пока пустых мест не останется, потом возвращаем обратно. d: цвета 128 на 128, назад 128 на 128
  function settle(d, keep, whole) {
    var n = 128, levels = [], now = new Float32Array(4 * n * n), i, k, x, y, size = n, all = 0; for (i = 0; i < n * n; i++) { all += keep[i]; now[4 * i + 3] = keep[i]; for (k = 0; k < 3; k++) { now[4 * i + k] = d[4 * i + k] * keep[i]; } }
    if (all < 12) { x = [whole[0] + whole[1], whole[0] - (0.3 * whole[1] + 0.11 * whole[2]) / 0.59, whole[0] + whole[2]]; for (i = 0; i < n * n; i++) { now[4 * i + 3] = 1; for (k = 0; k < 3; k++) { now[4 * i + k] = x[k]; } } }
    while (size > 1) {
      levels.push(now); size >>= 1; var next = new Float32Array(4 * size * size); for (y = 0; y < size; y++) { for (x = 0; x < size; x++) { i = 4 * (y * size + x); [0, 4, 8 * size, 8 * size + 4].forEach(function (o) { for (k = 0; k < 4; k++) { next[i + k] += now[4 * (2 * y * 2 * size + 2 * x) + o + k]; } }); if (next[i + 3] > 1) { for (k = 0; k < 3; k++) { next[i + k] /= next[i + 3]; } next[i + 3] = 1; } } } now = next; }
    if (now[3]) { for (k = 0; k < 3; k++) { now[k] /= now[3]; } }
    while (size < n) {
      var fine = levels.pop(), big = size * 2, out = new Float32Array(4 * big * big); for (y = 0; y < big; y++) { for (x = 0; x < big; x++) {
        var u = near((x + 0.5) / 2 - 0.5, 0, size - 1), v = near((y + 0.5) / 2 - 0.5, 0, size - 1), u0 = u | 0, v0 = v | 0, u1 = Math.min(size - 1, u0 + 1), v1 = Math.min(size - 1, v0 + 1), fu = u - u0, fv = v - v0; i = 4 * (y * big + x);
        for (k = 0; k < 3; k++) { out[i + k] = ((now[4 * (v0 * size + u0) + k] * (1 - fu) + now[4 * (v0 * size + u1) + k] * fu) * (1 - fv) + (now[4 * (v1 * size + u0) + k] * (1 - fu) + now[4 * (v1 * size + u1) + k] * fu) * fv) * (1 - fine[i + 3]) + fine[i + k]; } } } now = out; size = big; }
    var o = new Uint8ClampedArray(4 * n * n); for (i = 0; i < n * n; i++) { for (k = 0; k < 3; k++) { o[4 * i + k] = now[4 * i + k]; } o[4 * i + 3] = 255; } return o;
  }
  function shrinkTile(src, ts) {                             // уменьшить карту глаза 128×128 до ts×ts без ступенек
    var a = document.createElement('canvas'), b = document.createElement('canvas'), g; a.width = a.height = 128; b.width = b.height = ts;
    a.getContext('2d').putImageData(new ImageData(src, 128, 128), 0, 0);
    g = b.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(a, 0, 0, ts, ts);
    return b;
  }

  // ---- тело ----
  function inFrame(p, conf) { return !!(p && p[2] > conf && p[0] > 0.01 * A && p[0] < 0.99 * A && p[1] > 0.01 && p[1] < 0.99); }
  function extractPose(raw, h) {                             // 12 точек тела от RTMPose-s: плечи, локти, запястья, бёдра, колени, лодыжки в долях высоты картинки
    if (!raw || !h) { return null; }
    var out = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16].map(function (k) { return [raw[k][0] / PH, raw[k][1] / PH, raw[k][2]]; });
    var lSh = out[0], rSh = out[1], shW = Math.hypot(lSh[0] - rSh[0], lSh[1] - rSh[1]), shY = (lSh[1] + rSh[1]) / 2;
    if (lSh[2] < 0.32 || rSh[2] < 0.32 || shW < 0.45 * h.size || shW > 4.2 * h.size || shY < h.at[1] - 0.1 * h.size) { return null; }
    return out;
  }
  function humanParts(h, mask, maxSize) {                    // какие зоны тела реально видны в кадре и в маске фигуры (мелкие фоновые силуэты со спины не получают лишних ползунков)
    var p = h.pose, u = h.size, chest = false, arms = false, hips = false, legs = false;
    if (u < 0.095 || maxSize && u < 0.30 * maxSize) { return { chest: false, arms: false, hips: false, legs: false }; }
    function hasMask(px, py, rad) {
      if (!mask) { return true; }
      var r = Math.max(2, Math.round(rad * H)), cx0 = Math.round(px * H), cy0 = Math.round(py * H), on = 0, all = 0, y0, x0;
      for (y0 = Math.max(0, cy0 - r); y0 <= Math.min(H - 1, cy0 + r); y0 += 2) {
        for (x0 = Math.max(0, cx0 - r); x0 <= Math.min(W - 1, cx0 + r); x0 += 2) { all++; on += mask[y0 * W + x0]; }
      }
      return all > 0 && on / all > 0.25;
    }
    if (p && p[0][2] > 0.34 && p[1][2] > 0.34) {
      var shW = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), shX = (p[0][0] + p[1][0]) / 2, shY = (p[0][1] + p[1][1]) / 2;
      chest = shY + 0.38 * shW < 0.96 && h.body[2] > 0.72 && hasMask(shX, shY + 0.42 * shW, 0.24 * shW);
      arms = inFrame(p[0], 0.34) && inFrame(p[2], 0.30) && Math.hypot(p[2][0] - p[0][0], p[2][1] - p[0][1]) > 0.20 * u
          || inFrame(p[1], 0.34) && inFrame(p[3], 0.30) && Math.hypot(p[3][0] - p[1][0], p[3][1] - p[1][1]) > 0.20 * u;
      var hipDet = inFrame(p[6], 0.36) && inFrame(p[7], 0.36) || inFrame(p[6], 0.28) && inFrame(p[7], 0.28) && Math.max(p[6][2], p[7][2]) > 0.42;
      hips = hipDet && hasMask((p[6][0] + p[7][0]) / 2, (p[6][1] + p[7][1]) / 2, 0.28 * u);
      var lLeg = p.length >= 12 && inFrame(p[6], 0.34) && inFrame(p[8], 0.32) && Math.hypot(p[8][0] - p[6][0], p[8][1] - p[6][1]) > 0.22 * u && hasMask((p[6][0] + p[8][0]) / 2, (p[6][1] + p[8][1]) / 2, 0.22 * u);
      var rLeg = p.length >= 12 && inFrame(p[7], 0.34) && inFrame(p[9], 0.32) && Math.hypot(p[9][0] - p[7][0], p[9][1] - p[7][1]) > 0.22 * u && hasMask((p[7][0] + p[9][0]) / 2, (p[7][1] + p[9][1]) / 2, 0.22 * u);
      legs = lLeg || rLeg;
    } else if (h.eyes && h.eyes.length || h.side) {
      var cy = h.root[1] + 0.55 * u * h.down[1];
      chest = cy < 0.94 && h.body[2] > 0.95 && hasMask(h.root[0] + 0.55 * u * h.down[0], cy, 0.28 * u);
    }
    return { chest: chest, arms: arms, hips: hips, legs: legs };
  }
  function makeAnimal(fig, raw) {                            // животное по маске ADE20K (126) + 17 суставов RTMPose AP-10K
    var p = raw ? raw.map(function (k) { return [k[0] / PH, k[1] / PH, k[2]]; }) : null;
    var good = p ? p.filter(function (k) { return k[2] > 0.28; }).length : 0;
    if (good < 4) { p = null; }
    var bx = (fig.x + fig.w / 2) / PH, by = (fig.y + fig.h / 2) / PH, bw = fig.w / PH, bh = fig.h / PH;
    var at = [bx, by - 0.22 * bh], root = [bx, by - 0.1 * bh], tail = [bx, by + 0.25 * bh];
    if (p) {
      var headPts = [p[0], p[1], p[2]].filter(function (k) { return k[2] > 0.28; });
      if (headPts.length) { at = [headPts.reduce(function (s, k) { return s + k[0]; }, 0) / headPts.length, headPts.reduce(function (s, k) { return s + k[1]; }, 0) / headPts.length]; }
      if (p[3][2] > 0.26) { root = [p[3][0], p[3][1]]; }
      else if (p[5][2] > 0.28 || p[8][2] > 0.28) { var shs = [p[5], p[8]].filter(function (k) { return k[2] > 0.28; }); root = [shs.reduce(function (s, k) { return s + k[0]; }, 0) / shs.length, shs.reduce(function (s, k) { return s + k[1]; }, 0) / shs.length]; }
      if (p[4][2] > 0.26) { tail = [p[4][0], p[4][1]]; }
      else if (p[11][2] > 0.28 || p[14][2] > 0.28) { var hps = [p[11], p[14]].filter(function (k) { return k[2] > 0.28; }); tail = [hps.reduce(function (s, k) { return s + k[0]; }, 0) / hps.length, hps.reduce(function (s, k) { return s + k[1]; }, 0) / hps.length]; }
    }
    var tx = tail[0] - root[0], ty = tail[1] - root[1], tl = Math.hypot(tx, ty);
    var d = tl > 0.04 ? [tx / tl, ty / tl] : [0, 1];
    var u = near(tl > 0.05 ? 0.52 * tl : 0.34 * Math.min(bw, bh), 0.06, 0.42);
    var low = near(tl > 0.05 ? tl / u + 0.45 : Math.max(bw, bh) / u * 0.7, 1.0, 2.8);
    var halfW = near(0.55 * Math.min(bw, bh) / u, 0.65, 1.9);
    var legs = false;
    if (p) {
      [[5, 6], [8, 9], [11, 12], [14, 15]].forEach(function (ch) {
        if (inFrame(p[ch[0]], 0.26) && inFrame(p[ch[1]], 0.26) && Math.hypot(p[ch[1]][0] - p[ch[0]][0], p[ch[1]][1] - p[ch[0]][1]) > 0.14 * u) { legs = true; }
      });
    }
    return {
      at: at, size: u, turn: 0, neck: [0, 1], root: root, down: d, body: [Math.min(1.0, 0.42 * low), halfW, low],
      eyes: [], hair: false, animal: true, pose: p, parts: { chest: true, arms: false, hips: false, legs: legs }
    };
  }
  function body(h, mask) {                                   // куда от шеи идёт тело, где в нём грудь, насколько широки плечи и где всё это кончается. Числа в u
    var u = h.size, i, x, y, d = [Math.sin(-h.turn) * 0.5, Math.cos(h.turn) * 0.5 + 0.5], len = Math.hypot(d[0], d[1]), sx = 0, sy = 0, n = 0, wide = new Float32Array(40), t, s, low = 0, cut = false, w = 0, m = 0;
    d = [d[0] / len, d[1] / len];
    for (i = 0; i < N; i++) { if (!mask[i]) { continue; } x = (i % W + 0.5) / W * A - h.root[0]; y = ((i / W | 0) + 0.5) / H - h.root[1]; t = (x * d[0] + y * d[1]) / u; s = Math.hypot(x, y) / u; if (t > 0.35 && s < 2.8 && Math.abs(x * d[1] - y * d[0]) < 2.2 * u) { sx += x; sy += y; n++; } }
    if (n > 0.5 * u * u * H * H) { len = Math.hypot(sx, sy); d = [d[0] * 0.4 + sx / len * 0.6, d[1] * 0.4 + sy / len * 0.6]; len = Math.hypot(d[0], d[1]); d = [d[0] / len, d[1] / len]; }
    for (i = 0; i < N; i++) { if (!mask[i]) { continue; } x = (i % W + 0.5) / W * A - h.root[0]; y = ((i / W | 0) + 0.5) / H - h.root[1]; t = (x * d[0] + y * d[1]) / u; s = (x * d[1] - y * d[0]) / u; if (t >= 0 && t < 4 && Math.abs(s) < 2.4) { wide[t * 10 | 0] += 10 / (u * u * H * H); } }
    for (i = 0; i < 40 && (wide[i] > 0.25 || i < 5); i++) { low = (i + 1) / 10; }
    x = h.root[0] + d[0] * (low + 0.15) * u; y = h.root[1] + d[1] * (low + 0.15) * u; cut = x < 0 || y < 0 || x > A || y > 1;      // дальше картинка кончилась, а тело нет
    low = cut ? 2.5 : near(low, 1.1, 2.5); t = Math.min(1.1, 0.44 * low); for (i = t * 5 | 0; i < Math.min(40, t * 15); i++) { w += wide[i]; m++; }
    var halfW = near(w / (m || 1) / 2 || 2, 0.8, 2.1);
    if (h.pose) {                                            // RTMPose-s даёт точные плечи и ось торса, даже в широком плаще или при распущенных волосах
      var lSh = h.pose[0], rSh = h.pose[1], lHip = h.pose[6], rHip = h.pose[7];
      var shMid = [(lSh[0] + rSh[0]) / 2, (lSh[1] + rSh[1]) / 2], shW = Math.hypot(lSh[0] - rSh[0], lSh[1] - rSh[1]);
      if (lSh[2] > 0.4 && rSh[2] > 0.4) { halfW = near(0.58 * shW / u, 0.78, 2.15); }
      if (lHip[2] > 0.38 && rHip[2] > 0.38) {
        var hMid = [(lHip[0] + rHip[0]) / 2, (lHip[1] + rHip[1]) / 2], tx = hMid[0] - shMid[0], ty = hMid[1] - shMid[1], tLen = Math.hypot(tx, ty);
        if (tLen > 0.6 * u) { d = [tx / tLen, ty / tLen]; low = near(((hMid[0] - h.root[0]) * d[0] + (hMid[1] - h.root[1]) * d[1]) / u + 0.35, 1.1, 2.8); t = Math.min(1.1, 0.44 * low); }
      }
    }
    h.down = d; h.body = [t, halfW, low]; return h;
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
      if (w[2]) { f.paint = { x: w[0], y: w[1], side: side, p: p }; }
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
  window.awPeople = async function (image, figure, urls, hints, animalFig) {      // figure: где человек, animalFig: где животное (ADE20K 126), от 0 до 1, на сетке W на H
    pic = image; PW = image.naturalWidth; PH = image.naturalHeight; A = PW / PH; H = Math.round(W / A); N = W * H; ran = { parts: 0, points: 0, face: 0, iris: 0, pose: 0, animal: 0 };
    var t0 = performance.now(), mask = figure.map(function (v) { return v > 0.5 ? 1 : 0; }), figs, got = [], i, one = { executionProviders: ['wasm'] }; mask = new Uint8Array(mask); figs = figures(mask);
    hints = hints || [];
    var aFigs = [];
    if (animalFig) {
      var aMask = new Uint8Array(N); for (i = 0; i < N; i++) { aMask[i] = animalFig[i] > 0.5 && !mask[i] ? 1 : 0; }
      aFigs = figures(aMask).filter(function (f) { return f.blob.list.length > 0.008 * N; }).slice(0, 2);
      if (!aFigs.length && hints.length) {
        var aSoft = new Uint8Array(N);
        for (i = 0; i < N; i++) {
          if (animalFig[i] <= 0.22 || mask[i]) { continue; }
          var ax = (i % W + 0.5) / W, ay = ((i / W | 0) + 0.5) / H;
          if (hints.some(function (b) { return ax >= b[0] - 0.05 && ax <= b[2] + 0.05 && ay >= b[1] - 0.05 && ay <= b[3] + 0.05; })) { aSoft[i] = 1; }
        }
        aFigs = figures(aSoft).filter(function (f) { return f.blob.list.length > 0.006 * N; }).slice(0, 2);
      }
    }
    var some = figure.reduce(function (n, v) { return n + (v > 0.2 ? 1 : 0); }, 0) > 0.006 * N;
    if (!figs.length && !some && !hints.length && !aFigs.length) { return null; }      // ни людей, ни животных: сети не грузим
    var hasHuman = figs.length || some || hints.length;
    parts = points = face = iris = pose = animal = null;
    var t1 = performance.now();
    if (hasHuman) {
      // грузим сети поэтапно и сразу освобождаем память: пиковое потребление ОЗУ не выше, чем в v1.2.1!
      parts = await ort.InferenceSession.create(urls.parts, one); points = await ort.InferenceSession.create(urls.points, one);
      t1 = performance.now();
      for (i = 0; i < figs.length; i++) { figs[i].lost = []; figs[i].found = await search(windows(figs[i]), got, figs[i].lost); }
    }
    function known(f) { return f.found || got.some(function (g) { var x = (g.box[0] + g.box[2] / 2) * W / PW | 0, y = (g.box[1] + g.box[3] / 2) * H / PH | 0; return f.blob.x0 <= x && f.blob.x1 >= x && f.blob.y0 <= y && f.blob.y1 >= y; }); }
    if (hasHuman) {
      for (i = 0; i < figs.length; i++) { if (!known(figs[i])) { figs[i].side = await closer(figs[i], mask, got); } }
      for (i = 0; i < hints.length; i++) {                     // чат показал место, где мы лица не нашли: смотрим и туда, но верим всё равно только точкам
        var b = hints[i], bw = (b[2] - b[0]) * PW, bh = (b[3] - b[1]) * PH, mx = (b[0] + b[2]) / 2 * PW, my = (b[1] + b[3]) / 2 * PH, big = Math.max(bw, bh);
        if (!got.some(function (g) { var x = (g.box[0] + g.box[2] / 2) / PW, y = (g.box[1] + g.box[3] / 2) / PH; return x > b[0] && x < b[2] && y > b[1] && y < b[3]; })) {
          await search([[1.1, my - 0.55 * big], big > 0.4 * PH ? [0.55, b[1] * PH - 0.04 * big] : [2.4, my - 1.2 * big]].map(function (s) { return [mx - s[0] * big / 2, s[1], s[0] * big]; }), got); }
      }
      if (!got.length && some) {      // человек, похоже, есть, а фигуру целиком модель не увидела: ищем по всей картинке
        var s = Math.min(PW, PH), wide = [[(PW - s) / 2, (PH - s) / 2, s]]; if (A > 1.2) { wide.push([0, 0, s], [PW - s, 0, s]); } else if (A < 1 / 1.2) { wide.push([0, 0, s]); } await search(wide, got);
      }
      for (i = 0; i < got.length; i++) { got[i].q = await marks(got[i].box, true); got[i].box = around(got[i].q); }
      await points.release(); points = null;                   // points.onnx больше не нужен — освобождаем ~50 МБ WASM-памяти до RTMPose-s

      // Этап 2: RTMPose-s по каждой фигуре (скелет плеч/рук/бёдер/ног + якорь глаз для полуреализма и крупных планов)
      var fullPose = null;
      if (urls.pose) {
        pose = await ort.InferenceSession.create(urls.pose, one);
        for (i = 0; i < figs.length; i++) { figs[i].pose = await runPose(figs[i].x, figs[i].y, figs[i].w, figs[i].h); }
        for (i = 0; i < got.length; i++) {
          var gx = (got[i].box[0] + got[i].box[2] / 2) * W / PW | 0, gy = (got[i].box[1] + got[i].box[3] / 2) * H / PH | 0;
          var host = figs.filter(function (f) { return f.pose && f.blob.x0 <= gx && f.blob.x1 >= gx && f.blob.y0 <= gy && f.blob.y1 >= gy; })[0];
          got[i].pose = host ? host.pose : await runPose(Math.max(0, got[i].box[0] - 1.5 * got[i].box[2]), Math.max(0, got[i].box[1] - 0.5 * got[i].box[3]), Math.min(PW, 4 * got[i].box[2]), Math.min(PH, 5 * got[i].box[3]));
        }
        if (!got.length && some) { fullPose = await runPose(0, 0, PW, PH); }
        await pose.release(); pose = null;
      }

      // Этап 3: MediaPipe Face + Iris (~4 МБ всего) — спасение полуреализма/крупных планов и точная подгонка век и радужки
      if (urls.face) { face = await ort.InferenceSession.create(urls.face, one); }
      if (urls.iris) { iris = await ort.InferenceSession.create(urls.iris, one); }
      async function tryRescuePose(p, fig) {
        if (!face || !p || p[1][2] < 0.48 || p[2][2] < 0.48) { return false; }
        var pL = p[1][0] < p[2][0] ? p[1] : p[2], pR = p[1][0] < p[2][0] ? p[2] : p[1];
        var ex = (pL[0] + pR[0]) / 2, ey = (pL[1] + pR[1]) / 2, ed = Math.hypot(pR[0] - pL[0], pR[1] - pL[1]);
        var pAng = Math.atan2(pR[1] - pL[1], pR[0] - pL[0]);
        if (ed < 0.035 * PH) { return false; }
        var noseDy = p[0][2] > 0.42 ? Math.abs(p[0][1] - ey) : 0, side = Math.max(ed * 3.8, noseDy * 5.2);
        var mp = await refineFace(ex, ey + 0.28 * ed, side, pAng);
        if (!mp || mp.score < 2.2 || mpEyeSpan(mp.pts) < 0.04 * PH || eyeContrast(mp.pts) < 35) { return false; }
        var q = mpTo28(mp.pts), box = around(q);
        if (got.some(function (g) { return Math.hypot(g.box[0] - box[0], g.box[1] - box[1]) < 0.5 * Math.max(g.box[3], box[3]); })) { return false; }
        got.push({ q: q, box: box, sure: near(0.55 + mp.score / 25, 0.65, 0.96), mp: mp, mpOnly: true, pose: p });
        if (fig) { fig.found = true; }
        return true;
      }
      for (i = 0; i < figs.length; i++) { if (!known(figs[i])) { await tryRescuePose(figs[i].pose, figs[i]); } }
      if (!got.length && fullPose) { await tryRescuePose(fullPose, null); }
      for (i = 0; i < got.length; i++) {
        if (!got[i].mpOnly && face) {
          var gb = got[i].box, ms = Math.max(gb[2], gb[3]) * 1.48;
          var lE = middle(got[i].q, 11, 17), rE = middle(got[i].q, 17, 23), qAng = Math.atan2(rE[1] - lE[1], rE[0] - lE[0]);
          var mp = await refineFace(gb[0] + gb[2] / 2, gb[1] + gb[3] * 0.48, ms, qAng);
          if (mp && mp.score > 1.8 && mpAgreePoints(mp.pts, got[i].q)) { got[i].mp = mp; }
        }
      }
    }
    var t2 = performance.now(), maps = { sum: [0, 1, 2].map(function () { return new Float32Array(N); }), all: new Float32Array(N) }, list = [], cells = [];
    for (i = 0; i < got.length; i++) {
      await dress(got[i], maps, mask);
      var h = lend(head(got[i]), figure, mask, maps);
      // компактная геометрия губ [cx, cy, halfW, halfH] в локальных осях лица для живой микромимики (+0 МБ)
      if (got[i].mp) {
        var mpP = got[i].mp.pts, cm = Math.cos(h.turn), sm = Math.sin(h.turn);
        var locM = function (p) { var x = p[0] / PH - h.at[0], y = p[1] / PH - h.at[1]; return [(cm * x + sm * y) / h.size, (cm * y - sm * x) / h.size]; };
        var mL = locM(mpP[61]), mR = locM(mpP[291]), mU = locM(mpP[0]), mD = locM(mpP[17]), mIn = locM(mpP[13]), mLo = locM(mpP[14]);
        var mcx = (mL[0] + mR[0]) / 2, mcy = (mIn[1] + mLo[1]) / 2, mw = Math.abs(mR[0] - mL[0]) / 2, mh = Math.max(0.04, Math.abs(mD[1] - mU[1]) / 2);
        if (mw > 0.08 && mw < 0.55 && mcy > 0.15 && mcy < 1.1) { h.mouth = [mcx, mcy, mw, mh]; }
      } else if (h.z && h.z[24][2] >= 0.55 && h.z[25][2] >= 0.55 && h.z[26][2] >= 0.55 && h.z[27][2] >= 0.55) {
        var mcx2 = (h.z[24][0] + h.z[26][0]) / 2, mcy2 = (h.z[25][1] + h.z[27][1]) / 2, mw2 = Math.abs(h.z[26][0] - h.z[24][0]) / 2, mh2 = Math.max(0.04, Math.abs(h.z[27][1] - h.z[25][1]) / 2);
        if (mw2 > 0.08 && mw2 < 0.55 && mcy2 > 0.15 && mcy2 < 1.1) { h.mouth = [mcx2, mcy2, mw2, mh2]; }
      }
      h.pose = extractPose(got[i].pose, h);
      body(h, mask);
      var rawEyes = [];
      for (var ei = 0; ei < 2; ei++) {
        var ePT = got[i].mpOnly ? null : eye(h.z, ei ? 17 : 11, h, got[i].paint);
        var eMP = got[i].mp ? await mpEye(h, got[i].mp.pts, ei === 1) : null;
        var ef = fuseEye(ePT, eMP, got[i].mp ? got[i].mp.score : 0);
        if (ef) { ef.mpOnly = !!got[i].mpOnly; rawEyes.push(ef); }
      }
      if (rawEyes.length === 2) { rawEyes.forEach(function (e, k) { var o = rawEyes[1 - k]; if (e.occluded && !o.occluded) { e.up = Math.max(e.up, 0.8 * o.up); e.down = Math.max(e.down, 0.8 * o.down); } }); }
      h.eyes = rawEyes.map(function (e) { return measure(h, e, got[i].paint); }).filter(Boolean);
      var aside = h.eyes.length ? h.eyes.reduce(function (sum, e) { return sum + e.at / h.eyes.length; }, 0) : 0; aside = aside < 0 ? Math.min(0, aside + 0.06) : Math.max(0, aside - 0.06);      // насколько нарисованный взгляд отведён в сторону. Чуть-чуть бывает и у того, кто смотрит прямо на нас
      h.eyes = h.eyes.map(function (e) { e.numbers[12] = near(aside, -0.12, 0.12); e.numbers[20] = cells.length; cells.push(e.cells[0], e.cells[1]); return e.numbers; }); h.sure = got[i].sure; list.push(h);
    }
    var facelessFigs = [];
    for (i = 0; i < figs.length; i++) {
      if (known(figs[i])) { continue; }
      var o = figs[i].side ? await turned(figs[i].side, maps, mask) : faceless(figs[i], mask);
      o.pose = extractPose(figs[i].pose, o); if (o.pose) { body(o, mask); }
      if (o.size > 0.045) {
        if (!o.pose || figs[i].blob.list.length >= 0.025 * N) { facelessFigs.push({ fig: figs[i], entry: o, strict: !!(o.pose || figs[i].side) }); }
        list.push(o);
      }      // мельче дыхания всё равно не видно
    }
    var maxHuman = list.reduce(function (m0, h) { return Math.max(m0, h.size); }, 0);
    list.forEach(function (h) { h.parts = humanParts(h, mask, maxHuman); });
    var t3 = performance.now(); maps.sum.forEach(function (m) { for (i = 0; i < N; i++) { m[i] /= maps.all[i] || 1; } });
    if (parts) { await parts.release(); parts = null; }
    if (face) { await face.release(); face = null; }
    if (iris) { await iris.release(); iris = null; }

    // Этап 4: животные (RTMPose-m AP-10K, 17 суставов) — по маске ADE20K (126), по подсказкам чата, по «бесхозной» части маски figure (если зверь слился плечом с человеком) и для безликих фигур
    var hintAnimalBoxes = [];
    for (i = 0; i < hints.length; i++) {
      var hb0 = hints[i], hbw = (hb0[2] - hb0[0]) * PW, hbh = (hb0[3] - hb0[1]) * PH;
      if (hbw < 0.06 * PW || hbh < 0.06 * PH) { continue; }
      var inHintHumans = list.filter(function (h) {
        var hx = h.at[0] / A, hy = h.at[1];
        return hx >= hb0[0] - 0.04 && hx <= hb0[2] + 0.04 && hy >= hb0[1] - 0.04 && hy <= hb0[3] + 0.04;
      });
      var hasStrongHuman = inHintHumans.some(function (h) { return (h.sure || 0) >= 0.68; });
      var hasAFigIn = aFigs.some(function (f) {
        var fx = (f.x + f.w / 2) / PW, fy = (f.y + f.h / 2) / PH;
        return fx >= hb0[0] - 0.05 && fx <= hb0[2] + 0.05 && fy >= hb0[1] - 0.05 && fy <= hb0[3] + 0.05;
      });
      if (hasStrongHuman || hasAFigIn) { continue; }
      var cand = { x: hb0[0] * PW, y: hb0[1] * PH, w: hbw, h: hbh, fromHint: true, weakHumans: inHintHumans };
      var dup = hintAnimalBoxes.findIndex(function (prev) {
        var ix = Math.min(prev.x + prev.w, cand.x + cand.w) - Math.max(prev.x, cand.x);
        var iy = Math.min(prev.y + prev.h, cand.y + cand.h) - Math.max(prev.y, cand.y);
        return ix > 0 && iy > 0 && ix * iy > 0.35 * Math.min(prev.w * prev.h, cand.w * cand.h);
      });
      if (dup >= 0) { if (cand.w * cand.h > hintAnimalBoxes[dup].w * hintAnimalBoxes[dup].h) { hintAnimalBoxes[dup] = cand; } }
      else if (hintAnimalBoxes.length < 2) { hintAnimalBoxes.push(cand); }
    }
    function boxCovered(box, existing) {
      return existing.some(function (f) {
        var ix = Math.min(f.x + f.w, box.x + box.w) - Math.max(f.x, box.x), iy = Math.min(f.y + f.h, box.y + box.h) - Math.max(f.y, box.y);
        return ix > 0 && iy > 0 && ix * iy > 0.35 * Math.min(f.w * f.h, box.w * box.h);
      });
    }
    // Если зверь стоит вплотную к человеку и seg.onnx слил их в один блоб person — вычитаем области найденных людей и проверяем крупный остаток
    var unownedAnimalBoxes = [];
    if (list.length) {
      var unowned = mask.slice();
      list.forEach(function (h) {
        var u = h.size, dx = h.down[0], dy = h.down[1], nx = h.root[0], ny = h.root[1];
        var half = Math.max(1.25, h.body[1] * 1.15), low = h.body[2] + 0.65;
        var bones = [];
        if (h.pose && h.pose.length >= 12) {
          [[0, 2], [2, 4], [1, 3], [3, 5], [6, 8], [8, 10], [7, 9], [9, 11], [0, 6], [1, 7]].forEach(function (pr) {
            var p0 = h.pose[pr[0]], p1 = h.pose[pr[1]];
            if (p0[2] > 0.25 && p1[2] > 0.25) { bones.push([p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1]]); }
          });
        }
        for (var idx = 0; idx < N; idx++) {
          if (!unowned[idx]) { continue; }
          var gx = (idx % W + 0.5) / W * A, gy = ((idx / W | 0) + 0.5) / H;
          if (Math.hypot(gx - h.at[0], gy - h.at[1]) < 1.35 * u) { unowned[idx] = 0; continue; }
          var qx = gx - nx, qy = gy - ny, t = (qx * dx + qy * dy) / u, s = (qx * dy - qy * dx) / u;
          if (t >= -0.4 && t <= low && Math.abs(s) <= half) { unowned[idx] = 0; continue; }
          for (var bi = 0; bi < bones.length; bi++) {
            var b0 = bones[bi], l2 = b0[2] * b0[2] + b0[3] * b0[3] || 1e-6;
            var bt = Math.max(0, Math.min(1, ((gx - b0[0]) * b0[2] + (gy - b0[1]) * b0[3]) / l2));
            if (Math.hypot(gx - (b0[0] + b0[2] * bt), gy - (b0[1] + b0[3] * bt)) < 0.60 * u) { unowned[idx] = 0; break; }
          }
        }
      });
      figures(unowned).forEach(function (uf) {
        if (uf.blob.list.length < 0.035 * N || uf.w < 0.10 * PW || uf.h < 0.14 * PH) { return; }
        if (!boxCovered(uf, aFigs.concat(hintAnimalBoxes)) && unownedAnimalBoxes.length < 2) { unownedAnimalBoxes.push(uf); }
      });
    }
    // Слабые пики класса animal (14–49%) вне маски людей — подстраховка оффлайн-режима, если ADE20K не дотянул до 50%
    var softAnimalBoxes = [];
    if (!aFigs.length && animalFig) {
      var aLoose = new Uint8Array(N);
      for (i = 0; i < N; i++) { aLoose[i] = animalFig[i] > 0.14 && !mask[i] ? 1 : 0; }
      figures(aLoose).forEach(function (sf) {
        if (sf.blob.list.length < 0.014 * N || sf.w < 0.08 * PW || sf.h < 0.10 * PH) { return; }
        var peak = 0; sf.blob.list.forEach(function (j) { if (animalFig[j] > peak) { peak = animalFig[j]; } });
        if (peak < 0.24) { return; }
        if (!boxCovered(sf, hintAnimalBoxes.concat(unownedAnimalBoxes)) && softAnimalBoxes.length < 2) { softAnimalBoxes.push(sf); }
      });
    }
    if ((aFigs.length || hintAnimalBoxes.length || unownedAnimalBoxes.length || softAnimalBoxes.length || facelessFigs.length) && urls.animal) {
      animal = await ort.InferenceSession.create(urls.animal, one);
      var addedAnimals = [];
      function checkAnimalBox(fb, rawA, minGood, minHead, minBody, ignoreList, minFace2) {
        if (!rawA) { return null; }
        var goodIn = 0, bodyStrong = 0, faceStrong = 0, mx = 0.15 * fb.w, my = 0.15 * fb.h, k;
        for (k = 0; k < rawA.length; k++) {
          var inside = rawA[k][0] >= fb.x - mx && rawA[k][0] <= fb.x + fb.w + mx && rawA[k][1] >= fb.y - my && rawA[k][1] <= fb.y + fb.h + my;
          if (rawA[k][2] > 0.35 && inside) { goodIn++; }
          if (k >= 4 && rawA[k][2] > 0.70 && inside) { bodyStrong++; }
          if (k < 3 && rawA[k][2] > 0.65 && inside) { faceStrong++; }
        }
        var headBest = Math.max(rawA[0][2], rawA[1][2], rawA[2][2], rawA[3][2]);
        if (goodIn < minGood || headBest < minHead || bodyStrong < (minBody || 0) || (minFace2 && faceStrong < minFace2)) { return null; }
        var a0 = makeAnimal(fb, rawA);
        if (a0.size <= 0.05) { return null; }
        if (list.some(function (h) { return (!ignoreList || ignoreList.indexOf(h) < 0) && (h.eyes.length || h.pose) && Math.hypot(a0.at[0] - h.at[0], a0.at[1] - h.at[1]) < 0.60 * Math.max(a0.size, h.size); })) { return null; }
        return a0;
      }
      function dupAnimal(ani0) {
        return addedAnimals.some(function (a) { return Math.hypot(a.ani.at[0] - ani0.at[0], a.ani.at[1] - ani0.at[1]) < 0.55 * Math.max(a.ani.size, ani0.size); });
      }
      for (i = 0; i < aFigs.length; i++) {
        var rawA = await runAnimal(aFigs[i].x, aFigs[i].y, aFigs[i].w, aFigs[i].h);
        var ani = makeAnimal(aFigs[i], rawA);
        if (ani.size > 0.05) {
          addedAnimals.push({ ani: ani, fig: aFigs[i] });
          aFigs[i].blob.list.forEach(function (idx) { figure[idx] = Math.max(figure[idx], animalFig[idx] > 0.5 ? animalFig[idx] : Math.min(1, animalFig[idx] * 2.2)); });
        }
      }
      for (i = 0; i < hintAnimalBoxes.length; i++) {
        var hb = hintAnimalBoxes[i], rawH = await runAnimal(hb.x, hb.y, hb.w, hb.h), weak = hb.weakHumans && hb.weakHumans.length ? hb.weakHumans : null;
        var aniH = checkAnimalBox(hb, rawH, weak ? 6 : 4, weak ? 1.20 : 0.50, weak ? 3 : 0, weak);
        if (aniH && !dupAnimal(aniH)) {
          if (weak) { weak.forEach(function (wh) { var wi = list.indexOf(wh); if (wi >= 0) { list.splice(wi, 1); } }); }
          addedAnimals.push({ ani: aniH, fig: hb });
        }
      }
      for (i = 0; i < unownedAnimalBoxes.length; i++) {
        var ub = unownedAnimalBoxes[i], rawU = await runAnimal(ub.x, ub.y, ub.w, ub.h);
        var aniU = checkAnimalBox(ub, rawU, 7, 1.05, 3, null, 2);
        if (aniU && !dupAnimal(aniU)) {
          addedAnimals.push({ ani: aniU, fig: ub });
        }
      }
      for (i = 0; i < softAnimalBoxes.length; i++) {
        var sb = softAnimalBoxes[i], rawS = await runAnimal(sb.x, sb.y, sb.w, sb.h);
        var aniS = checkAnimalBox(sb, rawS, 6, 0.85, 2, null, 2);
        if (aniS && !dupAnimal(aniS)) {
          addedAnimals.push({ ani: aniS, fig: sb });
          sb.blob.list.forEach(function (idx) { figure[idx] = Math.max(figure[idx], Math.min(1, animalFig[idx] * 3.0)); });
        }
      }
      for (i = 0; i < facelessFigs.length; i++) {
        var ff = facelessFigs[i];
        if (addedAnimals.some(function (a) { return Math.hypot(a.ani.at[0] - ff.entry.at[0], a.ani.at[1] - ff.entry.at[1]) < 0.8 * Math.max(a.ani.size, ff.entry.size); })) { continue; }
        var rawF = await runAnimal(ff.fig.x, ff.fig.y, ff.fig.w, ff.fig.h);
        var aniF = checkAnimalBox(ff.fig, rawF, ff.strict ? 7 : 6, ff.strict ? 1.05 : 0.85, ff.strict ? 3 : 2, [ff.entry], ff.strict ? 2 : 0);
        if (aniF && Math.max(rawF[0][2], rawF[1][2], rawF[2][2]) > (ff.strict ? 1.05 : 0.85)) {
          var idxL = list.indexOf(ff.entry);
          if (idxL >= 0) { list.splice(idxL, 1); }
          addedAnimals.push({ ani: aniF, fig: ff.fig });
        }
      }
      if (addedAnimals.length) {
        // убираем мелкие ложные «безликие» фрагменты человека, которые модель приписала голове/ушам животного
        list = list.filter(function (h) {
          if (h.eyes.length || h.pose) { return true; }
          return !addedAnimals.some(function (a) {
            var fb = a.fig;
            return h.at[0] * PH >= fb.x - 0.35 * fb.w && h.at[0] * PH <= fb.x + 1.35 * fb.w && h.at[1] * PH >= fb.y - 0.35 * fb.h && h.at[1] * PH <= fb.y + 1.35 * fb.h;
          });
        });
        addedAnimals.forEach(function (a) {
          var bx0 = a.fig.x / PW, by0 = a.fig.y / PH, bx1 = (a.fig.x + a.fig.w) / PW, by1 = (a.fig.y + a.fig.h) / PH;
          if (a.ani.pose) {
            a.ani.pose.forEach(function (kp) {
              if (kp[2] > 0.35) {
                var kx = kp[0] / A, ky = kp[1];
                bx0 = Math.min(bx0, kx - 0.04); bx1 = Math.max(bx1, kx + 0.04);
                by0 = Math.min(by0, ky - 0.04); by1 = Math.max(by1, ky + 0.04);
              }
            });
          }
          a.ani.box = [Math.max(0, bx0), Math.max(0, by0), Math.min(1, bx1), Math.min(1, by1)];
          list.push(a.ani);
        });
      }
      await animal.release(); animal = null;
    }
    list.forEach(function (h) {
      if (h.box) { return; }
      var u = h.size, cx = h.at[0] / A, cy = h.at[1], rx = h.root[0] / A, ry = h.root[1];
      var halfX = Math.max(1.1, h.body[1] * 1.15) * u / A, lowY = h.body[2] * u;
      var bx0 = Math.min(cx - 1.1 * u / A, rx - halfX), bx1 = Math.max(cx + 1.1 * u / A, rx + halfX);
      var by0 = cy - 1.2 * u, by1 = Math.max(cy + 1.2 * u, ry + lowY + 0.25 * u);
      if (h.pose) {
        h.pose.forEach(function (kp) {
          if (kp[2] > 0.30) {
            var kx = kp[0] / A, ky = kp[1];
            bx0 = Math.min(bx0, kx - 0.05); bx1 = Math.max(bx1, kx + 0.05);
            by0 = Math.min(by0, ky - 0.04); by1 = Math.max(by1, ky + 0.05);
          }
        });
      }
      h.box = [Math.max(0, bx0), Math.max(0, by0), Math.min(1, bx1), Math.min(1, by1)];
    });

    var ts = cells.length ? Math.min(96, Math.floor(W / cells.length), Math.floor(H / 2)) : 32; ts -= ts % 2; ts = Math.max(32, ts);
    var cv = document.createElement('canvas'), g, d; cv.width = W; cv.height = 2 * H + ts; g = cv.getContext('2d'); g.fillRect(0, 0, W, 2 * H + ts); d = g.createImageData(W, 2 * H);      // карты для masks.js: фигура, волосы и одежда, под ними кожа и где смотрели, а в самом низу по две карты (ts×ts) на глаз
    for (i = 0; i < N; i++) { [figure[i], maps.sum[0][i], maps.sum[1][i], 1].forEach(function (v, k) { d.data[4 * i + k] = 255 * v; }); [maps.sum[2][i], maps.all[i] > 0 ? 1 : 0, 0, 1].forEach(function (v, k) { d.data[4 * (N + i) + k] = 255 * v; }); }
    list.forEach(function (h) { h.hair = !h.animal && !!(h.z || h.side) && hairy(h, maps.sum); }); g.putImageData(d, 0, 0); cells.forEach(function (c, i) { g.drawImage(shrinkTile(c, ts), ts * i, 2 * H); }); list.forEach(function (h) { delete h.z; });
    return { people: list, maps: cv.toDataURL('image/png'), ran: ran, ms: { load: Math.round(t1 - t0), find: Math.round(t2 - t1), dress: Math.round(t3 - t2) } };
  };
})();
