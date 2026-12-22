/* ══════════════════════════════════════════════════════════════════════
   全知圣殿 · 机魂声学工坊 / Sanctum Audio
   All ceremony & apparatus sound effects are synthesized locally through
   the Web Audio API. No network, no audio asset dependencies for SFX.
   ══════════════════════════════════════════════════════════════════════ */
(function (global) {
  'use strict';

  var AudioCtor = global.AudioContext || global.webkitAudioContext;
  var ctx = null;
  var master = null;
  var compressor = null;
  var bellBus = null;
  var noiseCache = {};
  var mediaControllers = [];

  function clamp(value, lo, hi) {
    return Math.min(hi, Math.max(lo, value));
  }

  function ensureContext() {
    if (!AudioCtor) return null;
    try {
      if (!ctx) {
        ctx = new AudioCtor({ latencyHint: 'interactive' });
        master = ctx.createGain();
        master.gain.value = 0.86;
        compressor = ctx.createDynamicsCompressor();
        compressor.threshold.value = -13;
        compressor.knee.value = 18;
        compressor.ratio.value = 4.5;
        compressor.attack.value = 0.006;
        compressor.release.value = 0.24;
        master.connect(compressor);
        compressor.connect(ctx.destination);
      }
      if (ctx.state === 'suspended') {
        var p = ctx.resume();
        if (p && typeof p.catch === 'function') p.catch(function () {});
      }
      return ctx;
    } catch (err) {
      return null;
    }
  }

  function noiseBuffer(c, seconds) {
    var key = String(seconds);
    if (noiseCache[key]) return noiseCache[key];
    var length = Math.max(1, Math.floor(c.sampleRate * seconds));
    var buffer = c.createBuffer(1, length, c.sampleRate);
    var data = buffer.getChannelData(0);
    for (var i = 0; i < length; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    noiseCache[key] = buffer;
    return buffer;
  }

  function tone(c, destination, opts) {
    var osc = c.createOscillator();
    osc.type = opts.type || 'sine';
    var t0 = opts.start;
    osc.frequency.setValueAtTime(opts.from, t0);
    if (opts.to && opts.to !== opts.from) {
      if (opts.exp) {
        osc.frequency.exponentialRampToValueAtTime(Math.max(1, opts.to), t0 + (opts.glide || opts.duration * 0.4));
      } else {
        osc.frequency.linearRampToValueAtTime(opts.to, t0 + (opts.glide || opts.duration * 0.4));
      }
    }
    var gain = c.createGain();
    var peak = Math.max(0.0002, opts.gain);
    var attack = Math.max(0.002, opts.attack || 0.008);
    var hold = opts.hold || 0;
    gain.gain.setValueAtTime(0.0001, t0);
    gain.gain.exponentialRampToValueAtTime(peak, t0 + attack);
    if (hold > 0) gain.gain.setValueAtTime(peak, t0 + attack + hold);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + Math.max(attack + hold + 0.02, opts.duration));
    osc.connect(gain);
    gain.connect(destination);
    osc.start(t0);
    osc.stop(t0 + opts.duration + 0.05);
    return osc;
  }

  /* ───────────────────────── Apparatus drip SFX ───────────────────────── */

  function playDripSound() {
    var c = ensureContext();
    if (!c) return false;
    try {
      var t = c.currentTime + 0.015;

      // 1) Brass valve: quick pressure click + low mechanical clunk.
      var mech = c.createGain();
      mech.gain.value = 1;
      mech.connect(master);

      var click = c.createBufferSource();
      click.buffer = noiseBuffer(c, 0.1);
      var clickFilter = c.createBiquadFilter();
      clickFilter.type = 'bandpass';
      clickFilter.frequency.value = 2650;
      clickFilter.Q.value = 1.6;
      var clickGain = c.createGain();
      clickGain.gain.setValueAtTime(0.24, t);
      clickGain.gain.exponentialRampToValueAtTime(0.0001, t + 0.048);
      click.connect(clickFilter);
      clickFilter.connect(clickGain);
      clickGain.connect(mech);
      click.start(t);
      click.stop(t + 0.11);

      // small metal spring tick a few ms later
      tone(c, mech, { type: 'triangle', from: 2380, to: 1780, exp: true, glide: 0.025, start: t + 0.018, duration: 0.085, gain: 0.055, attack: 0.003 });
      tone(c, mech, { type: 'triangle', from: 186, to: 92, exp: true, glide: 0.06, start: t, duration: 0.13, gain: 0.115, attack: 0.004 });

      // valve wheel ratchet texture
      for (var i = 0; i < 3; i++) {
        tone(c, mech, { type: 'square', from: 760 - i * 55, to: 520, exp: true, glide: 0.02, start: t + 0.055 + i * 0.038, duration: 0.05, gain: 0.018, attack: 0.002 });
      }

      // 2) Liquid droplet forms and detaches: a rounded upward "bloop".
      var dropT = t + 0.14;
      tone(c, master, { type: 'sine', from: 565, to: 1460, exp: true, glide: 0.075, start: dropT, duration: 0.18, gain: 0.095, attack: 0.014 });
      tone(c, master, { type: 'sine', from: 840, to: 1970, exp: true, glide: 0.05, start: dropT + 0.055, duration: 0.12, gain: 0.034, attack: 0.008 });

      // 3) Drop strikes the reliquary bowl: bright droplet plip + bronze chime.
      var hitT = t + 0.39;
      tone(c, master, { type: 'sine', from: 310, to: 164, exp: true, glide: 0.06, start: hitT, duration: 0.17, gain: 0.13, attack: 0.006 });

      var impact = c.createBufferSource();
      impact.buffer = noiseBuffer(c, 0.12);
      var impactFilter = c.createBiquadFilter();
      impactFilter.type = 'bandpass';
      impactFilter.frequency.value = 1750;
      impactFilter.Q.value = 0.9;
      var impactGain = c.createGain();
      impactGain.gain.setValueAtTime(0.11, hitT);
      impactGain.gain.exponentialRampToValueAtTime(0.0001, hitT + 0.075);
      impact.connect(impactFilter);
      impactFilter.connect(impactGain);
      impactGain.connect(master);
      impact.start(hitT);
      impact.stop(hitT + 0.14);

      // Soft bronze chime with a short echoing tail.
      var chimeBus = c.createGain();
      chimeBus.gain.value = 1;
      var delay = c.createDelay(0.6);
      delay.delayTime.value = 0.165;
      var feedback = c.createGain();
      feedback.gain.value = 0.24;
      var wet = c.createGain();
      wet.gain.value = 0.36;
      chimeBus.connect(master);
      chimeBus.connect(delay);
      delay.connect(feedback);
      feedback.connect(delay);
      delay.connect(wet);
      wet.connect(master);

      var chime = [
        { hz: 783.99, gain: 0.056, dur: 0.95, type: 'sine' },
        { hz: 1174.66, gain: 0.042, dur: 0.78, type: 'sine' },
        { hz: 1567.98, gain: 0.032, dur: 0.62, type: 'sine' },
        { hz: 2349.32, gain: 0.018, dur: 0.42, type: 'sine' },
        { hz: 146.83, gain: 0.06, dur: 1.25, type: 'triangle' }
      ];
      for (var j = 0; j < chime.length; j++) {
        var p = chime[j];
        tone(c, chimeBus, { type: p.type, from: p.hz, start: hitT + 0.012 + j * 0.004, duration: p.dur, gain: p.gain, attack: 0.009 });
      }
      return true;
    } catch (err) {
      return false;
    }
  }

  /* ───────────────────────── Sovereign bell SFX ───────────────────────── */

  function scheduleBellToll(c, destination, t, strength) {
    var hum = 55; // Hz — a very large bronze bell
    var s = clamp(strength, 0.2, 1.2);

    // Bright metallic strike transient.
    var strike = c.createBufferSource();
    strike.buffer = noiseBuffer(c, 0.3);
    var bp = c.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = 1280 + Math.random() * 360;
    bp.Q.value = 0.72;
    var lp = c.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 4300;
    var strikeGain = c.createGain();
    strikeGain.gain.setValueAtTime(0.0001, t);
    strikeGain.gain.exponentialRampToValueAtTime(0.22 * s, t + 0.008);
    strikeGain.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
    strike.connect(bp);
    bp.connect(lp);
    lp.connect(strikeGain);
    strikeGain.connect(destination);
    strike.start(t);
    strike.stop(t + 0.31);

    // Inharmonic partial series, each doubled with a slight detune for warble.
    var partials = [
      [0.5, 0.30, 7.4, 'sine'],
      [1.0, 0.35, 5.9, 'sine'],
      [1.19, 0.205, 4.8, 'sine'],
      [1.5, 0.19, 4.1, 'sine'],
      [2.0, 0.17, 3.2, 'sine'],
      [2.51, 0.115, 2.55, 'sine'],
      [2.99, 0.12, 2.15, 'sine'],
      [4.17, 0.072, 1.6, 'sine'],
      [5.43, 0.05, 1.2, 'sine'],
      [6.81, 0.034, 0.95, 'sine']
    ];

    for (var i = 0; i < partials.length; i++) {
      var part = partials[i];
      for (var d = 0; d < 2; d++) {
        var osc = c.createOscillator();
        osc.type = part[3];
        osc.frequency.value = hum * part[0];
        osc.detune.value = (d === 0 ? -4.2 : 4.2) + (Math.random() * 2 - 1) * 1.4;
        var g = c.createGain();
        var peak = part[1] * s * (d === 0 ? 0.64 : 0.36);
        var decay = part[2] * (0.93 + Math.random() * 0.13);
        var attack = 0.012 + (i > 5 ? 0.004 : 0);
        g.gain.setValueAtTime(0.0001, t);
        g.gain.exponentialRampToValueAtTime(Math.max(0.0002, peak), t + attack);
        g.gain.exponentialRampToValueAtTime(0.0001, t + decay);
        osc.connect(g);
        g.connect(destination);
        osc.start(t);
        osc.stop(t + decay + 0.06);
      }
    }

    // Deep chest-thump fundamental.
    var thump = c.createOscillator();
    thump.type = 'sine';
    thump.frequency.setValueAtTime(96, t);
    thump.frequency.exponentialRampToValueAtTime(41, t + 0.34);
    var tg = c.createGain();
    tg.gain.setValueAtTime(0.0001, t);
    tg.gain.exponentialRampToValueAtTime(0.30 * s, t + 0.028);
    tg.gain.exponentialRampToValueAtTime(0.0001, t + 1.35);
    thump.connect(tg);
    tg.connect(destination);
    thump.start(t);
    thump.stop(t + 1.45);
  }

  /**
   * Schedule a sequence of deep synthesized tolls. Returns the scheduling
   * window in seconds relative to the call, for optional visual syncing.
   */
  function startBellSequence(options) {
    options = options || {};
    var c = ensureContext();
    var delay = Number.isFinite(options.delay) ? options.delay : 0.45;
    var gap = Number.isFinite(options.gap) ? options.gap : 1.6;
    var count = Number.isFinite(options.count) ? options.count : 3;
    if (!c) return null;
    try {
      stopBell();
      var bus = c.createGain();
      bus.gain.value = 0.82;
      bus.connect(master);
      bellBus = bus;
      var base = c.currentTime + delay;
      for (var i = 0; i < count; i++) {
        scheduleBellToll(c, bus, base + i * gap, i === count - 1 ? 0.96 : 1);
      }
      return { audioStart: base, delay: delay, gap: gap, count: count, endsAt: base + (count - 1) * gap + 5.2 };
    } catch (err) {
      return null;
    }
  }

  function stopBell() {
    if (!ctx || !bellBus) {
      bellBus = null;
      return;
    }
    var bus = bellBus;
    bellBus = null;
    try {
      var t = ctx.currentTime;
      bus.gain.cancelScheduledValues(t);
      bus.gain.setTargetAtTime(0.0001, t, 0.035);
    } catch (err) { /* noop */ }
    global.setTimeout(function () {
      try { bus.disconnect(); } catch (err) { /* noop */ }
    }, 420);
  }

  /**
   * Route the real bell MP3 (<audio id="bellAudio">) through an AnalyserNode.
   * Returns a reusable controller: the same media element must never be passed
   * to createMediaElementSource twice. The analyser feeds both the master bus
   * and app.js's realtime low-frequency / residual-hum visual driver.
   */
  function attachMediaAnalyser(el) {
    if (!el) return null;
    for (var i = 0; i < mediaControllers.length; i++) {
      if (mediaControllers[i].el === el) return mediaControllers[i];
    }
    var c = ensureContext();
    if (!c) return null;
    try {
      var source = c.createMediaElementSource(el);
      var analyser = c.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.78;
      analyser.minDecibels = -90;
      analyser.maxDecibels = -10;
      var gain = c.createGain();
      gain.gain.value = 1.0;
      source.connect(analyser);
      analyser.connect(gain);
      gain.connect(master);
      var controller = { el: el, source: source, analyser: analyser, gain: gain, context: c };
      mediaControllers.push(controller);
      return controller;
    } catch (err) {
      return null;
    }
  }

  function getState() {
    return {
      context: ctx ? ctx.state : 'uninitialized',
      bellScheduled: !!bellBus
    };
  }

  global.SanctumAudio = {
    version: '1.0.0',
    unlock: ensureContext,
    playDripSound: playDripSound,
    startBellSequence: startBellSequence,
    stopBell: stopBell,
    attachMediaAnalyser: attachMediaAnalyser,
    getState: getState
  };
})(window);
