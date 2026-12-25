/* Пробная музыка для кнопки «Звук»: короткая спокойная мелодия, файла у неё нет, играет сам браузер. Обои получают те же
   128 чисел громкости от басов к верхам, что и от настоящей музыки. */
const music = (() => {
  const BEAT = 60 / 84, CHORDS = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 55, 59, 64], [55, 59, 62, 65]];      // Am7, F, C, G
  let ctx = null, out, ear, noise, timer = 0, frame = 0, beat = 0, when = 0, bins, edges;
  const hz = note => 440 * 2 ** ((note - 69) / 12);

  function voice(type, freq, at, time, loud, dull) {
    const o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    o.type = type; o.frequency.value = freq; f.frequency.value = dull;
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(loud, at + Math.min(0.08, time / 4));
    g.gain.exponentialRampToValueAtTime(0.0001, at + time);
    o.connect(f).connect(g).connect(out); o.start(at); o.stop(at + time);
    return o;
  }
  function hiss(at, time, loud, high) {
    const s = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    s.buffer = noise; f.type = 'highpass'; f.frequency.value = high;
    g.gain.setValueAtTime(loud, at); g.gain.exponentialRampToValueAtTime(0.0001, at + time);
    s.connect(f).connect(g).connect(out); s.start(at, Math.random()); s.stop(at + time);
  }
  function plan() {
    while (when < ctx.currentTime + 0.3) {
      const chord = CHORDS[Math.floor(beat / 4) % 4], step = beat % 4;
      if (step === 0) { chord.forEach(n => voice('sawtooth', hz(n), when, BEAT * 4, 0.05, 900)); }
      if (step % 2 === 0) { voice('sine', 130, when, 0.32, 0.9, 2000).frequency.exponentialRampToValueAtTime(42, when + 0.14); }
      else { hiss(when, 0.16, 0.22, 1500); }
      voice('triangle', hz(chord[0] - 12), when, BEAT * 0.8, 0.4, 500);
      hiss(when + BEAT / 2, 0.05, 0.1, 7000);
      voice('sine', hz(chord[(beat * 3) % 4] + 12), when + (beat % 3 ? 0 : BEAT / 2), BEAT * 1.4, 0.13, 4000);
      when += BEAT; beat++;
    }
  }
  function hear(tell) {
    frame = requestAnimationFrame(() => hear(tell));
    if (!ear) { return; }
    ear.getByteFrequencyData(bins);
    const bands = new Array(128);
    for (let i = 0; i < 128; i++) {
      let top = 0;
      for (let b = edges[i]; b < Math.max(edges[i] + 1, edges[i + 1]); b++) { top = Math.max(top, bins[b]); }
      bands[i] = Math.min(1, (top / 255) ** 1.6 * 1.15);
    }
    tell(bands);
  }
  return {
    start(tell, loud = 0.22) {
      ctx = new AudioContext();
      const volume = ctx.createGain();
      out = ctx.createGain(); ear = ctx.createAnalyser();
      ear.fftSize = 2048; ear.smoothingTimeConstant = 0.72; ear.minDecibels = -78; ear.maxDecibels = -18;
      volume.gain.setValueAtTime(0.0001, ctx.currentTime); volume.gain.exponentialRampToValueAtTime(Math.max(loud, 0.0001), ctx.currentTime + 0.8);
      out.connect(ear); out.connect(volume).connect(ctx.destination);
      noise = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
      const data = noise.getChannelData(0);
      for (let i = 0; i < data.length; i++) { data[i] = Math.random() * 2 - 1; }
      bins = new Uint8Array(ear.frequencyBinCount);
      edges = Array.from({ length: 129 }, (_, i) => Math.round(35 * (13000 / 35) ** (i / 128) / (ctx.sampleRate / ear.fftSize)));
      beat = 0; when = ctx.currentTime + 0.08;
      plan(); timer = setInterval(plan, 120); hear(tell);
    },
    stop() {
      clearInterval(timer); cancelAnimationFrame(frame);
      if (ctx) { ctx.close(); }
      ctx = ear = null;
    },
  };
})();
