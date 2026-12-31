/* Animated Wall: движок живых картинок.
   Двигает саму картинку, а не рисует поверх неё: рябь смещает настоящую воду, облака плывут, языки огня растут из
   углей на картинке, дождь идёт только за стеклом. Что где находится, говорит разметка SCENE. Всё считает видеокарта
   одним проходом, процессор почти свободен. */
(function () {
  'use strict';
  var MOST = 12, FX = SCENE.effects.slice(0, MOST), A = 16 / 9, MW = 640, MH = 360;
  var canvas = document.getElementById('c');
  var gl = canvas.getContext('webgl2', { alpha: false, antialias: false, powerPreference: 'low-power' });
  canvas.style.visibility = 'hidden';                        // под canvas лежит сама картинка: её и видно до первого кадра
  if (!gl) { return; }                                       // видеокарта так не умеет: останется картинка

  // ---- настройки и звук ----
  var props = JSON.parse(document.getElementById('aw-settings').textContent).properties, s = {}, name;
  for (name in props) { s[name] = props[name].value; }
  var heard = 0, bass = 0, paused = false, time = 40, eyeTime = 40, last = 0;
  window.livelyPropertyListener = function (key, value) {
    if (!(key in s)) { return; } var was = s[key]; s[key] = value; if (resting) { still(); }
    if (was !== value) { souls.forEach(function (o) { if (o.blink && key === 'fx' + (o.blink.i + 1) && o.wink - eyeTime > 0.3 && !(eyeTime - o.asked < 1)) { o.wink = eyeTime + 0.1; o.dur = 1; o.asked = eyeTime; } }); }      // сдвинули «Моргание»: сразу видно, что оно делает
  };
  window.livelyAudioListener = function (bands) {
    var sum = 0, i;
    for (i = 0; i < 10; i++) { sum += bands[i] || 0; }
    heard = Math.max(heard, Math.min(1, sum / 10));
  };
  window.livelyWallpaperPlaybackChanged = function (text) {
    var was = paused;
    paused = !!JSON.parse(text).IsPaused;
    if (was && !paused) { rewind(10800); last = performance.now(); next(); }
  };
  // Видеокарта помнит время только с семью знаками: через несколько суток дождь пошёл бы рывками. Поэтому часы отматываем, лучше всего пока обоев никто не видит
  function rewind(limit) {
    var back = time - 40; if (time < limit) { return; }
    time = 40; var eBack = eyeTime - 40; eyeTime = 40; stirred -= eBack; souls.forEach(function (o) { o.until -= eBack; o.wink -= eBack; o.asked -= eBack; });
  }

  // ---- общая часть шейдера ----
  function f(x) { x = Number(x); if (!isFinite(x)) { x = 0; } return x === Math.floor(x) ? x + '.' : String(+x.toFixed(5)); }
  function v2(x, y) { return 'vec2(' + f(x) + ', ' + f(y) + ')'; }
  function v3(hex) { return 'vec3(' + [1, 3, 5].map(function (i) { return f(parseInt(hex.substr(i, 2), 16) / 255); }).join(', ') + ')'; }
  function common() {
    var hasD = depthLayer > 0, hasDB = depthBackLayer > 0;
    return ['#version 300 es', 'precision highp float; precision highp sampler2DArray;',
    'uniform sampler2D P, N, M0, M1, M2, Z; uniform sampler2DArray F; uniform vec2 R, breath, cam; uniform vec4 LOOK[6], BODY[4], PHYS, SWAY; uniform float T, Te, L, K[' + MOST + '], G[' + MOST + '], SHUT[3], juice, beat, depthK, lowQ, haze, tall; out vec4 O;',
    'const float A = ' + f(A) + ';',
    'vec3 pic(vec2 u) { return textureLod(P, u, L).rgb; }',
    'vec3 lod(vec2 u, float l) { return textureLod(P, u, l).rgb; }',
    'vec3 fill(vec2 u, float n) { return textureLod(F, vec3(clamp(u, .002, .998), n), 0.).rgb; }',
    'vec3 soft(vec2 u) { return fill(u, 0.); }', 'vec3 wide(vec2 u) { return fill(u, 1.); }',
    'float lum(vec3 c) { return dot(c, vec3(.3, .59, .11)); }',
    hasD ? 'vec3 dSample(vec2 u) { return textureLod(F, vec3(clamp(u, .002, .998), ' + f(depthLayer) + '), 0.).rgb; }' : 'vec3 dSample(vec2 u) { return vec3(.5, .5, .5); }',
    hasD ? 'vec3 dNormal(vec2 u) { vec2 n = dSample(u).gb * 2. - 1.; return normalize(vec3(n, .35)); }' : 'vec3 dNormal(vec2 u) { return vec3(0., 0., 1.); }',
    hasD ? 'float depthOcc(vec2 u, float zL) { return mix(1., smoothstep(zL + .12, zL - .06, dSample(u).r), clamp(depthK * 1.15, 0., 1.)); }' : 'float depthOcc(vec2 u, float zL) { return 1.; }',
    hasD ? 'vec3 parallax(vec2 u0, out vec2 uOut) { if (depthK < .002) { uOut = u0; return pic(u0); } vec2 zU = .5 + (u0 - .5) / (1. + depthK * .030); if (lowQ > .5) { float d0 = dSample(zU).r; uOut = zU - cam * (d0 - .45) * depthK * .018; return pic(uOut); } vec2 off = cam * depthK * .020; float s = 1., up = 1., far = 1.;' +
      ' for (int i = 0; i < 9; i++) { s = 1. - float(i) * .125; float cd = dSample(zU - off * (s - .45)).r; if (cd >= s) { break; } far = min(far, cd); up = s; }' +      // от ближнего к дальнему: на чём взгляд остановится первым
      ' for (int i = 0; i < 4; i++) { float md = .5 * (up + s); if (dSample(zU - off * (md - .45)).r >= md) { s = md; } else { up = md; } } uOut = zU - off * (s - .45); vec3 c = pic(uOut);' +
      (hasDB ? ' float len = length(off), gap = smoothstep(.04, .1, dSample(uOut + off / max(len, 1e-5) * .0035).r - s) * smoothstep(0., .002, len); if (gap > 0.) { uOut = mix(uOut, zU - off * (far - .45), gap); c = mix(c, fill(zU - off * (far - .45), ' + f(depthBackLayer) + '), gap); }' : '') +      // открылось то, что было за ближним: его дорисовал masks.js
      ' return c; }' : 'vec3 parallax(vec2 u0, out vec2 uOut) { uOut = u0; return pic(u0); }',
    '#define FINE min(1080., tall * 1.6)',                    // высота экрана в точках: по ней размер капель и снежинок, чтобы на мелкой картинке они не пропадали
    'vec4 h4(vec2 q) { return texelFetch(N, ivec2(floor(q)) & 255, 0); }',      // целые числа тут заметно дешевле дробного остатка, а снег и туман спрашивают это десятки раз на точку
    'float n1(vec2 q) { vec2 i = floor(q), t = fract(q); t = t * t * t * (t * (t * 6. - 15.) + 10.); return textureLod(N, (i + t + .5) / 256., 0.).r; }',
    'float fbm(vec2 q) { float a = .5, r = 0.; for (int i = 0; i < 4; i++) { r += a * n1(q); q = mat2(.8, .6, -.6, .8) * q * 2.03 + 17.3; a *= .5; } return r / .9375; }',
    'float fbm2(vec2 q) { return n1(q) * .667 + n1(mat2(.8, .6, -.6, .8) * q * 2.03 + 17.3) * .333; }',      // вдвое легче: там, где мелочей всё равно не видно
    'vec2 place(vec2 s) { vec2 u = vec2(s.x, 1. - s.y); float ra = R.x / R.y; if (ra > A) { u.y = .5 + (u.y - .5) * A / ra; } else { u.x = .5 + (u.x - .5) * ra / A; } return u; }',      // картинка на весь экран, лишнее по краям обрезано
    'vec2 back(vec2 d) { float ra = R.x / R.y; return vec2(d.x * max(A / ra, 1.), -d.y * max(ra / A, 1.)); }',      // сдвиг на картинке, пересчитанный обратно в экран
    // цвет: свечение ярких мест, насыщенность тусклого, глубже тени, чуть темнее по краям (+ мягкий отклик сцены на бит при включённой «Под музыку»)
    'vec4 look(vec3 c, vec2 u, vec2 s) { if (haze > .5) { vec3 b = textureLod(Z, s, 0.).rgb; c += b * (.10 + .72 * juice + .42 * beat) * (1. - min(c, 1.) * .52); c /= 1. + max(c - 1., 0.) * .55; } else { vec3 b = soft(u) * .55 + wide(u) * .45; c += max(b - .18, 0.) * (.5 * juice + .32 * beat) * (1. - c * .6); } float l = lum(c), sat = max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b)); c = mix(vec3(l), c, 1. + (juice * .38 + beat * .14) * (1. - sat));' +
      'c = clamp(c, 0., 1.); c = mix(c, c * c * (3. - 2. * c), juice * .3 + beat * .08); vec2 e = s - .5; c *= 1. - juice * .5 * dot(e, e) + beat * .09 * (1. - dot(e, e) * 1.4); return vec4(clamp(c, 0., 1.) + (h4(gl_FragCoord.xy).r - .5) / 255., 1.); }',
    // мерцание: у каждого места свой ритм, у соседних он перетекает один в другой. Умножать время на шум нельзя: чем дольше идут обои, тем мельче от этого рябь
    'float pulse(vec2 q, float slow, float more) { vec2 i = floor(q), t = fract(q); t = t * t * t * (t * (t * 6. - 15.) + 10.); vec4 a = h4(i), b = h4(i + vec2(1., 0.)), c = h4(i + vec2(0., 1.)), d = h4(i + 1.);' +
      'vec4 r = sin(T * (slow + more * vec4(a.x, b.x, c.x, d.x)) + 6.283 * vec4(a.y, b.y, c.y, d.y)); return mix(mix(r.x, r.y, t.x), mix(r.z, r.w, t.x), t.y); }',
    'float flick(float k) { return (n1(vec2(T * 2.3, k)) - .5) * 1.1 + (n1(vec2(T * 6.1, k + 40.)) - .5) * .6 + (n1(vec2(T * .5, k + 80.)) - .5) * .7; }'
    ].join('\n');
  }
  // Картинка внутри своей области. За краем области вместо чужого (скалы, луны, человека) продолжение самой области
  function own(e) {
    if (e.type === 'sway' || e.type === 'twinkle') { return ''; }
    if (e.type === 'clouds') { return 'uniform sampler2D S' + e.i + ';\nvec3 sky' + e.i + '(vec2 u) { return textureLod(S' + e.i + ', (u - ' + v2(e.cut[0], e.cut[1]) + ') * ' + v2(1 / (e.cut[2] - e.cut[0]), 1 / (e.cut[3] - e.cut[1])) + ', 0.).rgb; }\n'; }
    return 'vec3 own' + e.i + '(vec2 u) { return mix(fill(u, ' + f(e.fill) + '), pic(u), smoothstep(.5, .97, textureLod(' + e.mask + 'u, 0.).' + e.part + ')); }\n' +
      // две волны сдвига сменяют друг друга: движение не кончается и не прыгает
      'vec3 flow' + e.i + '(vec2 u, vec2 v, float t) { float a = fract(t), b = fract(t + .5); return mix(own' + e.i + '(u - v * (a - .5)), own' + e.i + '(u - v * (b - .5)), abs(a * 2. - 1.)); }\n';
  }
  function away(b, dx) { return 'vec2 r = (uv - ' + v2(b[0], b[1]) + ') * vec2(A, 1.)' + (dx || '') + ';'; }

  function plume(e) {                                        // где поднимается пар: у чашки ноль, выше шире
    return 'float plume' + e.i + '(vec2 u) { vec2 q = (u - ' + v2(e.at[0], e.at[1]) + ') * vec2(A, 1.) / ' + f(e.size) + '; q.y = -q.y; float x = q.x / (.22 + .4 * max(q.y, 0.)); return smoothstep(.02, .3, q.y) * smoothstep(1.4, .8, q.y) * exp(-x * x); }\n';
  }

  // ---- вещи, которых на картинке не было: лепестки, листья, птицы, пузыри. own: свои цвета, big: крупность, sway: как сильно
  // качается, glow: светится ли сама, way: куда летит, если человек не сказал, some: сколько их обычно, far: насколько мелкие самые
  // дальние. Просьба меняет color, amount, scale, speed и dir ----
  var DOWN = [0.18, 1], UP = [0.08, -1], AROUND = [0.12, 0.05], THINGS = {
    petal: { own: ['#FFD3DF', '#F59DB8'], big: 0.85, sway: 6, way: DOWN }, leaf: { own: ['#E08A2C', '#B5401F'], big: 1.1, sway: 8, way: DOWN },
    feather: { own: ['#FFFFFF', '#E6ECF5'], big: 1.25, sway: 9, way: DOWN }, confetti: { own: ['#FFFFFF', '#FFFFFF'], big: 0.55, sway: 7, way: DOWN, some: 1.4 },
    heart: { own: ['#FF4D6D', '#FF8FA3'], big: 0.8, sway: 5, way: UP }, bubble: { own: ['#FFFFFF', '#FFFFFF'], big: 1.1, sway: 6, way: UP },
    spark: { own: ['#FFB24D', '#FF7A2C'], big: 0.34, sway: 7, glow: 8, way: UP, some: 1.6 }, dust: { own: ['#FFF1D6', '#FFFFFF'], big: 0.28, sway: 6, glow: 2, way: AROUND },
    star: { own: ['#FFF6D8', '#CFE4FF'], big: 0.6, sway: 3, glow: 5, way: AROUND }, butterfly: { own: ['#FFB347', '#5BB8FF'], big: 0.9, sway: 9, way: AROUND, some: 0.45, far: 0.8 },
    bird: { own: ['#E3EAF2', '#F6F9FC'], big: 1.15, sway: 2, way: [1, -0.04], far: 0.5 }
  };
  // ---- живой человек: дышит, поворачивает голову, смотрит за мышкой и моргает ----
  // Место каждой точки лица считаем в его собственных осях: начало в середине головы, x вдоль глаз, единица примерно от бровей до подбородка. Поэтому наклон головы и её размер ничего не меняют
  function axes(h) { var a = h.turn || 0, c = Math.cos(a), n = Math.sin(a); return { m: 'mat2(' + [c, -n, n, c].map(f).join(', ') + ')', at: v2(h.at[0] * A, h.at[1]), u: f(h.size) }; }
  function face(h, code) { var x = axes(h); return '{ vec2 z = ' + x.m + ' * ((uv + d) * vec2(A, 1.) - ' + x.at + ') / ' + x.u + ', w = z; if (abs(z.x) < 2.3 && abs(z.y) < 2.6) { ' + code + ' d += (z - w) * ' + x.m + ' * ' + x.u + ' / vec2(A, 1.); } }'; }
  function each(e, fn) { return (e.people || []).map(function (h) { return h.eyes && h.eyes.length ? face(h, fn(h, h.soul)) : ''; }).join(' '); }
  // Глаза: взгляд двигает радужку без нарезки и двоения (монотонный сдвиг белка и жёсткий перенос радужки),
  // моргание плавно тянет настоящую кожу и ресницы верхнего века до брови, а чёлка поверх глаза остаётся неподвижной
  function eyes() {
    if (!souls.some(function (o) { return o.see.length; })) { return 'vec3 eyes(vec3 c, vec2 u) { return c; }\n'; }
    var ts = patchTile, pad = 0.5 / ts, hasV2 = souls.some(function (o) { return o.see.some(function (e) { return e.length >= 27; }); }), hasOld = souls.some(function (o) { return o.see.some(function (e) { return e.length < 27; }); });
    var defs = [
      'struct Eye { float s, top, low; }; Eye open(vec2 q, vec4 a, vec4 g) { Eye e; e.s = (q.x - a.x) / (a.z - a.x); float l = mix(a.y, a.w, e.s), h = max(4. * e.s * (1. - e.s), 0.); e.top = l - g.x * pow(h, g.z); e.low = l + g.y * pow(h, g.w); return e; }',      // a: уголки, g: сколько вверх и вниз от линии между ними и насколько каждая дуга полная
      'vec3 graft(vec2 z, vec4 p, float n) { vec2 q = clamp((z - p.xy) / p.z + .5, ' + f(pad) + ', ' + f(1 - pad) + ') * ' + f(ts) + '; return textureLod(F, vec3((q.x + (p.w + n) * ' + f(ts) + ') / ' + f(MW) + ', q.y / ' + f(MH) + ', ' + f(patches) + '), 0.).rgb; }',
      'vec3 at(vec2 z, mat2 M, vec3 h) { return from((h.xy + z * M * h.z) / vec2(A, 1.)); }'
    ];
    if (hasV2) {
      defs.push(
        'float eyeArc(float s, float p, float al) { if (s <= 0. || s >= 1.) { return 0.; } float u = pow(s, al); return pow(max(4. * u * (1. - u), 1e-7), p); }\n' +
        'vec3 eyeAnim(vec3 c, vec2 z, mat2 M, vec3 h, vec4 a, vec4 g, vec2 b, vec4 ir, vec4 p, vec3 br, vec3 sc, vec2 sk, vec2 to, float shut) {' +
          ' float w = a.z - a.x, all = g.x + g.y; if (shut < .002 && length(to) < .001 * w) { return c; }' +
          ' float s = (z.x - a.x) / w; if (s < -.35 || s > 1.35) { return c; }' +
          ' float l0 = mix(a.y, a.w, s), brMin = min(br.x, min(br.y, br.z)); if (z.y < min(l0 - g.x - 1.2 * all, brMin - .45 * all) || z.y > l0 + g.y + .95 * all) { return c; }' +
          ' float scC = clamp(s, 0., 1.), k = max(4. * s * (1. - s), 0.), oTop = l0 - g.x * eyeArc(s, g.z, sk.x), oLow = l0 + g.y * eyeArc(s, g.w, sk.y);' +
          ' float oTopSm = l0 - g.x * (.14 * eyeArc(s - .11, g.z, sk.x) + .22 * eyeArc(s - .055, g.z, sk.x) + .28 * eyeArc(s, g.z, sk.x) + .22 * eyeArc(s + .055, g.z, sk.x) + .14 * eyeArc(s + .11, g.z, sk.x));' +
          ' float oTopUp = mix(oTop, min(oTop, oTopSm), smoothstep(0., .15, shut));' +
          ' float bu = clamp((s - .5) / .4, -1.25, 1.25), ceilY = min(br.y + .5 * (br.z - br.x) * bu + .5 * (br.x + br.z - 2. * br.y) * bu * bu, oTopUp - .14 * all);' +
          ' float meetBase = min(oLow, max(mix(oTop, oLow, .84), l0 + g.y * .78 * eyeArc(s, max(g.w, .85), sk.y)));' +
          ' float shutUp = max(shut, clamp(to.y / max(meetBase - oTop, .22 * all) * .72, 0., .16)), shutDn = shut;' +
          ' float cornerDip = .07 * all * smoothstep(-.26, .04, s) * smoothstep(1.26, .96, s) * (1. - smoothstep(0., .32, k)) * smoothstep(0., .25, shut);' +
          ' float meet = meetBase + cornerDip;' +
          ' float curTop = mix(oTop, meet, shutUp), curTopUp = mix(oTopUp, meet, shutUp), curLow = max(curTop, mix(oLow, meet, shutDn));' +
          ' float px = max(.022 * all, 1. / max(h.z * R.y, 1.)), gapNow = max(curLow - curTop, 0.);' +
          ' float inEye = smoothstep(curTop - px, curTop + px, z.y) * smoothstep(curLow + px, curLow - px, z.y) * smoothstep(0., .03, s) * smoothstep(1., .97, s) * smoothstep(0., 2.2 * px, gapNow);' +
          ' vec3 cEye = c;' +
          ' if (inEye > .001 && length(to) > .001 * w) {' +
            ' float sL = ir.x, sR = ir.y, dsLim = clamp(to.x / w, .02 - sL, .98 - sR), nL = sL + dsLim, nR = sR + dsLim;' +
            ' float sOrig = s < nL ? s * (sL / nL) : (s > nR ? sR + (s - nR) * ((1. - sR) / (1. - nR)) : s - dsLim);' +
            ' float lO = mix(a.y, a.w, sOrig), topO = lO - g.x * eyeArc(sOrig, g.z, sk.x), lowO = lO + g.y * eyeArc(sOrig, g.w, sk.y);' +
            ' float vEye = clamp((z.y - oTop) / max(oLow - oTop, 1e-4), 0., 1.), yScl = mix(topO, lowO, vEye), yRig = z.y - to.y + (lO - l0);' +
            ' float gapO = max(lowO - topO, 0.), pxTop = min(.045 * all, .22 * gapO), pxLow = min(.045 * all, .20 * gapO), yClp = clamp(yRig, topO + pxTop, lowO - pxLow);' +
            ' float sMid = .5 * (sL + sR), sRad = max(.5 * (sR - sL), .05), hIris = smoothstep(nL - .01, nL + .04, s) * smoothstep(nR + .01, nR - .04, s);' +
            ' float ellD = length(vec2((sOrig - sMid) / (sRad * 1.05), (yRig - ir.z) / max(ir.w * 1.08, .04 * all)));' +
            ' float mIris = graft(vec2(a.x + sOrig * w, yClp), p, 1.).g, inIris = max(hIris * smoothstep(1.22, .92, ellD), mIris * hIris);' +
            ' float yOrig = mix(yScl, yClp, inIris); vec2 q = vec2(a.x + sOrig * w, yOrig); vec3 cGaze = at(q, M, h);' +
            ' float revLow = smoothstep(0., .02 * all, -to.y) * smoothstep(lowO - pxLow, lowO + .03 * all, yRig) * smoothstep(.86, 1.12, ellD) * smoothstep(oLow - .01 * all, oLow - .09 * all, z.y) * hIris;' +
            ' cGaze = mix(cGaze, sc * (.86 + .14 * smoothstep(oLow, oLow - .24 * all, z.y)), revLow);' +
            ' float hairQ = graft(q, p, 1.).b;' +
            ' if (hairQ > .12) { float sMir = clamp(sL + sR - sOrig, .04, .96); vec2 qMir = vec2(a.x + sMir * w, yOrig); float hairMir = graft(qMir, p, 1.).b; vec3 altIris = at(qMir, M, h);' +
              ' if (hairMir > .25) { vec2 qA = vec2(a.x + clamp(sOrig - .09, sL + .03, sR - .03) * w, yOrig), qB = vec2(a.x + clamp(sOrig + .09, sL + .03, sR - .03) * w, yOrig); float hA = graft(qA, p, 1.).b, hB = graft(qB, p, 1.).b; altIris = hA < hB ? at(qA, M, h) : at(qB, M, h); hairMir = min(hA, hB); }' +
              ' vec3 auxZ = graft(z, p, 1.), cleanScl = mix(c, sc * (.72 + .28 * smoothstep(0., .28, min(s, 1. - s))), max(auxZ.g, smoothstep(.2, .6, auxZ.r))), cleanIris = mix(altIris, c, smoothstep(.25, .68, hairMir)), cleanEye = mix(cleanScl, cleanIris, inIris); cGaze = mix(cGaze, cleanEye, smoothstep(.12, .52, hairQ)); }' +
            ' float gazeKeep = smoothstep(.02, .08, s) * smoothstep(.98, .92, s); cEye = mix(c, cGaze, gazeKeep);' +
          ' }' +
          ' if (inEye > .001 && shutUp > .02) { cEye *= 1. - .22 * smoothstep(.05, .75, shutUp) * smoothstep(.14 * all, 0., z.y - curTop); }' +
          ' float seamY = mix(curTopUp, .5 * (curTop + curLow), smoothstep(-.03, .03, s) * smoothstep(1.03, .97, s)), wUp = smoothstep(seamY + px, seamY - px, z.y); vec3 cUp = c;' +
          ' if (inEye < .999 && wUp > .001 && shutUp > .002) {' +
            ' float drop = max(curTopUp - oTopUp, 0.), browDip = drop * .055, ceilNow = ceilY + browDip;' +
            ' if (z.y <= curTopUp + px && z.y >= ceilNow - .35 * all) {' +
              ' float H0 = max(oTopUp - ceilY, .08 * all), H1 = max(curTopUp - ceilNow, .08 * all), lash0 = min(mix(b.x, b.y, scC), .55 * H0), lash1 = lash0 * mix(1., .36, shutUp), ySrc = z.y, tS = 1.;' +
              ' if (z.y < ceilNow) { float tB = clamp((ceilNow - z.y) / (.35 * all), 0., 1.); ySrc = z.y - browDip * (1. - smoothstep(0., 1., tB)); }' +
              ' else { float u = clamp((curTopUp - z.y) / H1, 0., 1.), uL0 = lash0 / H0, uL1 = min(lash1 / H1, .65), origU;' +
                ' if (u <= uL1) { origU = uL0 * (u / max(uL1, 1e-4)); tS = 0.; } else { tS = (u - uL1) / max(1. - uL1, 1e-4); origU = uL0 + (1. - uL0) * mix(tS, pow(tS, .56), .65 * shutUp); }' +
                ' ySrc = oTopUp - origU * H0; }' +
              ' vec2 qUp = vec2(z.x, ySrc); cUp = at(qUp, M, h);' +
              ' if (z.y >= ceilNow) {' +
                ' vec3 auxUp = graft(qUp, p, 1.); float moveUp = smoothstep(.02 * all, .10 * all, abs(z.y - ySrc)), hairUp = mix(auxUp.r, auxUp.b, smoothstep(.05, .30, tS)) * smoothstep(.08, .28, tS) * moveUp;' +
                ' float stretch = (H1 - lash1) / max(H0 - lash0, .05 * all), needLid = smoothstep(1.35, 2.50, stretch) * smoothstep(.04, .24, tS) * smoothstep(1., .76, tS) * .80 * smoothstep(.18, .75, shutUp), lidMix = max(smoothstep(.18, .58, hairUp), needLid);' +
                ' if (lidMix > .005) { cUp = mix(cUp, graft(qUp, p, 0.), lidMix); }' +
                ' float dome = smoothstep(.15, .85, shutUp) * smoothstep(-.05, .18, s) * smoothstep(1.05, .82, s), orbHi = .065 * sin(clamp(tS, 0., 1.) * 3.14159) * smoothstep(0., .35, k), creaseSh = .11 * smoothstep(.62, .94, tS) * smoothstep(1., .92, tS), lashSh = .09 * smoothstep(.24, 0., tS);' +
                ' cUp *= 1. + dome * (orbHi - creaseSh - lashSh);' +
              ' }' +
            ' }' +
          ' }' +
          ' vec3 cLow = c;' +
          ' if (inEye < .999 && wUp < .999 && (shutDn > .002 || cornerDip > 1e-4 && shut > .002)) {' +
            ' float floorY = oLow + .65 * all; if (z.y >= curLow - px && z.y <= floorY) { float oLowSrc = oLow + .11 * all * smoothstep(.18, .80, shutDn) * smoothstep(0., .12, s) * smoothstep(1., .88, s); float tL = clamp((z.y - curLow) / max(floorY - curLow, .05 * all), 0., 1.), nasal = a.x + a.z < 0. ? 1. : -1., pullX = nasal * .018 * w * shutDn * (1. - tL) * smoothstep(-.05, .25, s) * smoothstep(1.05, .75, s); vec2 qLow = vec2(z.x - pullX, mix(oLowSrc, floorY, tL)); cLow = at(qLow, M, h); float moveLow = smoothstep(.02 * all, .08 * all, abs(z.y - qLow.y)), hairLow = graft(qLow, p, 1.).b * moveLow; if (hairLow > .15) { cLow = mix(cLow, graft(qLow, p, 0.), smoothstep(.15, .55, hairLow)); } }' +
          ' }' +
          ' vec3 cOut = mix(mix(cLow, cUp, wUp), cEye, inEye);' +
          ' float shutSeam = smoothstep(.60, .98, shut) * smoothstep(-.02, .12, s) * smoothstep(1.02, .88, s) * exp(-pow((z.y - seamY) / (.065 * all), 2.)); cOut *= 1. - .22 * shutSeam;' +
          ' float hairZ = graft(z, p, 1.).r; return mix(cOut, c, smoothstep(.2, .72, hairZ)); }'
      );
    }
    if (hasOld) {
      defs.push(
        'vec3 ball(vec3 c, vec2 z, mat2 M, vec3 h, vec4 a, vec4 g, vec4 i, vec4 p, vec2 to) { Eye e = open(z, a, g); float all = g.x + g.y, deep = min(z.y - e.top, e.low - z.y), go = min(1., length(to) / (a.z - a.x) * 40.); if (go < .01 || e.s <= 0. || e.s >= 1. || deep <= 0.) { return c; }' +
          ' go *= smoothstep(0., .07 * all, deep); c = mix(c, graft(z, p, 1.), smoothstep(1.3, 1.12, length((z - i.xy) / i.zw)) * go); vec2 q = z - to; float disc = smoothstep(1.08, .98, length((q - i.xy) / i.zw)); if (disc < .01) { return c; }' +
          ' Eye o = open(q, a, g); vec2 r = vec2(2. * i.x - q.x, q.y); Eye v = open(r, a, g); float gap = max(o.low - o.top, 0.), px = min(.07 * all, gap * .3), here = smoothstep(.02, .09, min(q.y - o.top, o.low - q.y) / all), there = smoothstep(.02, .09, min(r.y - v.top, v.low - r.y) / all);' +
          ' return mix(c, mix(mix(at(vec2(q.x, clamp(q.y, o.top + px, o.low - px)), M, h), at(r, M, h), there), at(q, M, h), here), disc * go); }',
        'vec3 lid(vec3 c, vec2 z, mat2 M, vec3 h, vec4 a, vec4 g, vec2 b, vec4 p, float shut) { Eye e = open(z, a, g); if (shut < .003 || e.s < -.2 || e.s > 1.2) { return c; } float all = g.x + g.y, l = mix(b.x, b.y, clamp(e.s, 0., 1.)), k = max(4. * e.s * (1. - e.s), 0.), o = mix(a.y, a.w, e.s), end = o + g.y * .75 * pow(k, max(g.w, .8)), edge = e.top + shut * max(end - e.top, 0.), px = .03 * all;' +
          ' float v = (e.s - .5) / 1.16 + .5, n = max(4. * v * (1. - v), 0.), wide = smoothstep(0., .3, n), up = o - g.x * pow(n, g.z) - l * wide, low = o + g.y * pow(n, g.w) + .1 * all * wide, mine = smoothstep(up - .1 * all, up + .02 * all, z.y) * smoothstep(low + .1 * all, low - .02 * all, z.y) * smoothstep(0., .2, n);' +
          ' if (mine <= 0. && (z.y < e.top - l * 1.5 || z.y > edge + px)) { return c; } vec3 s = graft(z, p, 0.); vec2 q = z - vec2(0., edge - e.top); float here = smoothstep(e.top - l, e.top - l * 1.4, z.y) * (1. - mine * smoothstep(0., .6, shut)), lash = smoothstep(e.top - l * 1.4, e.top - l, q.y);' +
          ' vec3 t = at(q, M, h) - graft(q, p, 0.), r = s + (c - s) * here + mix(t, min(t, 0.), smoothstep(0., .25, shut)) * lash; c = mix(c, s, mine * smoothstep(.35, .9, shut) * smoothstep(-px, px, z.y - mix(e.low, end, smoothstep(.35, 1., shut)))); return mix(c, clamp(r, 0., 1.), smoothstep(edge + px, edge - px, z.y)); }'
      );
    }
    return defs.join('\n') + '\nvec3 eyes(vec3 c, vec2 u) { vec2 z; mat2 M; vec3 h;\n' + souls.map(function (o) {
      if (!o.see.length || !o.gaze && !o.blink) { return ''; } var x = axes(o.whose), v4 = function (a) { return 'vec4(' + a.map(f).join(', ') + ')'; }, v3f = function (a) { return 'vec3(' + a.map(f).join(', ') + ')'; };
      return 'M = ' + x.m + '; h = vec3(' + x.at + ', ' + x.u + '); z = M * (u * vec2(A, 1.) - h.xy) / h.z; if (abs(z.x) < 1.6 && abs(z.y) < 1.3) { ' + o.see.map(function (e, n) {
        var a = v4(e.slice(0, 4)) + ', ' + v4(e.slice(4, 8)), p = v4(e.slice(17, 21));
        if (e.length >= 27) {
          return 'c = eyeAnim(c, z, M, h, ' + a + ', ' + v2(e[8], e[9]) + ', ' + v4(e.slice(13, 17)) + ', ' + p + ', ' + v3f(e.slice(21, 24)) + ', ' + v3f(e.slice(24, 27)) + ', ' + (e.length >= 29 ? v2(e[27], e[28]) : 'vec2(1.)') + ', ' + (o.gaze ? 'LOOK[' + (2 * o.n + 1) + '].' + (n ? 'zw' : 'xy') : 'vec2(0.)') + ', ' + (o.blink ? 'SHUT[' + o.n + ']' : '0.') + '); ';
        }
        return (o.gaze ? 'c = ball(c, z, M, h, ' + a + ', ' + v4(e.slice(13, 17)) + ', ' + p + ', LOOK[' + (2 * o.n + 1) + '].' + (n ? 'zw' : 'xy') + '); ' : '') + (o.blink ? 'c = lid(c, z, M, h, ' + a + ', ' + v2(e[8], e[9]) + ', ' + p + ', SHUT[' + o.n + ']); ' : '');
      }).join('') + '}\n';
    }).join('') + 'return c; }\n';
  }

  // ---- эффекты: кусок шейдера на каждый. m маска, k сила, uv место на картинке, p то же без искажения пропорций ----
  var INSIDE = ['water', 'clouds', 'fog', 'rays', 'stars', 'twinkle', 'rain', 'snow', 'glow', 'aurora', 'rainbow', 'meteors'].concat(Object.keys(THINGS));      // вне своей области не считаются совсем
  var MOVE = {                                               // меняют, откуда берётся точка картинки
    breath: function (e) {                                   // дыхание (+ покачивание корпуса, запаздывающий микро-наклон головы, живой ритм) и раздельные слои физики тела
      var code = '';
      if (e.much > 0) {
        code += 'if (k > 0.) { vec4 b = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(e.fill) + '), 0.) * 255. / 127. - 1.; d += (b.rg * breath.x + b.ba * breath.y) * ' + v2(e.much / A, e.much) + ' * k;';
        (e.sways || []).forEach(function (sw, n) {
          if (sw && e.swayMuch > 0) { code += ' vec4 w' + n + ' = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(sw) + '), 0.) * 255. / 127. - 1.; d += (w' + n + '.rg * SWAY.' + (n ? 'z' : 'x') + ' + w' + n + '.ba * SWAY.' + (n ? 'w' : 'y') + ') * ' + v2(e.swayMuch / A, e.swayMuch) + ' * k;'; }
        });
        code += ' }';
      }
      if (e.physMuch > 0) {
        (e.phys || []).forEach(function (ph, n) {
          var pm = v2(e.physMuch / A, e.physMuch);
          if (ph.chest) { code += ' if (PHYS.x > 0.) { vec4 ch = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(ph.chest) + '), 0.) * 255. / 127. - 1.; d += (ch.rg * BODY[' + n + '].x + ch.ba * BODY[' + n + '].y) * ' + pm + ' * PHYS.x; }'; }
          if (ph.limbs) { code += ' if (PHYS.y > 0.) { vec4 lm = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(ph.limbs) + '), 0.) * 255. / 127. - 1.; d += (lm.rg * BODY[' + n + '].z + lm.ba * BODY[' + n + '].w) * ' + pm + ' * PHYS.y; }'; }
          if (ph.hips) { code += ' if (PHYS.z > 0.) { vec4 hp = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(ph.hips) + '), 0.) * 255. / 127. - 1.; d += (hp.rg * BODY[' + (n + 2) + '].x + hp.ba * BODY[' + (n + 2) + '].y) * ' + pm + ' * PHYS.z; }'; }
          if (ph.legs) { code += ' if (PHYS.w > 0.) { vec4 lg = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(ph.legs) + '), 0.) * 255. / 127. - 1.; d += (lg.rg * BODY[' + (n + 2) + '].z + lg.ba * BODY[' + (n + 2) + '].w) * ' + pm + ' * PHYS.w; }'; }
        });
      }
      return code;
    },
    gaze: function (e) {                                     // голова чуть поворачивается + живая микромимика (деликатный подъём бровей и дыхание/полуулыбка губ)
      return each(e, function (h, j) {
        var code = 'float r = dot(z / vec2(.82, 1.05), z / vec2(.82, 1.05)), h = exp(-r * r / 6.76), near = exp(-dot(z, z) * 1.5); vec4 g = LOOK[' + 2 * j + ']; vec2 t = z - ' + v2(h.neck[0], h.neck[1]) + '; z -= m * (g.xy * vec2(.05, .034) * (h * .38 + near * .62) + g.z * h * vec2(-t.y, t.x));';
        var brCode = (h.eyes || []).map(function (ex) {
          var bx = (ex[0] + ex[2]) * 0.5, by = ex.length >= 24 ? ex[22] : (ex[1] + ex[3]) * 0.5 - ex[4] * 1.45, bw = Math.max(0.08, (ex[2] - ex[0]) * 0.62), bh = Math.max(0.06, (ex[4] + ex[5]) * 0.55);
          return ' { vec2 bq = (z - ' + v2(bx, by) + ') / ' + v2(bw, bh) + '; float wb = exp(-dot(bq, bq)); z.y += m * wb * clamp(-g.y * .022 + g.w * (breath.x - .35) * .014, -.014, .026); }';
        }).join('');
        var mCode = '';
        if (h.mouth && h.mouth.length === 4) {
          var mx = h.mouth[0], my = h.mouth[1], mw = h.mouth[2], mh = h.mouth[3];
          mCode = ' { vec2 mR = ' + v2(0.48 * mw, 0.85 * mh) + ', ql = (z - ' + v2(mx - mw, my) + ') / mR, qr = (z - ' + v2(mx + mw, my) + ') / mR, qc = (z - ' + v2(mx, my + 0.55 * mh) + ') / ' + v2(0.68 * mw, 0.75 * mh) + ';' +
            ' float wl = exp(-dot(ql, ql)), wr = exp(-dot(qr, qr)), wc = exp(-dot(qc, qc)), sm = g.w * (.022 + .014 * sin(T * .38 + ' + f(h.at[0] * 7) + ')) * ' + f(mw) + ';' +
            ' z.y += m * (wl + wr) * sm - m * wc * g.w * max(breath.x - .22, 0.) * ' + f(0.045 * mh) + '; z.x -= m * (wr - wl) * sm * .42; }';
        }
        return code + brCode + mCode;
      });
    },
    smoke: function (e) {                                    // пар, который уже нарисован, колышется снизу вверх
      return 'float a = plume' + e.i + '(uv); if (a > .01) { float y = (' + f(e.at[1]) + ' - uv.y) / ' + f(e.size) + '; d.x += a * k * ((fbm(vec2(y * 2.3 - T * .5, 7.)) - .5) * .3 + (n1(vec2(y * 7. - T * 1.3, 23.)) - .5) * .07) * ' + f(e.size / A) + '; }';
    },
    light: function (e) {                                    // язычок свечи
      return e.kind === 'candle' ? away(e.at) + 'float g = exp(-dot(r, r) / ' + f(Math.pow(e.size * 0.45, 2)) + '); d.x += g * k * (flick(' + f(e.at[0] * 90) + ') + sin(T * 3.1) * .2) * .0035 * smoothstep(' + f(e.at[1] + e.size * 0.35) + ', ' + f(e.at[1] - e.size * 0.35) + ', uv.y);' : '';
    }
  };
  var DRAW = {
    aurora: function (e) {                                   // занавеси света: внизу ярче, кверху гаснут, медленно колышутся
      var c = e.color ? ['pow(' + v3(e.color) + ', vec3(2.2))', 'mix(pow(' + v3(e.color) + ', vec3(2.2)), vec3(.54, .42, 1.), .45)'] : [v3('#4DFFB0'), v3('#8A6BFF')], b = e.b;      // светлый цвет в сиянии стал бы белым
      return '{ vec3 sum = vec3(0.); float H = ' + f(Math.max(b[3] - b[1], 0.1)) + ', y = (uv.y - ' + f(b[1]) + ') / H; for (int i = 0; i < 4; i++) { float fi = float(i), x = p.x * (1.1 + fi * .23) + fi * 3.7; x += (fbm(vec2(x * 1.3 + T * .021, T * .03 + fi * 5.)) - .5) * 1.5;' +
        'float base = .62 + .2 * sin(x * 2.1 + T * .07 + fi * 2.) + .3 * (fbm(vec2(x * 1.7, T * .035 + fi * 9.)) - .5) - fi * .07, up = base - y; float ray = .5 + .5 * n1(vec2(x * 17. + T * .11, fi * 7. + y * .7)) + .35 * (n1(vec2(x * 46. - T * .16, fi * 3.)) - .5);' +
        'float a = smoothstep(-.05, .035, up) * exp(-max(up, 0.) * (3.1 + 1.4 * n1(vec2(x * 3., fi)))) * ray * smoothstep(.22, .62, fbm(vec2(x * .9 - T * .024, fi * 4. + T * .018)));' +
        'sum += mix(' + c[0] + ', ' + c[1] + ', smoothstep(.04, .62, up)) * a * (.95 - fi * .13); } sum *= m * k * (.8 + beat * .5); c += sum * (1. - c * .75); live = max(live, min(lum(sum) * 6., 1.)); }';
    },
    rainbow: function (e) {
      var b = e.b, w = b[2] - b[0], y = b[3] + 0.16;         // середина дуги под самым краем неба
      return '{ vec2 q = (uv - ' + v2(b[0] + w * 0.5, y) + ') * vec2(A, 1.); float r = length(q), x = (r - ' + f(y - b[1] - Math.max(0.1, (b[3] - b[1]) * 0.28)) + ') / .062; vec3 s = clamp(vec3(1.5 - abs(x * 3.2 - 2.55), 1.35 - abs(x * 3.2 - 1.55), 1.35 - abs(x * 3.2 - .55)), 0., 1.) * smoothstep(-.12, .12, x) * smoothstep(1.12, .88, x);' +
        'float a = (.62 + .38 * fbm(p * 2. + T * .04)) * (.85 + .15 * sin(T * .35)) * smoothstep(1., .45, abs(q.x) / ' + f(w * 0.95) + '); a *= m * min(k, 1.6); c = mix(c, c * .62, min(max(s.r, max(s.g, s.b)) * a * .5, 1.)) + s * a * .42 * (1.1 - c * .75); live = max(live, lum(s) * a); }';      // на светлом небе один свет не виден, поэтому небо под дугой чуть темнее
    },
    meteors: function (e) {                                  // метеоритный дождь: летят из одной стороны, каждый в своё время
      var b = e.b, n = 3 + Math.round(4.5 * Math.min(e.amount || 1, 2));
      return '{ for (int i = 0; i < ' + n + '; i++) { float fi = float(i), per = 2.6 + 3.1 * h4(vec2(fi, 5.)).x, ph = T / per + fi * .37, n = floor(ph); vec4 h = h4(vec2(n * 3. + fi * 11., 77.)); float t = fract(ph) * per / (.55 + .5 * h.w); if (t < 1.) {' +
        'vec2 st = vec2(mix(' + f(b[0]) + ', ' + f(b[2]) + ', h.x) * A, mix(' + f(b[1]) + ', ' + f(b[3]) + ', h.y * .55)), dir = normalize(vec2(' + (e.dir && e.dir[0] < 0 ? '-' : '') + '(.62 + (h.x - .5) * .25), .52 + .2 * h.y)); vec2 r = p - st - dir * t * .34; float al = -dot(r, dir), al0 = max(al, 0.), ac = abs(r.x * dir.y - r.y * dir.x), br = sin(t * 3.14) * (.55 + .75 * h.z);' +
        'float tail = step(0., al) * exp(-al0 * 9.) * exp(-ac * ac * 900000. / (1. + al0 * 9.)), head = exp(-dot(r, r) * 90000.); vec3 s = (vec3(.78, .9, 1.) * tail + vec3(1.) * head * 1.3) * br * k * m; c += s * (1. - c * .5); live = max(live, lum(s)); } } }';
    },
    water: function (e) {                                    // у горизонта рябь мельче, ближе крупнее; блики по нормали волны + отражения огней и молний
      var w = e.waves === undefined ? 0.2 : e.waves, dir = e.dir || [0.3, 0.8];
      var lightsAbove = FX.filter(function (l) { return l.type === 'light' && l.at && l.at[1] < e.b[1] + 0.15; });
      var boltsAll = FX.filter(function (l) { return l.type === 'lightning'; });
      var refl = lightsAbove.slice(0, 3).map(function (l) {
        return '{ float dx = (uv.x - ' + f(l.at[0]) + ') * A, spread = .028 + t * .09 + ' + f((l.size || 0.04) * 0.9) + '; float sh = exp(-dx * dx / (spread * spread)) * smoothstep(.42, .85, sp + n.y * .45); w += ' + v3(l.color || '#FFE3B0') + ' * sh * .22 * min(k, 1.5) * pw * (1. - w * .5); }';
      }).join('') + boltsAll.map(function (l) {
        var bxExpr = l.fresh ? 'mix(' + f(l.b[0] + (l.b[2] - l.b[0]) * 0.18) + ', ' + f(l.b[2] - (l.b[2] - l.b[0]) * 0.18) + ', fract(sin(floor((Te - 40.) / 10.) * 91.7) * 43758.5))' : f((l.b[0] + l.b[2]) * 0.5);
        return '{ float gb = abs(G[' + l.i + ']); if (gb > .01) { float bx = ' + bxExpr + '; float dx = (uv.x - bx) * A; float sh = exp(-dx * dx / (.04 + t * .16)) * (.45 + .55 * sp); w += vec3(.8, .9, 1.1) * sh * gb * min(K[' + l.i + '], 1.4) * .48 * pw * (1. - w * .4); } }';
      }).join('');
      return 'float t = clamp((uv.y - ' + f(e.b[1]) + ') / ' + f(Math.max(e.b[3] - e.b[1], 0.02)) + ', 0., 1.);' +
        (depthLayer > 0 ? ' t = mix(t, clamp(dSample(uv).r, 0., 1.), depthK * .45);' : '') +
        ' float z = 1. / (t + .14);' +
        'vec2 q = vec2((uv.x - .5) * A * z, z * 2.6);' +
        'vec2 a1 = vec2(n1(q * vec2(9., 17.) + vec2(T * .5, T * 1.05)), n1(q * vec2(8., 15.) + vec2(-T * .42, T * .9) + 31.));' +
        'vec2 a2 = vec2(n1(q * vec2(21., 40.) + vec2(-T * .8, T * 1.7) + 7.), n1(q * vec2(19., 37.) + vec2(T * .7, T * 1.5) + 53.));' +
        'vec2 a3 = vec2(fbm(q * vec2(2.4, 4.6) + vec2(T * .22, T * .42)), fbm(q * vec2(2.1, 4.2) + vec2(-T * .19, T * .38) + 71.));' +
        'float px = 2.6 * z * z / ' + f(Math.max(e.b[3] - e.b[1], 0.02)) + ' / R.y, f1 = 1. - smoothstep(.25, .8, px * 17.), f2 = 1. - smoothstep(.25, .8, px * 40.); a1 = mix(vec2(.5), a1, f1); a2 = mix(vec2(.5), a2, f2);' +
        'float pw = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(e.fill) + '), 0.).a; vec2 n = (((a1 - .5) * .9 + (a2 - .5) * .45) * ' + f(w < 0.25 ? 1 - 0.72 * w : 0.82 * Math.pow((1 - w) / 0.75, 1.5)) + ' + (a3 - .5) * ' + f(w < 0.5 ? 0.6 + 0.5 * w : 1.2 - 0.7 * w) + ') * pw;' +
        'vec2 o = vec2(n.x * .5, n.y) * mix(.0014, ' + f(0.0115 - 0.003 * w) + ', t) * k;' +
        'float sw = sin(p.x * 7. + z * 5.5 + T * .95 + n1(q * vec2(2.4, 1.6) + vec2(T * .22, T * .3)) * 3.6) * .6 + sin(p.x * 3.1 - z * 8.7 + T * 1.35 + n1(q * vec2(2.1, 1.4) + vec2(-T * .19, T * .27) + 71.) * 3.6) * .4; o += vec2(.35, 1.) * sw * mix(.001, ' + f(0.0125 * w) + ', t) * min(k, 1.5) * pw;' +
        'vec3 w = ' + (w > 0.3 ? 'flow' + e.i + '(uv + o, ' + v2(dir[0] * 0.045 * w, dir[1] * 0.045 * w) + ' * (.3 + t) * min(k, 1.5) * pw, T * .17 + n1(p * 2.6) * .55)' : 'own' + e.i + '(uv + o)') + ';' +
        'float hi = max(lum(w) - lum(lod(uv + o, 3.)), 0.), sp = a1.y * .55 + a2.x * .45;' +
        'w *= 1. + n.y * .22 * k; w += w * (1. - .75 * lum(w)) * smoothstep(.02, .14, hi) * (smoothstep(.42, .72, sp) * 1.7 - .3) * ' + f(1 - 0.75 * w) + ' * min(k, 1.5) * (1. + beat) * pw;' + refl +
        'c = mix(c, w, m); live = max(live, m);';
    },
    clouds: function (e) {                                   // небо без облаков стоит, а облака плывут с перспективной скоростью (ближе к зениту быстрее) и точным периодом e.lap
      var way = (e.dir || [1, 0])[0] < 0 ? -1 : 1, sp = (e.speed || 1) * way, w = e.b[2] - e.b[0], x0 = e.b[0], part = 0.22 * w, all = w - part;
      e.lap = all / (0.0046 * sp);                           // за столько облака проходят полный круг и снова стоят где стояли
      var godRays = (e.near || []).slice(0, 1).map(function (l) {
        return '{ vec2 lr = (uv - ' + v2(l.at[0], l.at[1]) + ') * vec2(A, 1.); float ld = length(lr), ray = 0.; if (ld > .01 && ld < .75) { for (int ri = 1; ri <= 4; ri++) { vec2 su = mix(uv, ' + v2(l.at[0], l.at[1]) + ', float(ri) * .16); ray += smoothstep(.45, .95, lum(lod(su, 2.5))) * (1. - float(ri) * .18); } w += ' + v3(l.color || '#FFE3B0') + ' * ray * .045 * exp(-ld * 2.4) * min(k, 1.2) * (1. - w * .5); } }';
      }).join('');
      return 'float a = m * smoothstep(.0, .9, textureLod(F, vec3(clamp(uv, .002, .998), ' + f(e.fill) + '), 0.).a); if (a > 0.) {' +      // где облаков на картинке нет, там и считать нечего
        'vec2 q = uv + (vec2(fbm(p * 3.1 + vec2(-T * .05, T * .02)), fbm(p * 3.1 + vec2(T * .03, -T * .045) + 40.)) - .5) * .012 * min(k, 1.5);' +
        'float x1 = mod(q.x - ' + f(x0) + ' - G[' + e.i + '] * ' + f(0.0046 * sp) + ', ' + f(all) + '), s1 = smoothstep(0., ' + f(part) + ', x1); vec3 w1 = sky' + e.i + '(vec2(' + f(x0) + ' + x1, q.y)) * sqrt(s1), b = fill(uv, ' + f(e.calmed) + ');' +
        'if (s1 < 1.) { vec3 v1 = sky' + e.i + '(vec2(' + f(x0 + all) + ' + x1, q.y)) * sqrt(1. - s1); w1 = max(max(w1, v1), 0.) + min(min(w1, v1), 0.); }' +
        'float hiSky = smoothstep(' + f(e.b[3]) + ', ' + f(e.b[1]) + ', uv.y) * .55;' +
        'vec3 w = w1; if (hiSky > .02) { float x2 = mod(q.x - ' + f(x0) + ' - G[' + e.i + '] * ' + f(0.0092 * sp) + ', ' + f(all) + '), s2 = smoothstep(0., ' + f(part) + ', x2); vec3 w2 = sky' + e.i + '(vec2(' + f(x0) + ' + x2, q.y)) * sqrt(s2);' +
        'if (s2 < 1.) { vec3 v2 = sky' + e.i + '(vec2(' + f(x0 + all) + ' + x2, q.y)) * sqrt(1. - s2); w2 = max(max(w2, v2), 0.) + min(min(w2, v2), 0.); } w = mix(w1, w2, hiSky); }' +
        'w = b + w' + (e.near.length ? ' * (lum(b) + .04)' : '') + ';' + godRays +
        'float sh = fbm(p * 2.4 - vec2(T * ' + f(0.03 * sp) + ', 0.)) - .5; w *= 1. + sh * .16 * min(k, 1.); c = mix(c, max(w, 0.), a); live = max(live, a); }';
    },
    fog: function (e) {                                      // дымка с учётом глубины: гуще в глубине сцены, передний план остаётся чистым
      return 'vec2 q = p * vec2(1.7, 4.4); float g = fbm(q + vec2(-T * .06, sin(T * .09) * .2)); g = fbm(q * 1.4 + g * 1.6 + vec2(T * .045, 0.));' +
        'float fd = ' + (depthLayer > 0 ? 'mix(1., smoothstep(.96, .14, dSample(uv).r) * 1.25 + .15, clamp(depthK * 1.1, 0., 1.))' : '1.') + ';' +
        'float a = m * clamp(k * smoothstep(.34, .72, g) * .6 * fd, 0., .85); c = mix(c, wide(uv) * 1.3 + .04, a); live = max(live, a);';
    },
    lightning: function (e) {                                // у нарисованной молнии прячем её между вспышками; у процедурной (fresh) ничего не прячем
      if (e.fresh) { return ''; }
      return 'float a = m * min(k, 1.); c = mix(c, fill(uv, ' + f(e.fill) + '), a) * mix(vec3(1.), fill(uv, ' + f(e.dusk) + '), min(k, 1.)); live = max(live, a);';
    },
    rays: function (e) {                                     // солнце сквозь облака или листву: мягкие полосы света, они только добавляют свет. Узкий луч уже нарисован, в нём плывёт влажный воздух
      if (e.fan) {
        return away(e.from) + 'float l = length(r); vec2 o = r / max(l, .001); float s = smoothstep(.22, .9, n1(o * 9. + T * vec2(.035, .06)) * .7 + n1(o * 23. + T * vec2(-.06, .09) + 9.) * .3);' +
          's *= .7 + .6 * fbm(o * 4. + vec2(.8, .6) * (l * 4. - T * .1)); vec3 lc = wide(' + v2(e.from[0], e.from[1]) + ') + .12; lc /= max(lc.r, max(lc.g, lc.b)); c += lc * (1. - c) * m * k * s * exp(-l * 1.1) * (.42 + beat * .3) * (.45 + lum(wide(uv)));';
      }
      var x = (e.b[0] + e.b[2]) / 2 - e.from[0], y = (e.b[1] + e.b[3]) / 2 - e.from[1];      // угол от середины луча: где круг замыкается, виден шов, пусть он будет с другой стороны
      return away(e.from) + 'vec2 o = normalize(' + v2(x * A || 1, y) + '); float l = length(r), an = atan(o.x * r.y - o.y * r.x, dot(o, r)), g = fbm(vec2(l * 6. - T * .3, an * 9.)) * .7 + fbm(vec2(l * 15. - T * .45, an * 21. + T * .1)) * .3;' +
        'c *= 1. + m * k * ((g - .47) * 1.5 + .16 * sin(T * .55) + beat * .3);';
    },
    stars: function (e) {                                    // мерцают звёзды самой картинки, изредка падает новая
      // вокруг звезды темнее со всех сторон, а у края облака хотя бы с одной не темнее: он не мерцает. Гаснет звезда не до конца, иначе от крупной остаётся кольцо
      return 'vec3 hp = max(pic(uv) - lod(uv, 3.2), 0.); float a = smoothstep(.02, .1, lum(hp)); if (a > 0.) { vec2 w = vec2(.007 / A, 0.), h = vec2(0., .007); float l = L + 1.;' +
        'a *= smoothstep(.02, .1, lum(pic(uv)) - max(max(lum(lod(uv + w, l)), lum(lod(uv - w, l))), max(lum(lod(uv + h, l)), lum(lod(uv - h, l)))));' +
        'float tw = .5 + .5 * pulse(p * 46., 1.1, 1.6); c += hp * a * max(k * (tw * tw * 3.1 - .55), -.6) * m; live = max(live, a * m); }' + (!e.fresh ? '' :
        // звёзд на картинке не было: ярких мало, слабых много, к горизонту и рядом со светом их не видно
        '{ vec3 sum = vec3(0.); for (int i = 0; i < 3; i++) { float fi = float(i), z = 24. + fi * 27.; vec2 q = p * z + fi * 17.; vec4 h = h4(floor(q) + fi * 53.); vec2 o = fract(q) - .5 - (h.xy - .5) * .8; float dd = length(o) / z * FINE, big = pow(h.z, 7.);' +
        'sum += mix(vec3(.78, .87, 1.), vec3(1., .9, .78), h.y) * exp(-dd * dd / (.5 + 1.5 * big)) * (.22 + .78 * big) * (.78 + .22 * sin(T * (.7 + 2.2 * h.w) + h.x * 40.)) * step(.3, h.w); }' +
        'c += sum * m * min(k, 1.6) * smoothstep(.42, .06, lum(soft(uv))) * smoothstep(' + f(e.b[3]) + ', ' + f(e.b[3] * 0.45 + e.b[1] * 0.55) + ', uv.y); live = max(live, m * min(lum(sum) * 9., 1.)); }') + (e.falling === false ? '' :
        '{ float n = floor(T / 11.), t = fract(T / 11.) * 11.; vec4 h = h4(vec2(n, 77.)); t = (t - h.w * 8.) / .9; if (t > 0. && t < 1.) { vec2 dir = normalize(vec2(h.z > .5 ? 1. : -1., .3 + .4 * h.x)), a = vec2(mix(' + f(e.b[0]) + ', ' + f(e.b[2]) + ', .15 + .7 * h.x) * A, mix(' + f(e.b[1]) + ', ' + f(e.b[3]) + ', .05 + .35 * h.y)) + dir * t * .4, r = p - a; float al = -dot(r, dir), ac = abs(r.x * dir.y - r.y * dir.x);' +
        'c += vec3(.85, .93, 1.) * step(0., al) * exp(-al * 14.) * exp(-ac * ac * 1200000.) * sin(t * 3.14) * 1.4 * k * m; } }');
    },
    twinkle: function (e) {                                  // гирлянды, огни города, окна, вывески: индивидуальные фазы огоньков + реальное приглушение + живой цветной ореол
      var isGarland = e.kind === 'garland';
      return '{ vec4 tw = ' + (e.fill ? 'textureLod(F, vec3(clamp(uv, .002, .998), ' + f(e.fill) + '), 0.)' : 'vec4(0.)') + ';' +
        'vec3 bg = lod(uv, 4.2), hp = max(pic(uv) - mix(lod(uv, 3.0), lod(uv, 5.0), .5), 0.); float pk = max(hp.r, max(hp.g, hp.b));' +
        'if (tw.g > .03) {' +
          'float id = tw.g, ph = Te * (1.25 + 1.55 * fract(id * 7.31)) + id * 6.28318;' +
          'float wv = sin(ph) * .62 + sin(ph * 2.17 + id * 19.3) * .38' + (isGarland ? ' + sin(Te * 1.55 - (p.x + p.y * .75) * 4.8) * .28' : '') + ';' +
          'float core = smoothstep(.52, .88, tw.b), halo = smoothstep(.02, .78, tw.b);' +
          'if (wv < 0.) { c = mix(c, bg * .9 + c * .1, clamp(-wv * .68 * min(k, 1.8), 0., .74) * core * m); }' +
          'vec3 tint = lod(uv, 2.0); float tMax = max(tint.r, max(tint.g, tint.b)); float tMin = min(tint.r, min(tint.g, tint.b));' +
          'vec3 glowC = mix(vec3(tMax), tint, 1.35) / max(tMax, .08); glowC = mix(vec3(1., .92, .78), clamp(glowC, 0., 1.25), smoothstep(.04, .22, tMax - tMin));' +
          'float fl = max(wv * .68 + beat * .65, 0.) * k;' +
          'c += glowC * (halo * .42 + core * .32) * fl * (1. - c * .42) * m;' +
          'live = max(live, max(core, halo * .85) * m);' +
        '} else {' +
          'float a = smoothstep(.04, .26, pk);' +
          'float twv = sin(Te * 1.6 + pulse(p * 26., .8, 1.4) * 3.14) * .55 + pulse(p * 34. + 9., 2.4, 3.6) * .45;' +
          'if (twv < 0.) { c = mix(c, bg, clamp(-twv * .45 * k, 0., .55) * a * m); }' +
          'c += hp * a * max(twv * .95 * k + beat * .55, 0.) * (1. - c * .45) * m; live = max(live, a * m);' +
        '} }';
    },
    sway: function (e) {                                     // ветки, трава, ткань: порывистый ветер, трепет листвы по текстурности и динамические складки ткани + умный inpainting фона
      if (e.people && e.people.length) { return wind(e); }
      var side = e.anchor === 'left' || e.anchor === 'right', b = e.b, size = Math.max(side ? b[2] - b[0] : b[3] - b[1], 0.02), much = Math.min(0.006, Math.max(0.0015, size * 0.012));
      var far = { top: 'uv.y - ' + f(b[1]), left: 'uv.x - ' + f(b[0]), right: f(b[2]) + ' - uv.x' }[e.anchor] || f(b[3]) + ' - uv.y', layer = 'vec3(clamp(uv, .002, .998), ' + f(e.fill) + ')';
      var isFol = e.kind === 'foliage', isFab = e.kind === 'fabric';
      return 'if (uv.x > ' + f(b[0] - 0.02) + ' && uv.x < ' + f(b[2] + 0.02) + ' && uv.y > ' + f(b[1] - 0.03) + ' && uv.y < ' + f(b[3] + 0.03) + ') { vec4 back = textureLod(F, ' + layer + ', 0.); float w = clamp((' + far + ') / ' + f(size) + ', 0., 1.); w *= sqrt(w);' +
        'float gust = .42 + .58 * pow(.5 + .5 * sin(T * .42 + p.x * 1.5), 2.) + beat * .35;' +
        'float g = (sin(T * .9 + p.x * 4.) * .42 + sin(T * 2.1 + p.x * 9. + p.y * 5.) * .22 + (fbm(vec2(p.x * 2. - T * .3, T * .15)) - .5) * 1.65) * gust;' +
        (isFol ? 'float det = smoothstep(.03, .18, length(pic(uv) - lod(uv, 2.2))); float flt = .0016 * (.35 + .95 * det);' : 'float flt = .0014;') +
        'vec2 v = (g * ' + (side ? v2(much * 0.2, much) : v2(much, much * 0.15)) + ' + (vec2(n1(p * 34. + T * .9), n1(p * 34. - T * .8 + 9.)) - .5) * flt) * w * k * back.a;' +
        'float a = textureLod(' + e.mask + 'uv + v, 0.).' + e.part + '; vec3 fg = pic(uv + v);' +
        (isFab ? 'float fold = cos(T * 1.3 + p.x * 7. + p.y * 4.) * gust; fg *= 1. + fold * .11 * w * min(k, 1.5) * back.a;' : '') +
        'c = mix(mix(c, back.rgb, m), fg, a); live = max(live, max(m, a)); }';
    },
    fire: function (e) {                                     // дрова стоят, языки огня растут из горячих мест картинки + псевдо-3D подсветка граней по карте глубины
      var b = e.b, x = (b[0] + b[2]) / 2, y = b[1] * 0.4 + b[3] * 0.6, w = Math.max(b[2] - b[0], 0.02) * A, h = Math.max(b[3] - b[1], 0.02);
      var up = Math.min(h, 0.2), step = up * 1.2 / 10;       // большой костёр это много языков, а не один огромный: у длинного видно, из чего он сложен
      var depthLit = depthLayer > 0 ? 'vec3 fN = dNormal(uv); float dS = dSample(uv).r, dL = dSample(' + v2(x, y) + ').r; vec3 fDir = normalize(vec3(-r, (dL - dS) * .5 + .28)); float ndl = mix(1., clamp(dot(fN, fDir) * .65 + .58, .28, 1.38), depthK);' : 'float ndl = 1.;';
      return 'float fl = flick(3.) + beat * .8; ' + away([x, y]) + 'float far = dot(r, r), src = 0., hot = 0.;' +
        'if (abs(r.x) < ' + f(w * 0.5 + up * 0.5 + 0.02) + ' && uv.y > ' + f(b[1] - up * 1.2) + ' && uv.y < ' + f(b[3] + 0.02) + ') {' +
        'vec2 q = p / ' + f(up) + '; float bend = fbm2(vec2(q.x * 1.1, q.y * .8 + T * 1.05)) - .5, bend2 = fbm2(vec2(q.x * 3.4 + 9., q.y * 1.9 + T * 2.1)) - .5, sum = 0.;' +
        'for (int i = 0; i < 10; i++) { float s = (float(i) + .5) / 10.; vec2 u = uv + vec2((bend * .75 + bend2 * .4) * sqrt(s) * s * ' + f(up / A * 1.7) + ', s * ' + f(up * 1.2) + '); sum += textureLod(' + e.mask + 'u, ' + f(Math.max(1, Math.log2(step * MH) + 0.3)) + ' + s).' + e.part + ' * pow(1. - s, 1.35); }' +
        '{ vec3 w = lod(uv, 1.); hot = smoothstep(.35, .8, w.r * .6 + w.g * .7) * min(m * 3., 1.); } src = 1.12 - 1.12 * exp(-sum * 1.28); if (src > .09 || hot > 0.) {' +
        'float n = smoothstep(.22, .74, fbm(vec2(q.x * 3.6 + bend * 1.8, q.y * 1.2 + T * 1.55)) * .66 + fbm2(vec2(q.x * 8. + bend2 * 2.4, q.y * 2.5 + T * 2.9)) * .34);' +
        'float v = clamp((src * (.2 + 1.15 * n) - .13) * (1. + fl * .22), 0., 1.);' +
        'if (hot > 0.) { float z = hot * k * ((fbm(q * 5. + T * .5) - .5) * .9 + fl * .25); c *= max(1. + max(z, 0.) + min(z, 0.) * mix(vec3(1.), vec3(.05, .35, 3.5), smoothstep(.35, .9, c.b)), 0.); }' +
        'c += vec3(1.25 * v, .95 * v * v, .42 * v * v * v * v) * (1. - .45 * c) * smoothstep(0., .22, v) * k; live = max(live, v); } }' +
        depthLit + 'float g = exp(-far / ' + f(Math.pow(Math.max(w, h) * 1.5 + 0.08, 2)) + '), g2 = exp(-far / ' + f(Math.pow(Math.max(w, h) * 3 + 0.2, 2)) + ');' +
        'float lit = (1. - .85 * smoothstep(.2, .6, wide(uv).b)) * ndl;' +
        'c *= 1. + (g * .36 + g2 * .2) * fl * lit * ' + f(Math.min(1, Math.sqrt(0.35 / Math.max(w, h)))) + ' * k * (1. - .85 * hot); c += c * vec3(1., .5, .2) * (g * .2 + g2 * .16) * lit * k * (1. - c);' +
        'if (abs(r.x) < ' + f(w * 0.8) + ' && r.y < 0. && r.y > ' + f(-h * 2.6) + ') for (int i = 0; i < 3; i++) { float fi = float(i); vec2 q = r; q.x -= (n1(vec2(q.y * 8. + T * .6, fi * 9.)) - .5) * ' + f(w * 0.5) + ' * smoothstep(0., ' + f(-h) + ', q.y);' +
        'vec2 u = q * (22. + fi * 9.) / ' + f(Math.max(h, 0.08) * 5) + ' + vec2(0., T * (2.6 + fi * .8)); vec4 h = h4(floor(u) + fi * 57.); float dd = length(fract(u) - .5 - (h.yz - .5) * .6);' +
        'c += vec3(1., .52, .16) * step(h.x, .07) * smoothstep(' + f(w * 0.5) + ', 0., abs(q.x)) * smoothstep(' + f(-h * 2.5) + ', ' + f(-h * 0.4) + ', q.y) * smoothstep(.1, .02, dd) * (.7 + .5 * sin(T * 11. + h.w * 40.)) * 1.2 * k; }';
    },
    light: function (e) {                                    // лампа, свеча, луна: живое дыхание, реальный цвет ореола + псевдо-3D нормали и окклюзия по глубине
      var r = e.size, sky = e.kind === 'moon' || e.kind === 'sun', calm = sky ? 0.14 : e.kind === 'candle' ? Math.min(1, Math.sqrt(0.04 / r)) : 0.44;
      var dLit = (!sky && depthLayer > 0) ? 'float dS = dSample(uv).r, dL = dSample(' + v2(e.at[0], e.at[1]) + ').r; vec3 lN = dNormal(uv), lDir = normalize(vec3(-r, (dL - dS) * .5 + .26)); float dMod = mix(1., clamp(dot(lN, lDir) * .6 + .56, .28, 1.32) * (1. - smoothstep(.14, .36, dS - dL) * .72), depthK);' : 'float dMod = 1.;';
      return away(e.at) + dLit + 'float q = dot(r, r), g = exp(-q / ' + f(Math.pow(r * 1.7, 2)) + '), h = exp(-q / ' + f(Math.pow(r * 4.6, 2)) + '), fl = flick(' + f(e.at[0] * 90 + 5) + ') * ' + f(calm) + ' + sin(T * .75 + ' + f(e.at[0] * 9) + ') * .14 + beat * .6;' +
        'float room = 1. - smoothstep(.28, .96, lum(c)), z = (g * .62 + h * .34) * fl * k * (.3 + .7 * room) * dMod; c *= 1. + max(z, 0.) + min(z, 0.) * ' + (sky ? '1.' : 'mix(vec3(1.), vec3(.3, .7, 2.2), smoothstep(.6, .95, c.b))') + '; c += ' + v3(e.color) + ' * (g * .12 + h * .07) * (1. + fl) * k * room * (.45 + 1.8 * lum(c)) * dMod; live = max(live, g * min(k, 1.));';
    },
    smoke: function (e) {                                    // пар над чашкой, дым из трубы
      return '{ ' + away(e.at) + 'vec2 q = r / ' + f(e.size) + '; q.y = -q.y; if (q.y > 0. && q.y < 1.25 && abs(q.x) < 1.) { float b = (fbm(vec2(q.y * 1.6 - T * .38, 3.)) - .5) * 1.1 * q.y, x = (q.x - b) / (.07 + .24 * q.y), g = fbm(vec2(q.x * 4. + b * 4., q.y * 2.8 - T * .55));' +
        'float a = exp(-x * x * 2.2) * smoothstep(0., .16, q.y) * smoothstep(1.2, .25, q.y) * smoothstep(.34, .74, g); a = clamp(a * .5 * k, 0., .75); c = mix(c, vec3(.9, .91, .95) * (.22 + .9 * lum(wide(uv))) + .05, a); live = max(live, a); } }';
    },
    rain: function (e) {
      return e.glass ? glass(e) : '{ float a = 0.; for (int i = 0; i < 6; i++) { float fi = float(i), z = 1. + fi * .75;' +
        'vec2 q = vec2((p.x + p.y * ' + f(e.slant === undefined ? 0.12 : e.slant) + ' + fi * 3.17) * 34. * z, p.y * 1.5 * z); float col = floor(q.x); vec4 h = h4(vec2(col, fi * 31. + 7.)); q.y = q.y * (.8 + .5 * h.x) - T * (2.9 + 1.6 * h.y) + h.z * 19.;' +
        'vec4 r = h4(vec2(col * 3. + 11., floor(q.y) + fi * 17.)); float y = fract(q.y), x = abs(fract(q.x) - .5 - (r.x - .5) * .6), len = .22 + .4 * r.y, w = 34. * z * mix(1.5, .8, fi / 5.) / FINE;' +
        'a += smoothstep(0., len, y) * smoothstep(len + .02, len, y) * smoothstep(w, 0., x) * step(r.z, .55) * mix(.55, .3, fi / 5.) * (.5 + .5 * r.w) * depthOcc(uv, mix(.25, .95, fi / 5.)); }' +
        'vec3 far = wide(uv); c = mix(c, far * .8 + .015, .1 * min(k, 1.5) * m);' +
        'if (a > 0.) { vec3 amb = far * 1.1 + soft(uv) * .5 + .09; amb = mix(amb, vec3(lum(amb)), .45); c += amb * a * (.65 + .7 * fbm(vec2(p.x * 1.2 + T * .5, T * .3))) * k * m; } }';      // порыв ветра и цвет считаем только там, где есть капля
    },
    glow: function (e) {                                     // светлячки, пылинки в луче (с учётом глубины)
      var dust = e.kind === 'dust';
      return 'for (int i = 0; i < 4; i++) { float fi = float(i), z = 5. + fi * 3.4; vec2 q = p * z + vec2(fi * 9.1 + sin(T * .21 + fi) * .5, T * ' + f(dust ? 0.02 : 0.012) + ' * z); vec4 h = h4(floor(q) + fi * 37.); vec2 o = fract(q) - .5 - (h.xy - .5) * .5 - vec2(sin(T * (.4 + h.z) + h.w * 6.3), cos(T * (.33 + h.w) + h.z * 6.3)) * .2;' +
        'float dd = length(o) / z * FINE, on = step(h.z, .5) * pow(.5 + .5 * sin(T * (.6 + h.x) + h.y * 6.3), 2.) * depthOcc(uv, mix(.3, .92, fi / 3.)); c += ' + v3(e.color || (dust ? '#FFE6C0' : '#E8FF90')) + ' * on * (' + (dust ? 'exp(-dd * dd * (.16 + .3 * h.w)) * .6 * smoothstep(.05, .3, lum(wide(uv)))' : 'exp(-dd * dd * .12) * .9 + exp(-dd * dd * .008) * .14') + ') * k * m; live = max(live, on * m * .5); }';
    },
    snow: function (e) {                                     // далёкий снег проходит за передним планом, ближний перед ним
      var wind = e.wind === undefined ? 0.15 : e.wind;
      return '{ float a = 0.; for (int i = 0; i < 8; i++) { float fi = float(i) / 7., near = fi * fi, z = mix(24., 2.9, sqrt(fi)); vec2 q = p * z + vec2(float(i) * 7.3, 0.); q.x += (-T * ' + f(wind) + ' * mix(.12, .45, near) + sin(T * .4 + p.y * 3. + fi * 9.) * .02) * z;' +
        'float col = floor(q.x); vec4 h = h4(vec2(col, float(i) * 23. + 5.)); q.y = q.y - T * z * mix(.028, .17, near) * (.75 + .5 * h.x) + h.y * 13.; vec4 r = h4(vec2(col * 5. + 3., floor(q.y) + float(i) * 41.));' +
        'vec2 o = fract(q) - .5 - (r.xy - .5) * .6 - vec2(sin(T * (.6 + r.w) + r.z * 6.3) * .12, 0.); float rad = mix(1.5, 10., near * .8 + near * near * .2) * (.6 + .8 * r.w) * z / FINE;' +
        'a += smoothstep(rad, rad * mix(.3, .0, fi), length(o)) * mix(.9, .42, fi) * step(r.z, mix(.8, .5, fi)) * depthOcc(uv, mix(.22, .96, fi)); }' +
        'if (a > 0.) { vec3 far = wide(uv), col = mix(vec3(1.), normalize(far + .05) * 1.7, .35) * (.5 + 1.2 * lum(far)); a = clamp(a * k, 0., 1.) * m; c = mix(c, min(col + .1, 1.), a); live = max(live, a); } }';
    }
  };
  // Как выглядит одна вещь. t: точка внутри неё, от -1 до 1. h: её случайные числа. a: сколько её здесь, l: свет и тень, tint: свой оттенок
  var FORM = {
    petal: 'float w = .62 * sqrt(max(1. - t.y * t.y, 0.)) * (1. - .32 * t.y), n = smoothstep(.0, .22, t.y - .62 + abs(t.x) * -1.1 + .16); a = smoothstep(w, w - .16, abs(t.x)) * step(abs(t.y), 1.) * (1. - n * step(.55, t.y)); l = .82 + .22 * t.y + .1 * smoothstep(.1, .0, abs(t.x));',
    leaf: 'float w = .46 * pow(max(1. - t.y * t.y, 0.), .8) * (1. + .3 * t.y); a = smoothstep(w, w - .1, abs(t.x)) * step(abs(t.y), 1.); a = max(a, smoothstep(.06, .02, abs(t.x)) * step(-1.35, t.y) * step(t.y, 0.)); l = (t.x > 0. ? 1. : .8) * (1. - .3 * smoothstep(.07, .0, abs(t.x))) * (.9 + .2 * n1(t * 4. + h.xy * 50.));',
    feather: 'float w = .26 * pow(max(1. - t.y * t.y, 0.), .55); t.x += .18 * t.y * t.y; a = smoothstep(w, w - .14, abs(t.x)) * step(abs(t.y), 1.) * (.75 + .25 * sin(t.y * 34. + abs(t.x) * 22.)); l = 1. - .25 * smoothstep(.05, .0, abs(t.x));',
    confetti: 'a = smoothstep(.62, .52, abs(t.x)) * smoothstep(.95, .85, abs(t.y)); l = .75 + .35 * abs(cos(T * 3. + h.y * 6.3));',
    heart: 'vec2 q = vec2(abs(t.x), -t.y * .95 + .28); float d = q.y + q.x > 1. ? length(q - vec2(.25, .75)) - .3535 : min(length(q - vec2(0., 1.)), length(q - .5 * max(q.x + q.y, 0.))) * sign(q.x - q.y); a = smoothstep(.04, -.05, d); l = .85 + .3 * smoothstep(.45, .0, length(t - vec2(-.35, -.4)));',
    butterfly: 'float fl = abs(cos(T * 5.5 + h.w * 20.)) * .85 + .15; vec2 q = vec2(abs(t.x) / fl, t.y); float u = length((q - vec2(.46, -.32)) * vec2(1.05, 1.25)) - .5, b = length((q - vec2(.34, .42)) * vec2(1.25, 1.2)) - .36; a = smoothstep(.05, -.05, min(u, b)); l = .55 + .6 * smoothstep(.05, -.3, min(u, b)); float bd = smoothstep(.09, .04, abs(t.x)) * smoothstep(.62, .5, abs(t.y)); a = max(a, bd); l *= 1. - .8 * bd;',
    // машет, потом парит. Крыло из двух частей, кончик запаздывает. Против светлого неба птица тёмная, против ночного светлая. wd: тоньше
    // точки экрана крыло не бывает, иначе у дальней птицы оно рассыпается пунктиром
    bird: 'float bk = (g.w - .5) * .5 + sin(T * .37 + h.x * 9.) * .12; t = mat2(cos(bk), sin(bk), -sin(bk), cos(bk)) * t; float go = smoothstep(-.45, .3, sin(T * .5 + h.y * 30.)), ph = T * (6.5 + 2.5 * h.x) + h.w * 40., root = .2 + .6 * go * sin(ph), tip = -.32 + .75 * go * sin(ph - 1.1);' +
      'float x = abs(t.x) * (1. + .25 * abs(root)), bend = x - .4; bend = .5 * (bend + sqrt(bend * bend + .012)); float y = -t.y - root * (x - bend) - tip * bend + .06, th = mix(.1, .014, smoothstep(.0, .95, x)), wd = max(th, 1.1 / (R.y * rad * (.7 + .6 * g.z))); a = smoothstep(wd, wd * .3, abs(y)) * mix(1., th / wd, .45) * smoothstep(1.02, .96, x); a = max(a, smoothstep(1.2, .8, length((t - vec2(.03, -.02)) / vec2(.2, .1))));' +
      'tint = LOOK;',
    bubble: 'float d = length(t); c = mix(c, c * .6, smoothstep(.74, .97, d) * smoothstep(1.05, .97, d) * min(k, 1.) * m * .6); a = smoothstep(1., .93, d) * (.07 + .75 * smoothstep(.62, 1., d) * smoothstep(1.02, .92, d)); float sp = smoothstep(.2, .02, length((t - vec2(-.42, -.48)) * mat2(.8, .6, -.6, .8) * vec2(1., 1.9))) + .5 * smoothstep(.14, .02, length(t - vec2(.45, .5))); a = max(a, sp * .95 * step(d, 1.)); l = 1.15 + .8 * sp; tint = .55 + .45 * cos(6.3 * (d * .9 + atan(t.y, t.x) * .16 + h.x) + vec3(0., 2.1, 4.2));',
    star: 'float d = length(t); a = clamp(.016 / (abs(t.x * t.y) + .012) * smoothstep(1., .1, d) - .1, 0., 1.); a *= .55 + .45 * sin(T * (1.5 + h.x * 2.) + h.y * 6.3); l = 1.6;'
  };
  function shade(hex, by) { return '#' + [1, 3, 5].map(function (i) { var x = parseInt(hex.substr(i, 2), 16); x = Math.round(by > 0 ? x + (255 - x) * by : x * (1 + by)); return (x < 16 ? '0' : '') + x.toString(16); }).join(''); }
  function thing(e) {                                        // шесть слоёв: дальние мелкие и частые, ближние крупные и редкие
    var S = e.type, it = THINGS[S], bird = S === 'bird', glow = it.glow || 0, layers = it.far ? 3 : 6, way = it.way, some = Math.min((e.amount || 1) * (it.some || 1), 2.4), v = 0.09 * (e.speed || 1);
    var c1 = v3(e.color || it.own[0]), c2 = v3(e.color ? shade(e.color, S === 'leaf' ? -0.25 : 0.3) : it.own[1]), turns = !(bird || glow || S === 'bubble'), flat = !turns || S === 'butterfly' || S === 'heart';
    if (e.dir) { way = bird ? [e.dir[0] < 0 ? -1 : 1, -0.04] : [e.dir[0] + 0.18 * Math.abs(e.dir[1]), e.dir[1] + 0.12 * Math.abs(e.dir[0])]; }
    return '{ vec3 amb = mix(vec3(lum(wide(uv))), wide(uv), .45) * 1.35 + .36; for (int i = 0; i < ' + layers + '; i++) { float fi = float(i) / ' + f(layers - 1) + ', near = ' + 'mix(' + f(it.far || 0.42) + ', ' + f(bird ? 1.3 : 1.55) + ', fi * fi)' + ', rad = ' + f(0.0158 * it.big * (e.scale || 1)) + ' * near' + (S === 'heart' ? ' * (1. + beat * .25)' : '') + ', z = ' + f(bird ? 0.075 : 0.088) + ' / ' + f(0.0158 * it.big * (e.scale || 1)) + ' / near;' +
      'vec2 way = ' + v2(way[0] * v, way[1] * v) + ' * near, q = (p - way * T + vec2(sin(T * .31 + fi * 9.), cos(T * .27 + fi * 5.)) * ' + f(0.0016 * it.sway) + ') * z + vec2(float(i) * 7.31, float(i) * 3.77);' +
      'vec4 h = h4(floor(q) + float(i) * 41.); if (h.z < ' + f(bird ? (0.08 + 0.22 * some) * Math.max(e.scale || 1, 1) : 0.04 + 0.25 * some) + ' * min(k, 2.) * mix(' + (it.far ? '.55' : '.3') + ', 1., fi)) { vec4 g = h4(floor(q) + float(i) * 41. + 97.);' +
      'vec2 t = (fract(q) - .5 - (h.xy - .5) * .5 - vec2(sin(T * (.5 + g.x) + g.y * 6.3), cos(T * (.4 + g.y) + g.x * 6.3) * .5) * ' + f(0.017 * it.sway) + ') / z / (rad * (.7 + .6 * g.z));' +
      (bird && way[0] < 0 ? 't.x = -t.x;' : '') + (turns ? 'float an = ' + (S === 'heart' || S === 'butterfly' ? '(g.w - .5) * 1.1 + sin(T * .8 + h.w * 9.) * .3' : 'g.w * 6.28 + T * (g.x - .5) * ' + f(0.45 * it.sway) + ' + sin(T * .9 + h.w * 9.) * .5') + '; t = mat2(cos(an), sin(an), -sin(an), cos(an)) * t;' : '') +
      (flat ? '' : 'float tl = cos(T * (.5 + 1.1 * g.y) * ' + f(0.35 + 0.13 * it.sway) + ' + g.z * 6.3); t.x /= .22 + .78 * abs(tl);') +      // поворачивается к нам то плашмя, то ребром
      'if (dot(t, t) < 2.2) { vec2 o = t; float a = 0., l = 1.; vec3 tint = vec3(1.); ' + (FORM[S] || 'float d = length(t); a = exp(-d * d * 7.) * smoothstep(1., .6, d);').replace('LOOK', e.color ? 'vec3(1.)' : 'mix(vec3(1.), vec3(.1, .11, .14), smoothstep(.16, .3, lum(wide(uv))))') + (flat ? '' : 'l *= tl > 0. ? 1. : .8;') +
      'vec3 own = ' + (S === 'confetti' && !e.color ? '.58 + .42 * cos(6.3 * (h.w + vec3(0., .33, .67)))' : 'mix(' + c1 + ', ' + c2 + ', ' + (S === 'butterfly' ? 'step(.5, h.w)' : 'h.w') + ') * tint') + ';' +
      'vec3 col = own * l * ' + (glow ? 'mix(min(amb, 1.1), vec3(1.25), ' + f(Math.min(glow / 6, 1)) + ') * (1. + beat * .5)' : bird ? '(.5 + .5 * amb)' : S === 'confetti' ? 'min(amb + .38, 1.15)' : 'min(amb, 1.1)') + ' * mix(.72, 1., fi);' + (bird ? 'col = mix(wide(uv), col, mix(.6, 1., fi));' : '') +      // дальние птицы в дымке
      'float on = min(k * 4., 1.) * m' + (S === 'spark' && e.at ? ' * smoothstep(.62, 0., length((p - ' + v2(e.at[0] * A, e.at[1]) + ') * vec2(1.25, .8)))' : '') + (bird ? '' : ' * depthOcc(uv, mix(.24, .95, fi))') + '; a *= on' + (bird ? ' * .85' : ' * mix(.75, 1., fi)') + ';' +      // искры держатся у огня; частицы уважают глубину
      (glow > 5 ? 'c += col * a * (1. - c * .6);' : 'c = mix(c, col, min(a, 1.));') + (glow ? 'c += own * exp(-dot(o, o) * 1.4) * ' + f(glow * 0.035) + ' * on;' : '') + ' live = max(live, a); } } } }';
  }
  Object.keys(THINGS).forEach(function (S) { DRAW[S] = thing; });

  function wind(e) {                                         // волосы и одежда на человеке: волны бегут от корней к кончикам. В слое e.field: rg куда растут, b сколько от головы, a насколько свободны
    var cloth = e.kind === 'cloth';
    return 'vec4 g = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(e.field) + '), 0.); if (g.a > .004) { vec2 way = normalize(g.rg * 2. - 1. + 1e-4), across = vec2(-way.y, way.x); float x = g.b * 4., y = atan(way.x, way.y), gust = .55 + .75 * n1(vec2(T * .31, 3.)) + beat * .45;' +
      'float wave = sin(6.283 * (x * ' + (cloth ? '.34' : '.38') + ' - T * .42) + y * 2.5) * .55 + sin(6.283 * (x * .7 - T * .71) + y * 5.5 + 1.7) * .22 + (fbm(vec2(x * .7 - T * .9, y * 1.5)) - .5) * .9;' +
      'vec2 v = ((across * wave + way * (fbm(vec2(y * 3.5, x * .5 - T * .8)) - .5) * .35) * gust' + (cloth ? '' : ' + across * (n1(vec2(y * 26., x * 1.6 - T * 1.6)) - .5) * .23') + ') * g.a * k * ' + f(e.much) + ' / vec2(A, 1.);' +
      'float a = textureLod(' + e.mask + 'uv + v, 0.).' + e.part + '; if (max(m, a) > .003) { c = mix(mix(c, fill(uv, ' + f(e.fill) + '), m), pic(uv + v), a); live = max(live, max(m, a)); } }';
  }
  function glass(e) {                                        // дождь за окном: струи за стеклом, капли на стекле, редкие дорожки
    var h = Math.max(e.b[3] - e.b[1], 0.05), top = e.b[1];
    return '{ float H = ' + f(h) + '; vec2 g = (p - vec2(0., ' + f(top) + ')) / H; vec3 w = max(c + (lod(uv, 2.) - pic(uv)) * .55, 0.); float a = 0.;' +
      'for (int i = 0; i < 5; i++) { float fi = float(i), z = 1. + fi * .6; vec2 q = vec2((g.x + g.y * ' + f(e.slant === undefined ? 0.06 : e.slant) + ' + fi * 3.17) * 26. * z, g.y * 1.5 * z); float col = floor(q.x); vec4 h = h4(vec2(col, fi * 31. + 7.)); q.y = q.y * (.8 + .5 * h.x) - T * (2.3 + 1.2 * h.y) + h.z * 19.;' +
      'vec4 r = h4(vec2(col * 3. + 11., floor(q.y) + fi * 17.)); float y = fract(q.y), x = abs(fract(q.x) - .5 - (r.x - .5) * .5), len = .25 + .4 * r.y, wd = 26. * z * mix(1.5, .8, fi / 4.) / (FINE * H); a += smoothstep(0., len, y) * smoothstep(len + .03, len, y) * smoothstep(wd, 0., x) * step(r.z, .5) * mix(.5, .28, fi / 4.); }' +
      'vec3 amb = wide(uv) * .9 + soft(uv) * .8 + .05; w += amb * a * k; w = mix(w, amb * .6, .12 * min(k, 1.));' +
      // капли на стекле: в каждой перевёрнутый кусочек улицы
      'vec2 bend = vec2(0.); float wet = 0., edge = 0.; for (int i = 0; i < 3; i++) { float fi = float(i), sz = 15. + fi * 13.; vec2 q = g * sz; vec4 h = h4(floor(q) + fi * 71.); float life = fract(T * (.02 + .035 * h.w) + h.z); vec2 o = fract(q) - .5 - (h.xy - .5) * .55; o.y *= .82; float r = (.09 + .2 * h.x * h.x) * smoothstep(0., .12, life) * smoothstep(1., .85, life) * step(h.y, .52), dd = length(o);' +
      'if (dd < r) { bend = o / r; wet = smoothstep(r, r * .75, dd); } }' +
      '{ float n = floor(g.x * 8.); vec4 h = h4(vec2(n, 91.)); float per = 7. + 10. * h.x, ph = fract(T / per + h.y); vec4 r = h4(vec2(n, floor(T / per + h.y) + 5.)); float y = -.1 + 1.25 * ph + sin(ph * 34. + r.x * 6.) * .012, x = (n + .5 + (r.x - .5) * .55) / 8. + sin(g.y * 31. + r.y * 9.) * .003; vec2 o = vec2(g.x - x, (g.y - y) * .72); float dd = length(o) / .0115;' +
      'if (r.z < .7) { if (dd < 1.) { bend = o / .0115; wet = smoothstep(1., .7, dd); } else if (g.y < y && abs(o.x) < .005) { float tr = smoothstep(y - .55, y, g.y); bend = vec2(o.x / .005, 0.) * .5; wet = max(wet, tr * smoothstep(.005, .002, abs(o.x)) * .7); } } }' +
      'if (wet > 0.) { vec3 dr = pic(uv - bend * vec2(1. / A, 1.) * .045 * H) * 1.08; dr *= 1. + bend.y * .45; dr += amb * smoothstep(.35, .0, distance(bend, vec2(-.35, -.45))) * .5; w = mix(w, dr, wet * min(k, 1.) * .92); }' +
      'c = mix(c, w, m' + FX.filter(function (x) { return x.type === 'smoke' && x.front; }).map(function (x) { return ' * (1. - .7 * plume' + x.i + '(uv))'; }).join('') + '); live = max(live, m); }';      // пар в комнате ближе стекла
  }

  var LATE = {                                               // поверх всего: свет не закрывают ни облака, ни дождь
    lightning: function (e) {                                // нарисованная или процедурная ветвящаяся молния + засветка туч и рельефа по нормалям глубины
      var x = (e.b[0] + e.b[2]) / 2, y = (e.b[1] + e.b[3]) / 2;
      var nFlash = depthLayer > 0 ? ' * mix(1., clamp(dot(dNormal(uv), normalize(vec3(-r, .35))) * .65 + .6, .35, 1.4), depthK)' : '';
      if (e.fresh) {
        var hc = e.color ? v3(e.color) : 'vec3(.62, .78, 1.15)';
        return '{ float g = abs(G[' + e.i + ']); if (g > .003) { float sid = floor((Te - 40.) / 10.), rx = mix(' + f(e.b[0] + (e.b[2] - e.b[0]) * 0.18) + ', ' + f(e.b[2] - (e.b[2] - e.b[0]) * 0.18) + ', fract(sin(sid * 91.7) * 43758.5));' +
          'float y0 = ' + f(e.b[1]) + ', y1 = ' + f(e.b[3]) + ', t = clamp((uv.y - y0) / max(y1 - y0, .1), 0., 1.);' +
          'vec2 r = (uv - vec2(rx, mix(y0, y1, .45))) * vec2(A, 1.);' +
          'c += (c * 1.05 + wide(uv) * .35 + .05) * (1. - min(c, 1.)) * ' + (e.color ? 'mix(vec3(.82, .91, 1.12), ' + hc + ', .55)' : 'vec3(.82, .91, 1.12)') + ' * g * min(k, 1.5) * exp(-dot(r, r) * 3.2)' + nFlash + ';' +
          'if (G[' + e.i + '] > 0. && m > .02) {' +
            'float bend = (fbm(vec2(t * 7.5, sid * 13.7)) - .5) * .24 + (n1(vec2(t * 28., sid * 31.1)) - .5) * .042;' +
            'float bx = rx + bend / A, d0 = abs(uv.x - bx) * A;' +
            'float b1 = max(0., t - .28), bx1 = bx + (b1 * .32 + (n1(vec2(b1 * 22., sid * 5.3)) - .5) * .04) / A, d1 = t > .28 ? abs(uv.x - bx1) * A : 9., f1 = smoothstep(.28, .33, t) * smoothstep(.78, .56, t);' +
            'float b2 = max(0., t - .46), bx2 = bx - (b2 * .28 + (n1(vec2(b2 * 20., sid * 17.9)) - .5) * .035) / A, d2 = t > .46 ? abs(uv.x - bx2) * A : 9., f2 = smoothstep(.46, .51, t) * smoothstep(.92, .68, t);' +
            'float core = exp(-d0 * 440.) + .6 * f1 * exp(-d1 * 560.) + .55 * f2 * exp(-d2 * 580.);' +
            'float halo = exp(-d0 * 52.) * .42 + f1 * exp(-d1 * 72.) * .18 + f2 * exp(-d2 * 76.) * .15;' +
            'float taper = smoothstep(0., .05, t) * smoothstep(1.02, .74, t);' +
            'vec3 boltC = (vec3(1., 1., 1.) * core * 1.55 + ' + hc + ' * halo) * taper * m * min(g * 1.9, 1.4) * k;' +
            'c += boltC; live = max(live, min(lum(boltC), 1.)); } } }';
      }
      return 'float g = abs(G[' + e.i + ']); if (g > .003) { if (G[' + e.i + '] > 0.) { c *= mix(vec3(1.), 1. / max(fill(uv, ' + f(e.dusk) + '), .2), min(g * 1.5, 1.) * min(k, 1.)); } vec2 r = (uv - vec2(G[' + e.i + '] < 0. ? ' + f((x + 0.45) % 1) + ' : ' + f(x) + ', ' + f(y) + ')) * vec2(A, 1.); c += (c * 1.2 + wide(uv) * .3) * (1. - min(c, 1.)) * vec3(.85, .93, 1.1) * g * min(k, 1.5) * exp(-dot(r, r) * 4.)' + nFlash + ';' +
        'if (G[' + e.i + '] > 0.) { vec3 bc = max(pic(uv) - fill(uv, ' + f(e.fill) + '), 0.) * m * min(g * 2., 1.4) * k; c += bc; live = max(live, min(lum(bc), 1.)); } }';
    }
  };
  // Вспышка: первая через пару секунд, дальше раз в 5-15. Два мягких удара подряд: мигать чаще трёх раз в секунду нельзя. Меньше нуля: сверкает за тучами
  function flash() {
    var t = eyeTime - 40, n = Math.floor(t / 10), h = Math.sin(n * 12.9898) * 43758.5453, u;
    function hit(t, by) { return t < 0 ? 0 : t < 0.07 ? t / 0.07 : Math.exp((0.07 - t) * by); }
    h -= Math.floor(h); u = t - n * 10 - (n ? 5.5 * h : 2.3); return (hit(u, 6) + 0.7 * hit(u - 0.34, 2.4)) * (n % 3 === 2 ? -0.7 : 1);
  }

  // ---- поля чисел: размытие и продолжение области за её края ----
  function mean(src, r, down) {                              // среднее по прямоугольнику: бегущая сумма по строкам и столбцам
    var tmp = new Float32Array(src.length), out = new Float32Array(src.length), x, y, sum, n;
    for (y = 0; y < MH; y++) { sum = 0; n = 0;
      for (x = -r; x < MW; x++) { if (x + r < MW) { sum += src[y * MW + x + r]; n++; } if (x - r > 0) { sum -= src[y * MW + x - r - 1]; n--; } if (x >= 0) { tmp[y * MW + x] = sum / n; } } }
    r = down === undefined ? r : down;
    for (x = 0; x < MW; x++) { sum = 0; n = 0;
      for (y = -r; y < MH; y++) { if (y + r < MH) { sum += tmp[(y + r) * MW + x]; n++; } if (y - r > 0) { sum -= tmp[(y - r - 1) * MW + x]; n--; } if (y >= 0) { out[y * MW + x] = sum / n; } } }
    return out;
  }
  function map(a, b, fn) { var o = new Float32Array(a.length), i; for (i = 0; i < a.length; i++) { o[i] = fn(a[i], b[i]); } return o; }
  function spread(px, m) {                                   // продолжить область за её края: чем закрыть место скалы или человека
    var out = new Uint8Array(MW * MH * 4), left = new Float32Array(MW * MH).fill(1), sum = [0, 1, 2].map(function () { return new Float32Array(MW * MH); }), ch, i;
    var src = [0, 1, 2].map(function (c) { var a = new Float32Array(MW * MH); for (i = 0; i < a.length; i++) { a[i] = px[4 * i + c] * m[i]; } return a; });
    [2, 7, 20, 60, 170].forEach(function (r) {
      var w = mean(m, r), col = src.map(function (a) { return mean(a, r); });
      for (i = 0; i < w.length; i++) { if (left[i] > 0.003 && w[i] > 1e-4) { var a = left[i] * Math.min(1, w[i] * 3); for (ch = 0; ch < 3; ch++) { sum[ch][i] += a * col[ch][i] / w[i]; } left[i] -= a; } }
    });
    for (i = 0; i < left.length; i++) { for (ch = 0; ch < 3; ch++) { out[4 * i + ch] = left[i] < 0.98 ? sum[ch][i] / (1 - left[i]) : px[4 * i + ch]; } out[4 * i + 3] = 255; }
    return out;
  }
  function maskBox(m) {
    var x0 = MW, y0 = MH, x1 = -1, y1 = -1, x, y, row;
    for (y = 0; y < MH; y++) {
      row = y * MW;
      for (x = 0; x < MW; x++) {
        if (m[row + x] >= 0.004) {
          if (x < x0) { x0 = x; } if (x > x1) { x1 = x; }
          if (y < y0) { y0 = y; } if (y > y1) { y1 = y; }
        }
      }
    }
    return x1 < x0 ? null : { x0: x0, y0: y0, x1: x1, y1: y1 };
  }
  // Куда сдвинута каждая точка на полном вдохе: подъём и расправление плеч/груди (без искажения лица), плюс слой e.sways:
  // плавный маятник корпуса и головы (жёсткий поворот вокруг опоры) + запаздывающий микро-наклон головы в такт дыханию
  function inhale(e, m, layers, box) {
    var out = new Uint8Array(4 * MW * MH).fill(127), i; function ease(a, b, v) { v = Math.min(1, Math.max(0, (v - a) / (b - a))); return v * v * (3 - 2 * v); }
    var people = e.people || [];
    if (!people.length) { e.much = 0; e.swayMuch = 0; e.sways = []; return out; }
    var maxU = Math.max.apply(null, people.map(function (h) { return h.size || 0; }));
    if (!(maxU > 0)) { e.much = 0; e.swayMuch = 0; e.sways = []; return out; }
    box = box === undefined ? maskBox(m) : box;
    e.much = 0.036 * maxU; e.swayMuch = 0.044 * maxU; e.sways = [];
    if (!box) { return out; }
    var invMuch = 1 / e.much, invSwMuch = 1 / e.swayMuch, invMW = A / MW, invMH = 1 / MH;
    people.forEach(function (h, n) {
      var u = h.size, invU = 1 / u, nx = h.root[0] * A, ny = h.root[1], dx = h.down[0], dy = h.down[1], chest = h.body[0], half = h.body[1], low = h.body[2];
      var swBuf = n < 2 ? new Uint8Array(4 * MW * MH).fill(127) : null, swPx = 0;
      var pivT = h.animal ? 0.65 * low : (ny + 0.85 * low * u < 1.18 ? 0.85 * low : 0.35);
      var pivX = nx + dx * pivT * u, pivY = ny + dy * pivT * u, k = n % 2 * 2;
      var limB = 0.028 * u, limH = 0.024 * u, invHalf = 1 / Math.max(half, 0.5), invS1 = 1 / (1.2 * half), invS2 = 1 / (1.2 * Math.max(half, 1.3));
      for (var y = box.y0; y <= box.y1; y++) {
        var py = (y + 0.5) * invMH, row = y * MW;
        for (var x = box.x0; x <= box.x1; x++) {
          i = row + x;
          var mv = m[i];
          if (mv < 0.004) { continue; }
          var px = (x + 0.5) * invMW;
          var qx = px - nx, qy = py - ny, t = (qx * dx + qy * dy) * invU, s = (qx * dy - qy * dx) * invU;
          if (t > low + 0.25 || t < -4 || s > 5 || s < -5) { continue; }
          var sf = s * (t < 0 ? invS2 : invS1); sf *= sf;
          var far = sf * sf, env = far > 11 ? 0 : Math.exp(-far);
          if (t <= low && env > 0) {
            var up = env * (t < 0.3 ? 0.8 + 0.2 * ease(-0.1, 0.3, t) : 1 - ease(chest, low, t)) * 0.029 * u * mv;
            var shOpen = ease(0.02, 0.32, t) * (1 - ease(0.60 * chest, low, t)) * 0.008 * s * u * mv;
            var wide = env * (ease(0.1, chest, t) * (1 - ease(chest, low, t)) * 0.014 * s * u * mv + shOpen);
            out[4 * i + k] = 127 + 127 * Math.max(-1, Math.min(1, (dx * up - dy * wide) * invMuch));
            out[4 * i + k + 1] = 127 + 127 * Math.max(-1, Math.min(1, (dy * up + dx * wide) * invMuch));
          }
          if (swBuf) {
            // 1. Жёсткий маятник корпуса и головы вокруг опоры (пояс или шея) + мягкий перекат плеч
            var rx = px - pivX, ry = py - pivY, above = ease(-0.18 * u, 0.45 * u, -(rx * dx + ry * dy));
            var wSw = env * above * mv, sx1 = 0, sy1 = 0;
            if (wSw > 0.004) {
              var angB = 0.032, vx = -ry * angB, vy = rx * angB, vl = Math.sqrt(vx * vx + vy * vy);
              if (vl > limB) { var scB = limB / vl; vx *= scB; vy *= scB; }
              var shRoll = ease(0.04, 0.30, t) * (1 - ease(0.65 * chest, low, t)) * Math.max(-1, Math.min(1, s * invHalf)) * 0.005 * u;
              sx1 = (vx + dx * shRoll) * wSw; sy1 = (vy + dy * shRoll) * wSw;
            }
            // 2. Запаздывающий микро-наклон и кивок головы вокруг шеи (строго жёстко по лицу, без деформации черт)
            var wHd = 0, sx2 = 0, sy2 = 0;
            if (!h.animal && t < 0.28) {
              var hs = s / 1.55; hs *= hs; hs *= hs;
              if (hs <= 11) { wHd = (1 - ease(-0.12, 0.28, t)) * Math.exp(-hs) * mv; }
            }
            if (wHd > 0.004) {
              var angH = 0.022, hx = -qy * angH + dx * 0.008 * u, hy = qx * angH + dy * 0.008 * u, hl = Math.sqrt(hx * hx + hy * hy);
              if (hl > limH) { var scH = limH / hl; hx *= scH; hy *= scH; }
              sx2 = hx * wHd; sy2 = hy * wHd;
            }
            if (sx1 || sy1 || sx2 || sy2) {
              swBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, sx1 * invSwMuch));
              swBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, sy1 * invSwMuch));
              swBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, sx2 * invSwMuch));
              swBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, sy2 * invSwMuch));
              if (wSw > 0.08 || wHd > 0.08) { swPx++; }
            }
          }
        }
      }
      if (swBuf) { e.sways.push(swPx >= 18 ? layers.push(swBuf) - 1 : 0); }
    });
    return out;
  }
  // Вторичная физика тела (люди и животные): 4 раздельных слоя — грудь (выраженная 2.2x упругость), руки, бёдра/хвост, ноги/лапы
  function bodyPhys(e, m, inner, layers, box) {
    function ease(a, b, v) { v = Math.min(1, Math.max(0, (v - a) / (b - a))); return v * v * (3 - 2 * v); }
    var people = e.people || [];
    if (!people.length) { e.physMuch = 0; e.phys = []; return; }
    var maxU = Math.max.apply(null, people.map(function (h) { return h.size || 0; }));
    if (!(maxU > 0)) { e.physMuch = 0; e.phys = []; return; }
    box = box === undefined ? maskBox(m) : box;
    e.physMuch = 0.088 * maxU; e.phys = [];
    if (!box) { return; }
    var invPM = 1 / e.physMuch, invMW = A / MW, invMH = 1 / MH;
    people.slice(0, 2).forEach(function (h) {
      var u = h.size, atX = h.at[0] * A, atY = h.at[1], nx = h.root[0] * A, ny = h.root[1], dx = h.down[0], dy = h.down[1];
      var pose = h.pose, parts = h.parts, i, x, y, row;
      var chBuf = (!parts || parts.chest !== false) ? new Uint8Array(4 * MW * MH).fill(127) : null;
      var lmBuf = null, hpBuf = null, lgBuf = null, hasCh = false, hasLm = false, hasHp = false, hasLg = false, chPx = 0, lmPx = 0, hpPx = 0, lgPx = 0;

      if (h.animal) {
        // Животное (RTMPose-m AP-10K: 17 точек): грудь/рёбра вдоль хребта и все 4 лапы с фиксацией ступней на опоре (бёдра для животных отключены)
        var spLen = Math.max(0.8 * u, h.body[2] * u * 0.72), tDown = [dx, dy], shAxis = [dy, -dx];
        var tailP = [nx + tDown[0] * spLen, ny + tDown[1] * spLen];
        if (pose && pose.length >= 17) {
          if (pose[4][2] > 0.26) {
            tailP = [pose[4][0] * A, pose[4][1]];
            var tx0 = tailP[0] - nx, ty0 = tailP[1] - ny, tl0 = Math.sqrt(tx0 * tx0 + ty0 * ty0);
            if (tl0 > 0.35 * u) { tDown = [tx0 / tl0, ty0 / tl0]; shAxis = [tDown[1], -tDown[0]]; spLen = tl0; }
          }
        }
        var aLegs = [];
        if (pose && pose.length >= 17) {
          [[5, 6, 7, 1], [8, 9, 10, -1], [11, 12, 13, -1], [14, 15, 16, 1]].forEach(function (ch) {
            var a0 = pose[ch[0]], a1 = pose[ch[1]], a2 = pose[ch[2]];
            if (a0[2] < 0.26 || a1[2] < 0.26) { return; }
            var p0 = [a0[0] * A, a0[1]], p1 = [a1[0] * A, a1[1]], abx1 = p1[0] - p0[0], aby1 = p1[1] - p0[1], l1sq = abx1 * abx1 + aby1 * aby1, l1 = Math.sqrt(l1sq);
            if (l1 < 0.14 * u) { return; }
            var p2 = [a2[0] * A, a2[1]], abx2 = p2[0] - p1[0], aby2 = p2[1] - p1[1], l2sq = abx2 * abx2 + aby2 * aby2, l2 = Math.sqrt(l2sq), hasP = a2[2] > 0.24 && l2 > 0.12 * u;
            var lx = (hasP ? p2[0] : p1[0]) - p0[0], ly = (hasP ? p2[1] : p1[1]) - p0[1], ll = Math.sqrt(lx * lx + ly * ly) || 1;
            aLegs.push({ p0: p0, p1: p1, abx1: abx1, aby1: aby1, inv1: 1 / (l1sq || 1e-6), abx2: abx2, aby2: aby2, inv2: 1 / (l2sq || 1e-6), hasP: hasP, px: -ly / ll, py: lx / ll, sgn: ch[3] });
          });
        }
        if (aLegs.length) { lgBuf = new Uint8Array(4 * MW * MH).fill(127); }
        var radA = Math.max(0.22 * u, 0.36 * spLen), rLegA = Math.max(0.14 * u, 0.22 * spLen);
        var invRadA2 = 1 / (radA * radA), invSp32_2 = 1 / ((0.32 * spLen) * (0.32 * spLen)), invRLegA2 = 1 / (rLegA * rLegA), invRLegA2_85 = 1 / ((0.85 * rLegA) * (0.85 * rLegA));
        var headR = 0.78 * u, headRFull2 = (0.95 * headR) * (0.95 * headR), invHeadR = 1 / headR;
        for (y = box.y0; y <= box.y1; y++) {
          var py = (y + 0.5) * invMH; row = y * MW;
          for (x = box.x0; x <= box.x1; x++) {
            i = row + x;
            var mv = m[i];
            if (mv < 0.004) { continue; }
            var px = (x + 0.5) * invMW;
            var hdx = px - atX, hdy = py - atY, hd2 = hdx * hdx + hdy * hdy;
            var notHead = hd2 >= headRFull2 ? 1 : ease(0.55, 0.95, Math.sqrt(hd2) * invHeadR);
            if (notHead < 0.004) { continue; }
            var rx = px - nx, ry = py - ny, td = rx * tDown[0] + ry * tDown[1], ts = rx * shAxis[0] + ry * shAxis[1];
            if (chBuf && inner[i] > 0.01 && td > -0.14 * spLen && td < 0.90 * spLen) {
              var dtC = td - 0.36 * spLen, exC = dtC * dtC * invSp32_2 + ts * ts * invRadA2;
              if (exC <= 11) {
                var wC = Math.exp(-exC) * ease(-0.14 * spLen, 0.08 * spLen, td) * (1 - ease(0.62 * spLen, 0.90 * spLen, td)) * inner[i] * notHead;
                if (wC > 0.005) {
                  var expA = 0.032 * u * wC * (ts / (radA + 1e-4)), liftA = 0.030 * u * wC;
                  chBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, (-shAxis[0] * expA) * invPM));
                  chBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, (-shAxis[1] * expA - liftA) * invPM));
                  chBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, (-shAxis[0] * 0.018 * u * wC) * invPM));
                  chBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, (-shAxis[1] * 0.018 * u * wC) * invPM));
                  hasCh = true;
                }
              }
            }
            if (lgBuf) {
              var lx1 = 0, ly1 = 0, lx2 = 0, ly2 = 0;
              for (var al = 0; al < aLegs.length; al++) {
                var lg = aLegs[al];
                var u1 = Math.max(0, Math.min(1, ((px - lg.p0[0]) * lg.abx1 + (py - lg.p0[1]) * lg.aby1) * lg.inv1));
                var d1x = px - (lg.p0[0] + lg.abx1 * u1), d1y = py - (lg.p0[1] + lg.aby1 * u1), e1 = (d1x * d1x + d1y * d1y) * invRLegA2;
                var w1 = e1 > 11 ? 0 : Math.exp(-e1) * ease(0.05, 0.75, u1), w2 = 0;
                if (lg.hasP) {
                  var u2 = Math.max(0, Math.min(1, ((px - lg.p1[0]) * lg.abx2 + (py - lg.p1[1]) * lg.aby2) * lg.inv2));
                  var d2x = px - (lg.p1[0] + lg.abx2 * u2), d2y = py - (lg.p1[1] + lg.aby2 * u2), e2 = (d2x * d2x + d2y * d2y) * invRLegA2_85;
                  if (e2 <= 11) { w2 = Math.exp(-e2) * (1 - ease(0.15, 0.90, u2)); }
                }
                var wL = (w1 > w2 ? w1 : w2) * mv * notHead;
                if (wL > 0.005) {
                  lx1 += lg.px * 0.030 * u * wL; ly1 += lg.py * 0.030 * u * wL;
                  lx2 += lg.px * 0.016 * u * wL * lg.sgn; ly2 += lg.py * 0.016 * u * wL * lg.sgn;
                }
              }
              if (lx1 || ly1 || lx2 || ly2) {
                lgBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, lx1 * invPM));
                lgBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, ly1 * invPM));
                lgBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, lx2 * invPM));
                lgBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, ly2 * invPM));
                hasLg = true;
              }
            }
          }
        }
        e.phys.push({ chest: hasCh ? layers.push(chBuf) - 1 : 0, limbs: 0, hips: 0, legs: hasLg ? layers.push(lgBuf) - 1 : 0 });
        return;
      }

      // Человек (RTMPose-s 12 точек): ортогональные оси для груди и бёдер, упор рук на опору (йога/планка) и фиксация стоп на полу
      var hasSh = pose && pose[0][2] > 0.34 && pose[1][2] > 0.34;
      var shMid, shAxis, chDown, shW, tDown = [dx, dy], hipAxis, tLen = h.body[2] * u, hMid = null, hipW = 0;
      if (hasSh) {
        var lSh = [pose[0][0] * A, pose[0][1]], rSh = [pose[1][0] * A, pose[1][1]];
        shW = Math.max(0.45 * u, Math.hypot(lSh[0] - rSh[0], lSh[1] - rSh[1]));
        shMid = [(lSh[0] + rSh[0]) / 2, (lSh[1] + rSh[1]) / 2];
        shAxis = [(lSh[0] - rSh[0]) / shW, (lSh[1] - rSh[1]) / shW];
        var hipOk = pose[6][2] > 0.35 && pose[7][2] > 0.35 || Math.max(pose[6][2], pose[7][2]) > 0.42 && Math.min(pose[6][2], pose[7][2]) > 0.28;
        if (hipOk) {
          var lHp = [pose[6][0] * A, pose[6][1]], rHp = [pose[7][0] * A, pose[7][1]];
          hMid = [(lHp[0] + rHp[0]) / 2, (lHp[1] + rHp[1]) / 2];
          var hipSpan = Math.hypot(lHp[0] - rHp[0], lHp[1] - rHp[1]);
          hipW = Math.max(0.48 * shW, Math.min(1.15 * shW, Math.max(hipSpan * 1.55, 0.56 * shW)));
          var tx = hMid[0] - shMid[0], ty = hMid[1] - shMid[1], tl = Math.hypot(tx, ty);
          if (tl > 0.6 * u) { tDown = [tx / tl, ty / tl]; tLen = tl; }
        } else { tLen = Math.max(1.25 * shW, 1.75 * u); }
      } else {
        shMid = [nx + 0.28 * u * dx, ny + 0.28 * u * dy];
        shW = Math.max(0.75 * u, h.body[1] * 1.35 * u);
        shAxis = [dy, -dx];
      }
      chDown = [-shAxis[1], shAxis[0]]; if (chDown[0] * tDown[0] + chDown[1] * tDown[1] < 0) { chDown = [-chDown[0], -chDown[1]]; }
      hipAxis = [-tDown[1], tDown[0]]; if (hipAxis[0] * shAxis[0] + hipAxis[1] * shAxis[1] < 0) { hipAxis = [-hipAxis[0], -hipAxis[1]]; }
      var maxFootY = 0;
      if (pose && pose.length >= 12) { [8, 9, 10, 11].forEach(function (k0) { if (pose[k0][2] > 0.22) { maxFootY = Math.max(maxFootY, pose[k0][1]); } }); }
      var arms = [], legs = [];
      if (pose) {
        [[0, 2, 4, 1], [1, 3, 5, -1]].forEach(function (a) {
          var sh = pose[a[0]], el = pose[a[1]], wr = pose[a[2]];
          if (sh[2] < 0.34 || el[2] < 0.30) { return; }
          var sp = [sh[0] * A, sh[1]], ep = [el[0] * A, el[1]], abx1 = ep[0] - sp[0], aby1 = ep[1] - sp[1], l1sq = abx1 * abx1 + aby1 * aby1, l1 = Math.sqrt(l1sq);
          if (l1 < 0.20 * u) { return; }
          var wp = [wr[0] * A, wr[1]], l2 = Math.hypot(wp[0] - ep[0], wp[1] - ep[1]), hasW = wr[2] > 0.28 && l2 > 0.16 * u;
          var grounded = hasW && wp[1] > ep[1] + 0.14 * u && hMid && wp[1] > hMid[1] + 0.20 * u && (!maxFootY || wp[1] >= maxFootY - 0.10 * u);
          var hp = hasW ? (grounded ? wp : [wp[0] + 0.38 * (wp[0] - ep[0]), wp[1] + 0.38 * (wp[1] - ep[1])]) : null;
          var abx2 = hp ? hp[0] - ep[0] : 0, aby2 = hp ? hp[1] - ep[1] : 0, inv2 = hp ? 1 / (abx2 * abx2 + aby2 * aby2 || 1e-6) : 0;
          var ax = (hasW ? wp[0] : ep[0]) - sp[0], ay = (hasW ? wp[1] : ep[1]) - sp[1], al = Math.hypot(ax, ay) || 1;
          arms.push({ sp: sp, ep: ep, hp: hp, abx1: abx1, aby1: aby1, inv1: 1 / (l1sq || 1e-6), abx2: abx2, aby2: aby2, inv2: inv2, l1: l1, l2: l2, hasW: hasW, grounded: grounded, px: -ay / al, py: ax / al, sgn: a[3] });
        });
        if (pose.length >= 12) {
          [[6, 8, 10, 1], [7, 9, 11, -1]].forEach(function (lg) {
            var hp = pose[lg[0]], kn = pose[lg[1]], an = pose[lg[2]];
            if (hp[2] < 0.34 || kn[2] < 0.32) { return; }
            var p0 = [hp[0] * A, hp[1]], p1 = [kn[0] * A, kn[1]], abx1 = p1[0] - p0[0], aby1 = p1[1] - p0[1], l1sq = abx1 * abx1 + aby1 * aby1, l1 = Math.sqrt(l1sq);
            if (l1 < 0.22 * u) { return; }
            var p2 = [an[0] * A, an[1]], abx2 = p2[0] - p1[0], aby2 = p2[1] - p1[1], l2sq = abx2 * abx2 + aby2 * aby2, l2 = Math.sqrt(l2sq), hasA = an[2] > 0.28 && l2 > 0.18 * u;
            var grounded = hasA && p2[1] > p1[1] + 0.08 * u;
            var lx = (hasA ? p2[0] : p1[0]) - p0[0], ly = (hasA ? p2[1] : p1[1]) - p0[1], ll = Math.hypot(lx, ly) || 1;
            legs.push({ p0: p0, p1: p1, abx1: abx1, aby1: aby1, inv1: 1 / (l1sq || 1e-6), abx2: abx2, aby2: aby2, inv2: 1 / (l2sq || 1e-6), l1: l1, l2: l2, hasA: hasA, grounded: grounded, px: -ly / ll, py: lx / ll, sgn: lg[3] });
          });
        }
      }
      if (arms.length) { lmBuf = new Uint8Array(4 * MW * MH).fill(127); }
      if (hMid && (!parts || parts.hips !== false)) { hpBuf = new Uint8Array(4 * MW * MH).fill(127); }
      if (legs.length) { lgBuf = new Uint8Array(4 * MW * MH).fill(127); }
      var tBust = Math.min(0.46 * shW, 0.36 * tLen), radX = 0.26 * shW, radY = 0.24 * shW;
      var rArm1 = Math.min(0.36 * u, Math.max(0.15 * u, 0.20 * shW)), rArm2 = Math.min(0.30 * u, Math.max(0.13 * u, 0.17 * shW));
      var rLeg1 = Math.min(0.54 * u, Math.max(0.22 * u, 0.32 * shW)), rLeg2 = Math.min(0.42 * u, Math.max(0.16 * u, 0.24 * shW));
      var invHeadX = 1 / (1.05 * u), invHeadY = 1 / (1.18 * u);
      var invRA1_2 = 1 / (rArm1 * rArm1), invRA2_2 = 1 / (rArm2 * rArm2);
      var invRA1O = 1 / ((1.05 * rArm1) * (1.05 * rArm1)), invRA1C = 1 / ((0.60 * rArm1) * (0.60 * rArm1));
      var invRA2O = 1 / ((1.05 * rArm2) * (1.05 * rArm2)), invRA2C = 1 / ((0.62 * rArm2) * (0.62 * rArm2));
      var invRL1_2 = 1 / (rLeg1 * rLeg1), invRL2_2 = 1 / (rLeg2 * rLeg2);
      var invRadX2 = 1 / (radX * radX), invRadY2 = 1 / (radY * radY), invC32_2 = 1 / ((0.32 * shW) * (0.32 * shW)), invC26_2 = 1 / ((0.26 * shW) * (0.26 * shW));
      var invHipX2 = hipW ? 1 / ((0.62 * hipW) * (0.62 * hipW)) : 0, invHipY2 = hipW ? 1 / ((0.48 * hipW) * (0.48 * hipW)) : 0;
      var aD1 = new Float64Array(arms.length), aU1 = new Float64Array(arms.length), aD2 = new Float64Array(arms.length), aU2 = new Float64Array(arms.length);
      for (y = box.y0; y <= box.y1; y++) {
        var py = (y + 0.5) * invMH; row = y * MW;
        for (x = box.x0; x <= box.x1; x++) {
          i = row + x;
          var mv = m[i];
          if (mv < 0.004) { continue; }
          var px = (x + 0.5) * invMW;
          var hdx = (px - atX) * invHeadX, hdy = (py - atY) * invHeadY, hd2 = hdx * hdx + hdy * hdy;
          var notHead = hd2 >= 1.8225 ? 1 : ease(0.88, 1.35, Math.sqrt(hd2));
          if (notHead < 0.004) { continue; }
          var rx = px - shMid[0], ry = py - shMid[1], td = rx * chDown[0] + ry * chDown[1], ts = rx * shAxis[0] + ry * shAxis[1];
          // близость пикселя к рукам (считаем сегменты 1 раз и переиспользуем ниже в lmBuf)
          var armOcc = 0, armCoreAll = 0;
          for (var ak = 0; ak < arms.length; ak++) {
            var aa = arms[ak];
            var u1 = Math.max(0, Math.min(1, ((px - aa.sp[0]) * aa.abx1 + (py - aa.sp[1]) * aa.aby1) * aa.inv1));
            var d1x = px - (aa.sp[0] + aa.abx1 * u1), d1y = py - (aa.sp[1] + aa.aby1 * u1), d1sq = d1x * d1x + d1y * d1y;
            aD1[ak] = d1sq; aU1[ak] = u1;
            var e1o = d1sq * invRA1O;
            if (e1o <= 11) {
              var v1o = Math.exp(-e1o) * ease(0.04, 0.22, u1);
              if (v1o > armOcc) { armOcc = v1o; }
              var e1c = d1sq * invRA1C;
              if (e1c <= 11) { var v1c = Math.exp(-e1c) * ease(0.06, 0.25, u1); if (v1c > armCoreAll) { armCoreAll = v1c; } }
            }
            if (aa.hasW) {
              var u2 = Math.max(0, Math.min(1, ((px - aa.ep[0]) * aa.abx2 + (py - aa.ep[1]) * aa.aby2) * aa.inv2));
              var d2x = px - (aa.ep[0] + aa.abx2 * u2), d2y = py - (aa.ep[1] + aa.aby2 * u2), d2sq = d2x * d2x + d2y * d2y;
              aD2[ak] = d2sq; aU2[ak] = u2;
              var e2o = d2sq * invRA2O;
              if (e2o <= 11) {
                var v2o = Math.exp(-e2o);
                if (v2o > armOcc) { armOcc = v2o; }
                var e2c = d2sq * invRA2C;
                if (e2c <= 11) { var v2c = Math.exp(-e2c); if (v2c > armCoreAll) { armCoreAll = v2c; } }
              }
            }
          }
          var bustGeo = 0;
          if (td > 0.02 * shW && td < 1.15 * shW && Math.abs(ts) < 0.78 * shW) {
            var dtd = td - tBust, dtd2 = dtd * dtd, tsL = ts + 0.22 * shW, tsR = ts - 0.22 * shW;
            var gL = Math.exp(-tsL * tsL * invRadX2 - dtd2 * invRadY2);
            var gR = Math.exp(-tsR * tsR * invRadX2 - dtd2 * invRadY2);
            var gC = 0.45 * Math.exp(-ts * ts * invC32_2 - dtd2 * invC26_2);
            bustGeo = Math.min(1, gL + gR + gC) * ease(0.05 * shW, 0.22 * shW, td) * (1 - ease(0.74 * shW, 1.12 * shW, td)) * (1 - ease(0.48 * shW, 0.76 * shW, Math.abs(ts)));
          }
          // 1. Выраженная (2.2x) живая упругость груди/бюста (в ортогональных осях плеч, без затекания на бицепсы)
          if (chBuf && inner[i] > 0.01 && bustGeo > 0.005) {
            var wB = bustGeo * (1 - 0.85 * armCoreAll * ease(0.32 * shW, 0.50 * shW, Math.abs(ts))) * inner[i] * notHead;
            if (wB > 0.005) {
              var lift = 0.056 * u * wB, expS = 0.026 * u * wB * (ts / (0.48 * shW + 1e-4));
              var c1x = chDown[0] * lift - shAxis[0] * expS, c1y = chDown[1] * lift - shAxis[1] * expS;
              var sw = 0.024 * u * wB, tilt = 0.010 * u * wB * (ts / (0.42 * shW + 1e-4));
              var c2x = -shAxis[0] * sw + chDown[0] * tilt, c2y = -shAxis[1] * sw + chDown[1] * tilt;
              chBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, c1x * invPM));
              chBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, c1y * invPM));
              chBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, c2x * invPM));
              chBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, c2y * invPM));
              if (wB > 0.08) { chPx++; }
            }
          }
          // 2. Руки: свободные — мягкий двухкостный маятник; с упором кистей в пол (йога/планка) — ладони приклеены к опоре
          if (lmBuf) {
            var torsoCut = Math.min(1, bustGeo * 1.45) * (1 - armCoreAll);
            var u1x = 0, u1y = 0, u2x = 0, u2y = 0;
            for (var a = 0; a < arms.length; a++) {
              var ar = arms[a], eA1 = aD1[a] * invRA1_2, w1 = eA1 > 11 ? 0 : Math.exp(-eA1), w2 = 0;
              if (ar.hasW) { var eA2 = aD2[a] * invRA2_2; if (eA2 <= 11) { w2 = Math.exp(-eA2); } }
              if (!w1 && !w2) { continue; }
              if (ar.grounded) {
                var wG = Math.max(w1 * ease(0.06, 0.85, aU1[a]), ar.hasW ? w2 * (1 - ease(0.12, 0.85, aU2[a])) : 0) * mv * notHead * (1 - torsoCut);
                if (wG > 0.005) {
                  u1x += ar.px * 0.030 * u * wG; u1y += ar.py * 0.030 * u * wG;
                  u2x += ar.px * 0.015 * u * wG * ar.sgn; u2y += ar.py * 0.015 * u * wG * ar.sgn;
                }
              } else {
                var wA = Math.max(w1 * ease(0.05, 0.34, aU1[a]), ar.hasW ? w2 * ease(0.0, 0.28, aU2[a]) : 0) * mv * notHead * (1 - torsoCut);
                if (wA > 0.005) {
                  var vx = px - ar.sp[0], vy = py - ar.sp[1], vl = Math.sqrt(vx * vx + vy * vy), lim1 = 2.1 * ar.l1;
                  if (vl > lim1) { var sc1 = lim1 / vl; vx *= sc1; vy *= sc1; }
                  var ang1 = ar.sgn > 0 ? 0.052 : -0.058;
                  u1x += ang1 * vy * wA; u1y += -ang1 * vx * wA;
                }
                var wF = (ar.hasW ? w2 * ease(0.0, 0.28, aU2[a]) : 0) * mv * notHead * (1 - 0.8 * torsoCut);
                if (wF > 0.005) {
                  var fx = px - ar.ep[0], fy = py - ar.ep[1], fl = Math.sqrt(fx * fx + fy * fy), lim2 = 1.6 * ar.l2;
                  if (fl > lim2) { var sc2 = lim2 / fl; fx *= sc2; fy *= sc2; }
                  var ang2 = ar.sgn > 0 ? 0.068 : -0.074;
                  u2x += ang2 * fy * wF; u2y += -ang2 * fx * wF;
                }
              }
            }
            if (u1x || u1y || u2x || u2y) {
              lmBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, u1x * invPM));
              lmBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, u1y * invPM));
              lmBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, u2x * invPM));
              lmBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, u2y * invPM));
              if (Math.sqrt(u1x * u1x + u1y * u1y) + Math.sqrt(u2x * u2x + u2y * u2y) > 0.04 * e.physMuch) { lmPx++; }
            }
          }
          // 3. Бёдра / таз: строго ортогональный базис (tDown, hipAxis) + вычитание рук (никогда не залезают на предплечья!)
          if (hpBuf && inner[i] > 0.01) {
            var hx = px - hMid[0], hy = py - hMid[1], hd = hx * tDown[0] + hy * tDown[1], hs = hx * hipAxis[0] + hy * hipAxis[1];
            if (hd > -0.58 * hipW && hd < 0.72 * hipW && Math.abs(hs) < 0.90 * hipW) {
              var eH = hs * hs * invHipX2 + hd * hd * invHipY2;
              if (eH <= 11) {
                var wH = Math.exp(-eH) * ease(-0.56 * hipW, -0.16 * hipW, hd) * (1 - ease(0.32 * hipW, 0.70 * hipW, hd)) * (1 - 0.95 * armOcc) * inner[i] * notHead;
                if (wH > 0.005) {
                  var swH = 0.032 * u * wH, hTilt = 0.012 * u * wH * (hs / (0.5 * hipW + 1e-4));
                  var h1x = -hipAxis[0] * swH + tDown[0] * hTilt, h1y = -hipAxis[1] * swH + tDown[1] * hTilt;
                  var h2x = tDown[0] * 0.014 * u * wH - hipAxis[0] * 0.010 * u * wH * (hs / (0.5 * hipW + 1e-4));
                  var h2y = tDown[1] * 0.014 * u * wH - hipAxis[1] * 0.010 * u * wH * (hs / (0.5 * hipW + 1e-4));
                  hpBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, h1x * invPM));
                  hpBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, h1y * invPM));
                  hpBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, h2x * invPM));
                  hpBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, h2y * invPM));
                  if (wH > 0.08) { hpPx++; }
                }
              }
            }
          }
          // 4. Ноги: у стоящего персонажа стопы приклеены к полу (пик сдвига в коленях и бёдрах), у сидящего/свободных ног — мягкий маятник
          if (lgBuf) {
            var l1x = 0, l1y = 0, l2x = 0, l2y = 0;
            for (var g = 0; g < legs.length; g++) {
              var lg = legs[g];
              var lu1 = Math.max(0, Math.min(1, ((px - lg.p0[0]) * lg.abx1 + (py - lg.p0[1]) * lg.aby1) * lg.inv1));
              var ld1x = px - (lg.p0[0] + lg.abx1 * lu1), ld1y = py - (lg.p0[1] + lg.aby1 * lu1), eL1 = (ld1x * ld1x + ld1y * ld1y) * invRL1_2;
              var w1 = eL1 > 11 ? 0 : Math.exp(-eL1), w2 = 0, lu2 = 0;
              if (lg.hasA) {
                lu2 = Math.max(0, Math.min(1, ((px - lg.p1[0]) * lg.abx2 + (py - lg.p1[1]) * lg.aby2) * lg.inv2));
                var ld2x = px - (lg.p1[0] + lg.abx2 * lu2), ld2y = py - (lg.p1[1] + lg.aby2 * lu2), eL2 = (ld2x * ld2x + ld2y * ld2y) * invRL2_2;
                if (eL2 <= 11) { w2 = Math.exp(-eL2); }
              }
              if (!w1 && !w2) { continue; }
              if (lg.grounded) {
                var wG = Math.max(w1 * ease(0.05, 0.85, lu1), lg.hasA ? w2 * (1 - ease(0.12, 0.90, lu2)) : 0) * mv * notHead;
                if (wG > 0.005) {
                  l1x += lg.px * 0.032 * u * wG; l1y += lg.py * 0.032 * u * wG;
                  l2x += lg.px * 0.015 * u * wG * lg.sgn; l2y += lg.py * 0.015 * u * wG * lg.sgn;
                }
              } else {
                var wS1 = w1 * ease(0.08, 0.45, lu1) * mv * notHead;
                if (wS1 > 0.005) {
                  var vx1 = px - lg.p0[0], vy1 = py - lg.p0[1], vl1 = Math.sqrt(vx1 * vx1 + vy1 * vy1), lm1 = 1.9 * lg.l1;
                  if (vl1 > lm1) { var sl1 = lm1 / vl1; vx1 *= sl1; vy1 *= sl1; }
                  var la1 = lg.sgn * 0.038;
                  l1x += la1 * vy1 * wS1; l1y += -la1 * vx1 * wS1;
                }
                var wS2 = lg.hasA ? w2 * ease(0.0, 0.30, lu2) * mv * notHead : 0;
                if (wS2 > 0.005) {
                  var vx2 = px - lg.p1[0], vy2 = py - lg.p1[1], vl2 = Math.sqrt(vx2 * vx2 + vy2 * vy2), lm2 = 1.5 * lg.l2;
                  if (vl2 > lm2) { var sl2 = lm2 / vl2; vx2 *= sl2; vy2 *= sl2; }
                  var la2 = lg.sgn * 0.048;
                  l2x += la2 * vy2 * wS2; l2y += -la2 * vx2 * wS2;
                }
              }
            }
            if (l1x || l1y || l2x || l2y) {
              lgBuf[4 * i] = 127 + 127 * Math.max(-1, Math.min(1, l1x * invPM));
              lgBuf[4 * i + 1] = 127 + 127 * Math.max(-1, Math.min(1, l1y * invPM));
              lgBuf[4 * i + 2] = 127 + 127 * Math.max(-1, Math.min(1, l2x * invPM));
              lgBuf[4 * i + 3] = 127 + 127 * Math.max(-1, Math.min(1, l2y * invPM));
              if (Math.sqrt(l1x * l1x + l1y * l1y) + Math.sqrt(l2x * l2x + l2y * l2y) > 0.04 * e.physMuch) { lgPx++; }
            }
          }
        }
      }
      hasCh = chPx >= 18; hasLm = lmPx >= 18; hasHp = hpPx >= 18; hasLg = lgPx >= 18;
      e.phys.push({ chest: hasCh ? layers.push(chBuf) - 1 : 0, limbs: hasLm ? layers.push(lmBuf) - 1 : 0, hips: hasHp ? layers.push(hpBuf) - 1 : 0, legs: hasLg ? layers.push(lgBuf) - 1 : 0 });
    });
  }
  function growth(e, power) {                                // куда растут волосы и ткань: от ближайшей головы или от груди
    var out = new Uint8Array(4 * MW * MH), i, own = e.people.map(function (h) { return [h.from[0] * A, h.from[1], h.size]; });
    for (i = 0; i < MW * MH; i++) {
      var x = (i % MW + 0.5) / MW * A, y = ((i / MW | 0) + 0.5) / MH, best = own[0], far = 1e9; own.forEach(function (o) { var r = Math.hypot(x - o[0], y - o[1]) / o[2]; if (r < far) { far = r; best = o; } });
      out[4 * i] = 127.5 + 127 * (x - best[0]) / (far * best[2] || 1); out[4 * i + 1] = 127.5 + 127 * (y - best[1]) / (far * best[2] || 1); out[4 * i + 2] = Math.min(255, far * 63.75); out[4 * i + 3] = power[i];
    }
    return out;
  }
  function blurred(px, r, down) {
    var out = new Uint8Array(px.length), c, i, a;
    for (c = 0; c < 3; c++) { a = new Float32Array(MW * MH); for (i = 0; i < a.length; i++) { a[i] = px[4 * i + c]; } a = mean(mean(mean(a, r, down), r, down), r, down); for (i = 0; i < a.length; i++) { out[4 * i + c] = a[i]; } }
    return out;
  }

  // Облака отдельно от неба: насколько каждая точка отличается от чистого неба. При луне и солнце меряем в долях яркости
  // неба: уплыв от луны, облако темнеет. Картинку неба без скал и луны готовит sky.js
  function clouds(e, image, layers) {
    var W = image.naturalWidth, H = image.naturalHeight, b = e.b, a = e.cut, lit = layers[e.glow], calm = new Uint8Array(MW * MH * 4), out = new Float32Array(4 * W * H), v = [0, 0, 0], x, y, i, j, c, px, light;
    function board(w, h) { var cv = document.createElement('canvas'); cv.width = w; cv.height = h; return cv.getContext('2d', { willReadFrequently: true }); }
    function sky(u, t, lit, j) {                                     // чистое небо в этой точке: гладкая поверхность, а вокруг луны её сияние
      var q = (u - (b[0] + b[2]) / 2) / (b[2] - b[0]) * 2, r = (t - (b[1] + b[3]) / 2) / (b[3] - b[1]) * 2, by = 0, k;
      for (k = 0; k < e.near.length; k++) { var l = e.near[k], dx = (u - l.at[0]) * A, dy = t - l.at[1], far = l.size * 3 + 0.08; by = Math.max(by, Math.exp(-(dx * dx + dy * dy) / (far * far))); }
      for (k = 0; k < 3; k++) { var p = e.calm[k], s = p[0] + q * (p[1] + q * p[3] + r * p[4]) + r * (p[2] + r * (p[5] + r * p[6])); v[k] = Math.max(0, by > 0.002 ? s + (lit[j + k] / 255 - s) * by : s); }
    }
    for (i = 0; i < MW * MH; i++) { sky((i % MW + 0.5) / MW, ((i / MW | 0) + 0.5) / MH, lit, 4 * i); for (c = 0; c < 3; c++) { calm[4 * i + c] = Math.min(255, v[c] * 255 + 0.5); } }
    var small = board(MW, MH), g = board(W, H), d = small.createImageData(MW, MH); for (i = 0; i < 4 * MW * MH; i++) { d.data[i] = i % 4 > 2 ? 255 : lit[i]; } small.putImageData(d, 0, 0);
    g.drawImage(small.canvas, a[0] * MW, a[1] * MH, (a[2] - a[0]) * MW, (a[3] - a[1]) * MH, 0, 0, W, H); light = g.getImageData(0, 0, W, H).data; g.drawImage(image, 0, 0); px = g.getImageData(0, 0, W, H).data;
    for (y = 0, i = 0; y < H; y++) { for (x = 0; x < W; x++, i += 4) {
      sky(a[0] + (x + 0.5) / W * (a[2] - a[0]), a[1] + (y + 0.5) / H * (a[3] - a[1]), light, i);
      j = e.near.length ? 1 / (v[0] * 0.3 + v[1] * 0.59 + v[2] * 0.11 + 0.04) : 1; for (c = 0; c < 3; c++) { out[i + c] = (px[i + c] / 255 - v[c]) * j; }
    } }
    e.calmed = layers.push(calm) - 1; e.layer = { w: W, h: H, data: out };
  }

  // ---- настроение: когда вдох, куда смотрит, когда моргает. У каждого человека свои часы ----
  var souls = [], patches = 0, patchTile = 32, mouse = null, stirred = -99, roll = 7;
  function dice() { roll = roll * 16807 % 2147483647; return roll / 2147483647; }
  function ease(a, b, v) { v = Math.min(1, Math.max(0, (v - a) / (b - a))); return v * v * (3 - 2 * v); }
  function lungs(t, long) {                                  // живой неровный ритм: вдох короче выдоха + мягкий глубокий вздох раз в 3–4 цикла
    var u = t / long, p = u + 0.04 * Math.sin(u * 1.45), x = ((p % 1) + 1) % 1;
    var sigh = 0.86 + 0.24 * Math.pow(0.5 + 0.5 * Math.sin(u * 1.75 + 0.7), 2);
    return (ease(0, 0.42, x) - ease(0.47, 0.95, x)) * sigh;
  }
  function breathSway() {                                    // SWAY: [маятник0, кивок0, маятник1, кивок1] — непериодическое покачивание и запаздывающий микро-наклон головы
    var a = [];
    [[0, 4.4], [1.9, 5.1]].forEach(function (p) {
      var ph = p[0], per = p[1], sw = 0.65 * Math.sin(time * 0.56 + ph) + 0.35 * Math.sin(time * 0.29 + ph * 2.1 + 1.1);
      var nod = (lungs(time + ph - 0.32, per) - 0.35) * 0.75 + 0.25 * Math.sin(time * 0.72 + ph * 1.7);
      a.push(sw, nod);
    });
    return a;
  }
  addEventListener('mousemove', function (e) {                // место мышки на картинке, а не на экране: лишнее по краям обрезано
    var x = e.clientX / innerWidth, y = e.clientY / innerHeight, ra = innerWidth / innerHeight; if (ra > A) { y = 0.5 + (y - 0.5) * A / ra; } else { x = 0.5 + (x - 0.5) * ra / A; } mouse = [x, y]; stirred = eyeTime;
  });
  function soul(h, e) {                                      // один и тот же человек во взгляде и в моргании
    var o = souls.filter(function (o) { return Math.hypot(o.at[0] - h.at[0], o.at[1] - h.at[1]) < 0.02; })[0];
    if (!o && souls.length > 2) { return null; }
    if (!o) { o = { n: souls.length, whose: h, see: h.eyes || [], at: h.at, turn: h.turn || 0, head: [0, 0], eyes: [0, 0], goal: [0, 0], heed: 0, until: 0, wink: 41.5 + 2.6 * dice(), dur: 1, shut: 0 }; souls.push(o); }
    h.soul = o.n; o[e.type] = e; return o;
  }
  function live(dt) {
    souls.forEach(function (o) {
      var k = o.gaze ? force(o.gaze) : 0, often = o.blink ? Math.min(2, force(o.blink)) : 0, t, i, x, y, near = mouse && eyeTime - stirred < 6;
      if (near) { x = (mouse[0] - o.at[0]) * A; y = mouse[1] - o.at[1]; t = Math.cos(o.turn) * x + Math.sin(o.turn) * y; y = Math.cos(o.turn) * y - Math.sin(o.turn) * x; o.goal = [Math.tanh(t * 1.05), Math.tanh(y * 1.55)]; o.until = eyeTime + 0.8; }
      else if (eyeTime > o.until) { o.goal = dice() < 0.4 ? [0, 0] : [dice() * 1.5 - 0.75, dice() * 0.9 - 0.4]; o.until = eyeTime + 1.4 + 3 * dice(); }      // мышка стоит: иногда смотрит по сторонам
      o.heed += ((near ? 1 : 0) - o.heed) * (1 - Math.exp(-dt * 3));
      for (i = 0; i < 2; i++) { o.eyes[i] += (o.goal[i] * k - o.eyes[i]) * (1 - Math.exp(-dt * 13)); o.head[i] += (o.goal[i] * k - o.head[i]) * (1 - Math.exp(-dt * 2.6)); }
      t = eyeTime - o.wink; o.shut = 0; if (!often) { o.wink = eyeTime + 1; return; }
      var cD = 0.065 * o.dur, hD = 0.014 * o.dur, oD = 0.125 * o.dur;
      if (t > cD + hD + oD) { var dbl = dice() < 0.16; o.dur = dbl ? 0.82 : 0.88 + 0.26 * dice(); o.wink = eyeTime + (dbl ? 0.10 : (2.4 + 3.8 * dice()) / often); }
      else if (t > 0) { o.shut = t < cD ? ease(0, 1, Math.pow(t / cD, 1.12)) : t < cD + hD ? 1 : Math.pow(1 - ease(0, 1, (t - cD - hD) / oD), 1.65); }
    });
  }
  // Сдвиг радужки: x[10] и x[11] сколько ей можно влево и вправо, x[12] насколько нарисованный взгляд уже отведён в сторону. Мышка рядом: сначала возвращаем его к середине
  function looks() {
    var a = []; souls.forEach(function (o) {
      if (!o.gaze) { a.push(0, 0, 0, 0, 0, 0, 0, 0); return; }
      var kG = Math.min(1.4, force(o.gaze)), micro = kG * (0.35 + 0.35 * Math.sin(time * 0.45 + o.at[0] * 7) + 0.30 * o.heed);
      a.push(o.head[0], o.head[1], Math.min(1, force(o.gaze)) * (Math.sin(time * 0.83 + o.at[0] * 9) * 0.007 + Math.sin(time * 0.37 + 1) * 0.004) + o.head[0] * 0.014, micro);
      for (var n = 0; n < 2; n++) { var x = o.see[n]; if (!x) { a.push(0, 0); continue; }
        var wide = x[2] - x[0], tall = x[4] + x[5], dx = o.eyes[0] * wide * 0.095 - o.heed * Math.min(1, force(o.gaze)) * x[12] * wide, dy = o.eyes[1] * tall * (o.eyes[1] > 0 ? 0.075 : 0.055);
        a.push(Math.max(-x[10] * wide, Math.min(x[11] * wide, dx)), Math.max(-0.085 * tall, Math.min(0.115 * tall, dy))); }
    });
    while (a.length < 24) { a.push(0); } return a;
  }
  function shuts() { var a = souls.map(function (o) { return o.blink ? o.shut : 0; }); while (a.length < 3) { a.push(0); } return a; }
  function bodies() {                                        // BODY[0..1]: [грудь Y, грудь X, рука, предплечье]; BODY[2..3]: [бёдра/хвост X, бёдра Y, ноги/колено, фаза 2]
    var a = [], b = [], bp = s.music ? bass : 0;
    [[0, 4.4], [1.9, 5.1]].forEach(function (p) {
      var ph = p[0], per = p[1], b0 = lungs(time + ph, per), bLag = lungs(time + ph - 0.32, per);
      var db = (lungs(time + ph + 0.05, per) - lungs(time + ph - 0.05, per)) / 0.10;
      var chY = (bLag - 0.36) * 0.96 - db * 0.24 + Math.sin((time + ph) * 3.2) * 0.16 * (0.45 + 0.55 * bLag) + bp * 0.42;
      var chX = Math.sin(time * 0.82 + ph) * 0.62 + Math.sin(time * 1.64 + ph * 1.9) * 0.38;
      var arm1 = Math.sin(time * 0.88 + ph) * 0.58 + Math.sin(time * 0.41 + ph * 2.3) * 0.27 + (b0 - 0.5) * 0.45 + bp * 0.25;
      var arm2 = Math.sin(time * 0.88 + ph - 0.78) * 0.62 + Math.sin(time * 0.41 + ph * 2.3 - 0.52) * 0.25 + (bLag - 0.5) * 0.38 + bp * 0.20;
      var hipX = -Math.sin(time * 0.74 + ph + 0.45) * 0.68 + Math.sin(time * 1.38 + ph * 1.3) * 0.32;
      var hipY = (b0 - 0.42) * 0.65 + Math.sin(time * 0.95 + ph) * 0.25 + bp * 0.25;
      var leg1 = -Math.sin(time * 0.74 + ph + 0.65) * 0.66 + Math.sin(time * 0.39 + ph * 2.1) * 0.34;
      var leg2 = Math.sin(time * 1.12 + ph - 0.40) * 0.55 + (bLag - 0.5) * 0.40;
      a.push(chY, chX, arm1, arm2); b.push(hipX, hipY, leg1, leg2);
    });
    return a.concat(b);
  }
  function physK() {                                         // отдельные ползунки частей тела (полностью независимы от «Дыхания»; для старых обоев без них — фолбэк на breath)
    var b = FX.filter(function (e) { return e.type === 'breath'; })[0], fb = b ? force(b) : 0;
    return ['chest', 'arms', 'hips', 'legs'].map(function (k) { return k in s ? s[k] : fb; });
  }

  // ---- запуск ----
  // Ступени: сколько кадров в секунду и во сколько раз мельче считать то, что двигается. Неподвижное всегда в полной чёткости.
  // На сильном компьютере первая. На слабом движок спускается сам, пока видеокарта не занята обоями меньше чем на треть
  var main, join, STEPS = [[60, 1], [30, 1], [30, 0.75], [30, 0.55], [30, 0.4], [20, 0.4], [20, 0.3]], step = 0, wide = 1920;
  var depthLayer = 0, depthBackLayer = 0, bloom = null, bloomProgs = null, camPos = [0, 0];
  var clock, most = 0.33, asked = [], took = [], frames = 0, spent = 0, gap = 0, late = 0, moved = 0, heavy = 0, tried = 0, small = null, pending = 0, resting = false, soft = false;
  function autoCam(t) { return [Math.sin(t * 0.27) * 0.42 + Math.sin(t * 0.13 + 1.2) * 0.22, Math.cos(t * 0.21 + 0.7) * 0.24]; }
  function prepare() {                                       // что пропустил чат, ставим сами
    var skies = 0; souls = []; FX = FX.filter(function (e) { return DRAW[e.type] || MOVE[e.type] || e.type === 'blink'; });
    FX.forEach(function (e, i) {
      e.i = i; e.mask = 'M' + (i >> 2) + ', '; e.part = 'rgba'[i & 3]; e.b = e.box || [0, 0, 1, 1];
      if (e.type === 'light' || e.type === 'smoke') {
        e.at = e.at || [(e.b[0] + e.b[2]) / 2, e.type === 'smoke' ? e.b[3] : (e.b[1] + e.b[3]) / 2];
        e.size = e.size || (e.box ? Math.max(e.b[3] - e.b[1], 0.02) / (e.type === 'smoke' ? 1 : 2) : e.type === 'smoke' ? 0.12 : 0.05);
        e.color = e.color || (e.kind === 'moon' ? '#CFE0FF' : e.kind === 'sun' ? '#FFE3B0' : '#FFC98A');
      }
      e.from = e.from || [e.b[0], e.b[1]];
      if (e.type === 'gaze' || e.type === 'blink') { e.people = (e.people || []).filter(function (h) { return soul(h, e); }); }
      if (e.type === 'clouds') { e.unit = Math.min(12, 6 + skies++); }
    });
  }
  function makePost(frag, unis) {
    var pr = gl.createProgram(), u = { program: pr };
    [[gl.VERTEX_SHADER, '#version 300 es\nvoid main() { gl_Position = vec4(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1., 0., 1.); }'], [gl.FRAGMENT_SHADER, frag]].forEach(function (x) {
      var sh = gl.createShader(x[0]); gl.shaderSource(sh, x[1]); gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) { throw new Error('шейдер: ' + gl.getShaderInfoLog(sh)); }
      gl.attachShader(pr, sh);
    });
    gl.linkProgram(pr); gl.useProgram(pr);
    unis.forEach(function (n) { u[n] = gl.getUniformLocation(pr, n); });
    [['S0', 14], ['S1', 15]].forEach(function (p) { var loc = gl.getUniformLocation(pr, p[0]); if (loc) { gl.uniform1i(loc, p[1]); } });
    return u;
  }
  function program() {
    var order = ['breath', 'gaze', 'blink', 'lightning', 'clouds', 'rainbow', 'aurora', 'stars', 'meteors', 'twinkle', 'water', 'rays', 'sway', 'fire', 'fog', 'light', 'smoke', 'rain', 'glow', 'snow'].concat(Object.keys(THINGS)), move = '', body = '', late = '', tools = '', look = eyes();
    function place(e) { return e.type === 'rain' && e.glass ? 50 : order.indexOf(e.type) + (e.front ? 100 : 0); }      // сначала улица, потом мокрое стекло, потом комната
    FX.slice().sort(function (a, b) { return place(a) - place(b); }).forEach(function (e) {
      if (e.fill) { tools += own(e); }
      if (e.type === 'smoke') { tools += plume(e); }
      [MOVE, DRAW, LATE].forEach(function (kind, n) {
        var code = kind[e.type] && kind[e.type](e);
        if (!code) { return; }
        var guard = e.type === 'breath' ? 'k > 0. || dot(PHYS, PHYS) > 0.' : 'k > 0.';
        code = '{ float k = K[' + e.i + ']; if (' + guard + ') { float m = textureLod(' + e.mask + 'uv, 0.).' + e.part + '; ' + (INSIDE.indexOf(e.type) < 0 ? code : 'if (m > .004) { ' + code + ' }') + ' } }\n';      // выключенное не считаем совсем
        if (n > 1) { late += code; } else if (n) { body += code; } else { move += code; }
      });
    });
    move = 'vec2 d = vec2(0.);\n' + move;
    // stage 0: всё сразу на экран. 1: только то, что двигается, в маленькую картинку. 2: та же маленькая картинка без движения. 3: уменьшенный кадр, с которого собираем свечение
    main = build(common() + '\nuniform float stage; ' + tools + 'vec3 from(vec2 u) { return pic(u); }\n' + look + 'void main() { vec2 s = gl_FragCoord.xy / R, uv0 = place(s), uv; if (stage > 1.5 && stage < 2.5) { O = vec4(pic(uv0), 1.); return; } vec3 baseCol = parallax(uv0, uv); vec2 p = uv * vec2(A, 1.); float live = 0.;\n' + move +
      'uv += d; vec3 c = eyes(dot(d, d) > 1e-10 ? pic(uv) : baseCol, uv);\n' + body + late + 'O = stage > 2.5 ? vec4(max(c, 0.), 1.) : stage > .5 ? vec4(c + (h4(gl_FragCoord.xy).r - .5) / 255., live) : look(c, uv, s); }');
    // маленькую картинку с движением кладём на резкую: скалы, мебель и сам человек остаются чёткими, сколько бы ни сэкономили на волнах
    join = build(common() + '\nuniform sampler2D Q, B; ' + tools + 'bool low = false; vec2 S, U; vec3 from(vec2 u) { return low ? textureLod(B, S + back(u - U), 0.).rgb : pic(u); }\n' + look + 'void main() { vec2 s = gl_FragCoord.xy / R, uv0 = place(s), uv; vec3 baseCol = parallax(uv0, uv); vec2 p = uv * vec2(A, 1.);\n' + move +
      'S = s; U = uv0; vec4 q = textureLod(Q, s, 0.); vec3 c = eyes(dot(d, d) > 1e-10 ? pic(uv + d) : baseCol, uv + d); low = true; O = look(q.rgb + (1. - q.a) * (c - eyes(from(uv + d), uv + d)), uv, s); }');
    // свечение ярких мест (Dual Kawase): порог, два шага вниз, два вверх. Всё в четверть кадра и мельче: на полном кадре оно стоило видеокарте втрое дороже самих обоев. На экран его кладёт look()
    bloomProgs = {
      thresh: makePost('#version 300 es\nprecision highp float; uniform sampler2D S0; uniform vec2 R, texel; out vec4 O;' +
        'vec3 pref(vec3 c) { float br = max(c.r, max(c.g, c.b)), th = .82, kn = .18, sf = clamp(br - th + kn, 0., 2. * kn); sf = sf * sf / (4. * kn + 1e-5); float w = max(br - th, sf) / max(br, 1e-4), sat = br - min(c.r, min(c.g, c.b)); return c * w * (1. + sat * .55); }' +
        'float kw(vec3 c) { return 1. / (1. + dot(c, vec3(.3, .59, .11))); }' +
        'void main() { vec2 u = gl_FragCoord.xy / R, h = texel * 1.25; vec3 c0 = pref(textureLod(S0, u, 0.).rgb), c1 = pref(textureLod(S0, u + vec2(-h.x, -h.y), 0.).rgb), c2 = pref(textureLod(S0, u + vec2(h.x, -h.y), 0.).rgb), c3 = pref(textureLod(S0, u + vec2(-h.x, h.y), 0.).rgb), c4 = pref(textureLod(S0, u + vec2(h.x, h.y), 0.).rgb);' +
        'float w0 = kw(c0), w1 = kw(c1), w2 = kw(c2), w3 = kw(c3), w4 = kw(c4); O = vec4((c0 * w0 + c1 * w1 + c2 * w2 + c3 * w3 + c4 * w4) / max(w0 + w1 + w2 + w3 + w4, 1e-4), 1.); }', ['R', 'texel']),
      down: makePost('#version 300 es\nprecision highp float; uniform sampler2D S0; uniform vec2 R, texel; out vec4 O;' +
        'void main() { vec2 u = gl_FragCoord.xy / R, h = texel; vec3 s = textureLod(S0, u, 0.).rgb * 4. + textureLod(S0, u - h, 0.).rgb + textureLod(S0, u + h, 0.).rgb + textureLod(S0, u + vec2(h.x, -h.y), 0.).rgb + textureLod(S0, u + vec2(-h.x, h.y), 0.).rgb; O = vec4(s * .125, 1.); }', ['R', 'texel']),
      up: makePost('#version 300 es\nprecision highp float; uniform sampler2D S0, S1; uniform vec2 R, texel; uniform float mixK; out vec4 O;' +
        'void main() { vec2 u = gl_FragCoord.xy / R, h = texel * 1.35;' +
        'vec3 s = textureLod(S0, u + vec2(-h.x * 2., 0.), 0.).rgb + textureLod(S0, u + vec2(h.x * 2., 0.), 0.).rgb + textureLod(S0, u + vec2(0., -h.y * 2.), 0.).rgb + textureLod(S0, u + vec2(0., h.y * 2.), 0.).rgb' +
        ' + (textureLod(S0, u + vec2(-h.x, h.y), 0.).rgb + textureLod(S0, u + vec2(h.x, h.y), 0.).rgb + textureLod(S0, u + vec2(-h.x, -h.y), 0.).rgb + textureLod(S0, u + vec2(h.x, -h.y), 0.).rgb) * 2.;' +
        'O = vec4(s / 12. + textureLod(S1, u, 0.).rgb * mixK, 1.); }', ['R', 'texel', 'mixK'])
    };
  }
  function build(text) {
    var pr = gl.createProgram(), u = { program: pr };
    [[gl.VERTEX_SHADER, '#version 300 es\nvoid main() { gl_Position = vec4(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1., 0., 1.); }'], [gl.FRAGMENT_SHADER, text]].forEach(function (x) {
      var sh = gl.createShader(x[0]); gl.shaderSource(sh, x[1]); gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) { throw new Error('шейдер: ' + gl.getShaderInfoLog(sh)); }
      gl.attachShader(pr, sh);
    });
    gl.linkProgram(pr); gl.useProgram(pr);
    ['R', 'T', 'Te', 'L', 'K', 'G', 'juice', 'beat', 'stage', 'depthK', 'cam', 'lowQ', 'haze', 'tall', 'breath', 'LOOK', 'SHUT', 'BODY', 'PHYS', 'SWAY'].forEach(function (n) { u[n] = gl.getUniformLocation(pr, n); });
    ['P', 'N', 'M0', 'M1', 'M2', 'F'].forEach(function (n, i) { gl.uniform1i(gl.getUniformLocation(pr, n), i); });
    FX.forEach(function (e) { if (e.unit) { gl.uniform1i(gl.getUniformLocation(pr, 'S' + e.i), e.unit); } }); ['Z', 'Q', 'B'].forEach(function (n, i) { gl.uniform1i(gl.getUniformLocation(pr, n), 13 + i); });
    return u;
  }
  function texture(unit, kind, mips, wrap) {
    var t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(kind, t);
    gl.texParameteri(kind, gl.TEXTURE_MIN_FILTER, mips ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(kind, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(kind, gl.TEXTURE_WRAP_S, wrap); gl.texParameteri(kind, gl.TEXTURE_WRAP_T, wrap);
    return t;
  }
  function start(image, ready, depthImg, depthBackImg) {     // ready: картинка с масками, по одной под другой, готовит masks.js
    wide = image.naturalWidth; A = wide / image.naturalHeight; MH = Math.round(MW / A); patches = 0; patchTile = 32;
    depthLayer = 0; depthBackLayer = 0; camPos = autoCam(time);
    prepare();
    var cv = document.createElement('canvas'), g = cv.getContext('2d', { willReadFrequently: true }), i, seed = 20261225, noise = new Uint8Array(256 * 256 * 4);
    var scv = document.createElement('canvas'), sg = scv.getContext('2d', { willReadFrequently: true }); scv.width = MW; scv.height = MH;
    cv.width = MW; cv.height = MH; g.drawImage(image, 0, 0, MW, MH);
    var px = g.getImageData(0, 0, MW, MH).data, m = [0, 1, 2].map(function () { return new Uint8Array(MW * MH * 4); }), layers = [blurred(px, 5), blurred(px, 26)];
    function swayBack(e, a) {
      if (e.backImg && e.bcut) {
        var bc = e.bcut;
        sg.drawImage(image, 0, 0, MW, MH);
        sg.drawImage(e.backImg, bc[0] * MW, bc[1] * MH, (bc[2] - bc[0]) * MW, (bc[3] - bc[1]) * MH);
        return new Uint8Array(sg.getImageData(0, 0, MW, MH).data);
      }
      return spread(px, a.map(function (x) { return 1 - x; }));
    }
    cv.height = MH * FX.length; g.drawImage(ready, 0, 0, MW, MH * FX.length);
    FX.forEach(function (e, n) {
      var d = g.getImageData(0, MH * n, MW, MH).data, a = new Float32Array(MW * MH);
      function power(layer) { for (i = 0; i < a.length; i++) { layers[layer][4 * i + 3] = d[4 * i + 1]; } }
      for (i = 0; i < a.length; i++) { a[i] = d[4 * i] / 255; m[n >> 2][4 * i + (n & 3)] = d[4 * i]; }
      if (e.type === 'water' || e.type === 'clouds') { e.fill = layers.push(spread(px, a)) - 1; power(e.fill); }
      if (e.type === 'fire') { for (i = 0; i < a.length; i++) { var heat = Math.min(1, Math.max(0, (px[4 * i] * 0.6 + px[4 * i + 1] * 0.7) / 107 - 0.86)); m[n >> 2][4 * i + (n & 3)] *= heat * heat * (3 - 2 * heat); } }      // языки растут оттуда, где горячо
      if (e.type === 'clouds') { e.near = FX.filter(function (l) { return l.type === 'light' && (l.kind === 'moon' || l.kind === 'sun'); }); e.glow = layers.push(blurred(layers[e.fill], 12)) - 1; clouds(e, e.picture, layers); }
      if (e.type === 'twinkle') { for (i = 0; i < a.length && d[4 * i + 1] === d[4 * i]; i++) { } if (i < a.length) { e.fill = layers.push(new Uint8Array(d)) - 1; } }      // маска серая: отдельных огоньков в ней нет. Так у обоев из прошлых версий и там, где ярких точек не нашлось: иначе место мигало бы целиком
      if (e.type === 'breath') { var inner = new Float32Array(MW * MH); for (i = 0; i < a.length; i++) { inner[i] = d[4 * i + 1] / 255; } var bBox = maskBox(a); e.fill = layers.push(inhale(e, a, layers, bBox)) - 1; bodyPhys(e, a, inner, layers, bBox); }
      if ((e.type === 'gaze' || e.type === 'blink') && !patches) { var own = new Uint8Array(4 * MW * MH), ts = e.tile || 0; patchTile = ts || 32;
        if (ts) { for (i = 0; i < ts * MW; i++) { own[4 * i] = d[4 * i + 1]; own[4 * i + 1] = d[4 * i + 2]; own[4 * i + 2] = d[4 * (i + ts * MW) + 1]; own[4 * i + 3] = 255; } }
        else { for (i = 0; i < 32 * MW; i++) { own[4 * i] = d[4 * i + 1]; own[4 * i + 1] = d[4 * (i + 32 * MW) + 1]; own[4 * i + 2] = d[4 * (i + 64 * MW) + 1]; own[4 * i + 3] = 255; } }
        patches = layers.push(own) - 1; }
      if (e.type === 'sway' && e.people && e.people.length) { e.field = layers.push(growth(e, a.map(function (x, i) { return d[4 * i + 1]; }))) - 1; e.fill = layers.push(swayBack(e, a)) - 1; return; }
      if (e.type === 'sway') { e.fill = layers.push(swayBack(e, a)) - 1; power(e.fill); }
      if (e.type === 'lightning' && !e.fresh) {              // во сколько раз темнее небо рядом с нарисованной молнией между вспышками
        e.fill = layers.push(spread(px, a.map(function (x) { return 1 - x; }))) - 1; power(e.fill);
        var dark = new Uint8Array(4 * MW * MH); for (i = 0; i < a.length; i++) { var y = d[4 * i + 1], z = Math.max(1, d[4 * i + 2]); dark[4 * i] = Math.min(255, y * y / z); dark[4 * i + 1] = y; dark[4 * i + 2] = z; dark[4 * i + 3] = 255; }
        e.dusk = layers.push(dark) - 1;
      }
    });
    if (depthImg) {
      sg.drawImage(depthImg, 0, 0, MW, MH);
      depthLayer = layers.push(new Uint8Array(sg.getImageData(0, 0, MW, MH).data)) - 1;
      if (depthBackImg && SCENE.depthCut) {
        var dc = SCENE.depthCut;
        sg.drawImage(image, 0, 0, MW, MH);
        sg.drawImage(depthBackImg, dc[0] * MW, dc[1] * MH, (dc[2] - dc[0]) * MW, (dc[3] - dc[1]) * MH);
        depthBackLayer = layers.push(new Uint8Array(sg.getImageData(0, 0, MW, MH).data)) - 1;
      }
    }
    FX.forEach(function (e, n) {                             // перед стеклом или за ним: смотрим, где лежит маска, а у лампы и чашки место
      FX.forEach(function (r, j) {
        if (e === r || r.type !== 'rain' || !r.glass) { return; }
        var a = m[n >> 2], b = m[j >> 2], all = 0, wet = 0;
        if (e.type === 'light' || e.type === 'smoke') { all = 255; wet = b[4 * (Math.min(MH - 1, e.at[1] * MH | 0) * MW + Math.min(MW - 1, e.at[0] * MW | 0)) + (j & 3)]; }
        else { for (i = 0; i < MW * MH; i++) { all += a[4 * i + (n & 3)]; wet += Math.min(a[4 * i + (n & 3)], b[4 * i + (j & 3)]); } }
        e.front = wet < all / 2;
      });
    });
    program();
    for (i = 0; i < noise.length; i++) { seed = seed * 16807 % 2147483647; noise[i] = seed >> 8 & 255; }
    texture(0, gl.TEXTURE_2D, true, gl.MIRRORED_REPEAT); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image); gl.generateMipmap(gl.TEXTURE_2D);
    texture(1, gl.TEXTURE_2D, false, gl.REPEAT); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 256, 0, gl.RGBA, gl.UNSIGNED_BYTE, noise);
    m.forEach(function (x, n) { texture(2 + n, gl.TEXTURE_2D, true, gl.CLAMP_TO_EDGE); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, MW, MH, 0, gl.RGBA, gl.UNSIGNED_BYTE, x); gl.generateMipmap(gl.TEXTURE_2D); });
    texture(5, gl.TEXTURE_2D_ARRAY, false, gl.CLAMP_TO_EDGE); gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA8, MW, MH, layers.length);
    layers.forEach(function (x, n) { gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, n, MW, MH, 1, gl.RGBA, gl.UNSIGNED_BYTE, x); });
    FX.forEach(function (e) { if (e.layer) { texture(e.unit, gl.TEXTURE_2D, false, gl.CLAMP_TO_EDGE); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, e.layer.w, e.layer.h, 0, gl.RGBA, gl.FLOAT, e.layer.data); e.layer = null; } });
    clock = window.__awStep ? null : gl.getExtension('EXT_disjoint_timer_query_webgl2'); asked = []; small = null; bloom = null; unlit();      // при проверке часы ненастоящие: ступень не меняем
    var card = gl.getExtension('WEBGL_debug_renderer_info');
    if (card && /basic render|swiftshader|llvmpipe|software/i.test(gl.getParameter(card.UNMASKED_RENDERER_WEBGL))) { most = 0.1; soft = true; }      // видеокарты нет, за неё считает процессор: ему оставляем больше свободы
    if (!clock) { STEPS = STEPS.map(function (x) { return [60, x[1]]; }).filter(function (x, i, all) { return !i || x[1] !== all[i - 1][1]; }); }
    size(); last = performance.now();
    if (soft && !clock && !window.__awStep) { rest(); canvas.style.visibility = ''; }      // и сколько это ему стоит, не узнать: один красивый кадр и свободный компьютер
    window.__awReady = true;
    next();
  }
  window.__awReset = function () {                           // быстрый сброс часов и состояния между ползунками при проверке (без пересборки текстур и шейдера)
    if (!main) { return false; }
    if (pending) { cancelAnimationFrame(pending); pending = 0; }
    for (var k in props) { s[k] = props[k].value; }
    heard = 0; bass = 0; paused = false; time = 40; eyeTime = 40; camPos = autoCam(40);
    mouse = null; stirred = -99; roll = 7;
    souls.forEach(function (o) {
      o.head = [0, 0]; o.eyes = [0, 0]; o.goal = [0, 0]; o.heed = 0; o.until = 0;
      o.wink = 41.5 + 2.6 * dice(); o.dur = 1; o.shut = 0; o.asked = undefined;
    });
    FX.forEach(function (e) { e.gone = 0; });
    asked = []; took = []; frames = 0; spent = 0; gap = 0; late = 0; moved = 0; heavy = 0; tried = 0;
    resting = false; shown = null; want = 0; dim = 0; shot = null;
    if (step) { step = 0; size(); }
    last = performance.now();
    next();
    return true;
  };
  function unlit() { texture(13, gl.TEXTURE_2D, false, gl.CLAMP_TO_EDGE); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); }      // свечения нет: на его месте чёрная точка
  function freeBloom() {
    if (!bloom) { return; }
    bloom.all.forEach(function (x) { gl.deleteTexture(x.t); gl.deleteFramebuffer(x.to); });
    bloom = null; unlit();
  }
  function makeTarget(w, h, hdr) {
    var t = gl.createTexture(), to = gl.createFramebuffer();
    gl.activeTexture(gl.TEXTURE14); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, hdr ? gl.RGBA16F : gl.RGBA8, w, h, 0, gl.RGBA, hdr ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, to); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    return { t: t, to: to, w: w, h: h };
  }
  function makeBloom(w, h) {
    freeBloom();
    if (soft || !bloomProgs || w < 64 || h < 64) { return; }
    var hdr = !!gl.getExtension('EXT_color_buffer_float');
    var w4 = Math.max(16, w >> 2), h4 = Math.max(16, h >> 2), w8 = Math.max(8, w >> 3), h8 = Math.max(8, h >> 3), w16 = Math.max(4, w >> 4), h16 = Math.max(4, h >> 4);
    var sc = makeTarget(w4, h4, hdr), m1 = makeTarget(w4, h4, hdr), m2 = makeTarget(w8, h8, hdr), m3 = makeTarget(w16, h16, hdr), u1 = makeTarget(w8, h8, hdr), u2 = makeTarget(w4, h4, hdr);
    var all = [sc, m1, m2, m3, u1, u2];
    var ok = all.every(function (x) { gl.bindFramebuffer(gl.FRAMEBUFFER, x.to); return gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE; });
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (!ok) { all.forEach(function (x) { gl.deleteTexture(x.t); gl.deleteFramebuffer(x.to); }); return; }
    bloom = { w: w, h: h, scene: sc, m1: m1, m2: m2, m3: m3, u1: u1, u2: u2, all: all };
  }
  function size() {
    var full = Math.min(window.devicePixelRatio || 1, Math.max(1920, wide) / innerWidth), w = Math.max(1, Math.round(innerWidth * full)), h = Math.max(1, Math.round(innerHeight * full)), part = STEPS[step][1];      // крупнее самой картинки рисовать незачем
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; last -= 1000; }
    if (small) { small.old.forEach(function (x) { gl.deleteTexture(x.t); gl.deleteFramebuffer(x.to); }); small = null; }
    if (part === 1) {
      if (!soft && (!bloom || bloom.w !== w || bloom.h !== h)) { makeBloom(w, h); }
      else if (soft) { freeBloom(); }
      return;
    }
    freeBloom();
    small = { w: Math.max(1, Math.round(w * part)), h: Math.max(1, Math.round(h * part)) };
    small.old = [0, 1].map(function (i) {
      var t = texture(14 + i, gl.TEXTURE_2D, false, gl.CLAMP_TO_EDGE), to = gl.createFramebuffer();
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, small.w, small.h); gl.bindFramebuffer(gl.FRAMEBUFFER, to); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
      return { t: t, to: to };
    });
    paint(main, 2, small.old[1].to, small.w, small.h);
  }
  function force(e) { return s['fx' + (e.i + 1)] * (e.strength === undefined ? 1 : e.strength); }
  function every(fn) { var a = FX.map(fn); while (a.length < MOST) { a.push(0); } return a; }
  function paint(u, stage, to, w, h) {
    gl.useProgram(u.program); gl.bindFramebuffer(gl.FRAMEBUFFER, to); gl.viewport(0, 0, w, h);
    gl.uniform2f(u.R, w, h); gl.uniform1f(u.T, time); if (u.Te) { gl.uniform1f(u.Te, eyeTime); }
    gl.uniform1fv(u.K, every(force)); gl.uniform1fv(u.G, every(function (e) { return e.type === 'lightning' ? flash() : e.gone % e.lap || 0; }));
    gl.uniform1f(u.juice, s.juice); gl.uniform1f(u.beat, s.music ? bass : 0); gl.uniform1f(u.stage, stage);
    if (u.depthK) { gl.uniform1f(u.depthK, depthLayer > 0 && 'depth' in s ? s.depth : 0); }
    if (u.cam) { gl.uniform2f(u.cam, camPos[0], camPos[1]); }
    if (u.haze) { gl.uniform1f(u.haze, bloom && !small && !stage ? 1 : 0); }
    if (u.tall) { gl.uniform1f(u.tall, stage === 3 ? canvas.height : h); }      // хлопья и капли в уменьшенном кадре того же размера, что на экране
    if (u.lowQ) { gl.uniform1f(u.lowQ, step >= 2 || soft ? 1 : 0); }
    if (u.breath) { gl.uniform2fv(u.breath, [lungs(time, 4.4), lungs(time + 1.9, 5.1)]); } if (u.SWAY) { gl.uniform4fv(u.SWAY, breathSway()); } if (u.BODY) { gl.uniform4fv(u.BODY, bodies()); } if (u.PHYS) { gl.uniform4fv(u.PHYS, physK()); } if (u.LOOK) { gl.uniform4fv(u.LOOK, looks()); } if (u.SHUT) { gl.uniform1fv(u.SHUT, shuts()); }
    gl.uniform1f(u.L, Math.max(0, Math.log2(wide / Math.max(w, h * A)) - 0.2));        // картинка крупнее экрана: берём её уменьшенную копию
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function bloomPass(pr, to, from, more) {
    gl.useProgram(pr.program); gl.bindFramebuffer(gl.FRAMEBUFFER, to.to); gl.viewport(0, 0, to.w, to.h);
    gl.activeTexture(gl.TEXTURE14); gl.bindTexture(gl.TEXTURE_2D, from.t);
    if (more) { gl.activeTexture(gl.TEXTURE15); gl.bindTexture(gl.TEXTURE_2D, more.t); gl.uniform1f(pr.mixK, 0.55); }
    gl.uniform2f(pr.R, to.w, to.h); gl.uniform2f(pr.texel, 1 / from.w, 1 / from.h);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function picture(going) {                                  // going: обои идут кадр за кадром, а не стоят на одном
    if (small) { paint(main, 1, small.old[0].to, small.w, small.h); paint(join, 0, null, canvas.width, canvas.height); }
    else {
      if (bloom) {
        // свечение размытое, отставания на два кадра не видно. Поэтому при 60 кадрах работа поделена на три ровные части:
        // нижняя половина того, что светится, верхняя половина, размытие. Иначе она целиком ложилась на каждый кадр
        bloom.turn = !going || step || window.__awStep || !bloom.turn ? 7 : bloom.turn === 1 ? 2 : bloom.turn === 2 ? 4 : 1;
        if (bloom.turn & 3) {
          var half = bloom.scene.h >> 1;
          if (bloom.turn < 7) { gl.enable(gl.SCISSOR_TEST); gl.scissor(0, bloom.turn === 2 ? half : 0, bloom.scene.w, bloom.turn === 2 ? bloom.scene.h - half : half); }
          paint(main, 3, bloom.scene.to, bloom.scene.w, bloom.scene.h); gl.disable(gl.SCISSOR_TEST);
        }
        if (bloom.turn & 4) {
          bloomPass(bloomProgs.thresh, bloom.m1, bloom.scene);
          bloomPass(bloomProgs.down, bloom.m2, bloom.m1);
          bloomPass(bloomProgs.down, bloom.m3, bloom.m2);
          bloomPass(bloomProgs.up, bloom.u1, bloom.m3, bloom.m2);
          bloomPass(bloomProgs.up, bloom.u2, bloom.u1, bloom.m1);
        }
        gl.activeTexture(gl.TEXTURE13); gl.bindTexture(gl.TEXTURE_2D, bloom.u2.t);
      }
      paint(main, 0, null, canvas.width, canvas.height);
    }
    if (shown && dim > 0.01) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); paint(shown.spot, dim, null, canvas.width, canvas.height); gl.disable(gl.BLEND); }
  }
  // Снимок для окна программы: с движением и с тем, что настроил человек. В самих обоях его никто не просит
  var shot = null;
  window.awShot = function (fn) { shot = fn; if (main && (paused || resting)) { if (resting) { still(); } else { picture(); } snap(); } };
  function snap() {
    if (!shot || shown && dim > 0.01 || !paused && !resting && souls.some(function (o) { return o.shut > 0.02; })) { return; }            // пока показываем место, остальное тёмное: такой снимок не годится
    var fn = shot, w = canvas.width, h = canvas.height, k = 960 / w, was = small; shot = null;
    if (k > 1) { canvas.width = 960; canvas.height = Math.round(960 * innerHeight / innerWidth); small = null; picture(); }      // в маленьком окне и снимок вышел бы маленьким, а он ещё и обложка в библиотеке обоев
    var url = canvas.toDataURL('image/jpeg', 0.92);
    if (k > 1) { canvas.width = w; canvas.height = h; small = was; picture(); }
    fn(url);
  }
  // Окно программы показывает, где это место: всё остальное темнеет. В самих обоях этого никто не просит
  var shown = null, want = 0, dim = 0, physSpots = {};
  window.awShow = function (n) {
    var e = null;
    if (main && n >= 100 && n <= 103) {                      // подсветка отдельных зон физики тела: грудь (100), руки (101), бёдра (102), ноги (103)
      var pKey = ['chest', 'limbs', 'hips', 'legs'][n - 100], br = FX.filter(function (x) { return x.type === 'breath' && x.phys; })[0];
      var ls = br ? br.phys.map(function (ph) { return ph[pKey]; }).filter(Boolean) : [];
      if (ls.length) {
        if (!physSpots[n]) {
          var body = ls.map(function (L) { return '{ vec4 v = textureLod(F, vec3(clamp(uv, .002, .998), ' + f(L) + '), 0.) * 255. / 127. - 1.; a = max(a, max(length(v.rg), length(v.ba))); }'; }).join(' ');
          physSpots[n] = { spot: build(common() + '\nuniform float stage; void main() { vec2 uv = place(gl_FragCoord.xy / R); float a = 0.; ' + body + ' O = vec4(0., 0., 0., .72 * stage * (1. - smoothstep(.04, .26, a))); }') };
        }
        e = physSpots[n];
      }
    } else if (main) { e = FX[n]; }
    want = e ? 1 : 0; if (!e && !shown) { return; }
    if (e) {
      shown = e;
      if (!e.spot) {
        var ring = 'length((uv - ' + v2((e.at || [0])[0], (e.at || [0, 0])[1]) + ') * vec2(A, 1.)) / ' + f((e.size || 0.05) * (e.type === 'smoke' ? 0.7 : 1.5));
        e.spot = build(common() + '\nuniform float stage; void main() { vec2 uv = place(gl_FragCoord.xy / R); O = vec4(0., 0., 0., .7 * stage * (1. - ' + (e.type === 'light' || e.type === 'smoke' ? 'smoothstep(1.4, .9, ' + ring + ')' : 'smoothstep(.1, .6, textureLod(' + e.mask + 'uv, 0.).' + e.part + ')') + ')); }');
      }
    }
    if (paused || resting) { dim = want; if (resting) { still(); } else { picture(); } snap(); }
  };
  // ---- сколько сил тратить ----
  function price(n) { var x = STEPS[n]; return (x[1] < 1 ? x[1] * x[1] + 0.08 : 1) * Math.min(x[0], 1000 / Math.max(gap, 1)); }      // во что обойдётся ступень
  function go(n) { step = n; moved = last; heavy = frames = spent = 0; took = []; size(); }
  function weigh() {                                         // took: сколько миллисекунд видеокарта рисовала кадр
    took.sort(function (a, b) { return a - b; });
    var load = took[took.length >> 1] * Math.min(STEPS[step][0], 1000 / gap) / 1000, one = load / price(step), n = step; took = [];
    heavy = load > most ? heavy + 1 : 0;
    if (heavy > 2 || load > most * 3) {                      // не сразу: видеокарта сначала сама прибавляет частоту
      while (n < STEPS.length - 1 && one * price(n) > most * 0.75) { n++; }
      if (n > step) { go(n); } else if (load > most * 1.5) { rest(); }
    } else if (step && load < most * 0.36 && last - moved > 15000 && one * price(step - 1) < most * 0.66) { go(step - 1); }      // стало свободнее: качество возвращается понемногу
  }
  function guess() {                                         // видеокарта не говорит, сколько рисовала: судим по частоте кадров
    if (tried && gap > tried * 0.93) { tried = Infinity; go(step - 1); return; }      // не помогло: частоту держит кто-то снаружи
    if (tried !== Infinity) { tried = gap > 24 && step < STEPS.length - 1 ? gap : 0; if (tried) { go(step + 1); } }
  }
  function rest() {                                          // не тянет и самое лёгкое: остаётся красивый неподвижный кадр, через минуту пробуем снова
    resting = true; still();
    if (most > 0.1) { setTimeout(function () { resting = false; heavy = 0; took = []; size(); last = performance.now(); next(); }, 60000); }
  }
  function still() { var n = step; step = 0; size(); picture(); step = n; }
  function next() { if (!pending && !paused && !resting) { pending = requestAnimationFrame(draw); } }
  function draw(now) {
    pending = 0; if (paused || !main) { return; }
    next();
    var real = Math.max(now - last, 0), dt = Math.min(real / 1000, 0.1), q;
    if (real < 1000 / STEPS[step][0] - 4) { return; }        // экран частый, а нам столько кадров не нужно: видеокарте легче
    rewind(real > 1500 ? 10800 : 86400); last = now; time += dt * s.speed; var eyeDt = dt * Math.max(s.speed, 0.95); eyeTime += eyeDt; if (souls.length) { live(eyeDt); } FX.forEach(function (e) { e.gone = (e.gone || 0) + dt * s.speed * force(e); });      // gone: сколько уже проплыло; глаза и моргание не впадают в слоу-мо при низкой скорости обоев
    if (depthLayer > 0) {
      var ac = autoCam(time), nearM = mouse && eyeTime - stirred < 5;
      var gx = nearM ? Math.max(-1, Math.min(1, (mouse[0] - 0.5) * 1.4)) + ac[0] * 0.25 : ac[0];
      var gy = nearM ? Math.max(-1, Math.min(1, (mouse[1] - 0.5) * 1.0)) + ac[1] * 0.25 : ac[1];
      var kC = 1 - Math.exp(-dt * 4.5);
      camPos[0] += (Math.max(-1, Math.min(1, gx)) - camPos[0]) * kC;
      camPos[1] += (Math.max(-1, Math.min(1, gy)) - camPos[1]) * kC;
    }
    late = real < 200 ? 0 : late + 1;                        // один долгий кадр: компьютер был занят другим. Несколько подряд: это видеокарта не тянет
    if (!late || late > 2) { frames++; spent += real; gap = spent / frames; if (clock && frames === 600) { frames = 300; spent /= 2; } }
    bass += (heard - bass) * (1 - Math.exp(-9 * dt)); heard *= Math.exp(-3 * dt);
    while (asked.length && gl.getQueryParameter(asked[0], gl.QUERY_RESULT_AVAILABLE)) {
      q = asked.shift(); if (!gl.getParameter(clock.GPU_DISJOINT_EXT)) { took.push(gl.getQueryParameter(q, gl.QUERY_RESULT) / 1e6); } gl.deleteQuery(q);
    }
    if (clock && took.length >= (soft || gap > 60 ? 3 : moved ? 20 : 6)) { moved = moved || now; weigh(); if (resting) { return; } }
    if (!clock && !window.__awStep && (frames === 90 || spent > 3000)) { guess(); frames = spent = 0; }
    q = clock && (frames > 3 || soft) && asked.length < 4 && (frames < 12 || gap > 60 || frames % 5 === 0) ? gl.createQuery() : null;
    if (shown) { dim += (want - dim) * (1 - Math.exp(-16 * dt)); if (!want && dim < 0.01) { shown = null; } }
    if (q) { gl.beginQuery(clock.TIME_ELAPSED_EXT, q); }      // каждый пятый, а не шестой: иначе в замер попадала бы всегда одна и та же часть свечения
    picture(true);
    if (q) { gl.endQuery(clock.TIME_ELAPSED_EXT); asked.push(q); }
    snap();
    canvas.style.visibility = '';
  }
  function load(url, then) { var i = new Image(); i.onload = function () { then(i); }; i.onerror = function () { then(null); }; i.src = url; }
  function begin() {
    var skies = FX.filter(function (e) { return e.sky; }), backs = FX.filter(function (e) { return e.back; });
    var hasD = !!SCENE.depth, hasDB = !!(SCENE.depth && SCENE.depthBack);
    var left = skies.length + backs.length + (hasD ? 1 : 0) + (hasDB ? 1 : 0) + 2, image, ready, depthImg = null, depthBackImg = null;
    function done() { left--; if (!left) { start(image, ready, depthImg, depthBackImg); } }
    load(PICTURE, function (i) { image = i; done(); }); load(SCENE.masks, function (i) { ready = i; done(); });
    skies.forEach(function (e) { load(e.sky, function (i) { e.picture = i; done(); }); });
    backs.forEach(function (e) { load(e.back, function (i) { e.backImg = i; done(); }); });
    if (hasD) { load(SCENE.depth, function (i) { depthImg = i; done(); }); }
    if (hasDB) { load(SCENE.depthBack, function (i) { depthBackImg = i; done(); }); }
  }
  addEventListener('resize', function () { if (main) { if (resting) { still(); } else { size(); if (paused) { picture(); } } } });      // новый размер стирает холст, а на паузе кадров нет: рисуем этот же миг
  // видеодрайвер перезапустился или ноутбук сменил видеокарту: пока видна картинка, потом всё собираем заново
  canvas.addEventListener('webglcontextlost', function (e) { e.preventDefault(); canvas.style.visibility = 'hidden'; cancelAnimationFrame(pending); pending = 0; main = null; bloom = null; bloomProgs = null; small = null; window.__awReady = false; });
  canvas.addEventListener('webglcontextrestored', begin);
  begin();
})();
