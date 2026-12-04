/*
 * Reign of Fortune - procedural sound effects.
 *
 * Everything here is synthesised with the Web Audio API, so there are no
 * extra asset files to load or cache. Music and effects have independent
 * mute and volume preferences, managed by audio.js, so turning the loop down
 * never silences the reels.
 */
(function () {
  "use strict";

  var prefs = window.ROF_AUDIO
    ? window.ROF_AUDIO.read()
    : { sfxMuted: false, sfxVolume: 0.9 };
  var ctx = null;
  var master = null;
  var noiseBuf = null;

  /* Effects are short transients; a little boost keeps them above the loop. */
  var OUTPUT_BOOST = 2.3;

  function audio() {
    if (!ctx) {
      var Ctor = window.AudioContext || window.webkitAudioContext;
      if (!Ctor) return null;
      try {
        ctx = new Ctor();
      } catch (err) {
        return null;
      }
      master = ctx.createGain();
      master.connect(ctx.destination);
      applyGain();
    }
    if (ctx.state === "suspended") ctx.resume();
    return ctx;
  }

  function applyGain() {
    if (!ctx || !master) return;
    var level = prefs.sfxMuted ? 0 : Math.min(1.6, prefs.sfxVolume * OUTPUT_BOOST);
    master.gain.setTargetAtTime(level, ctx.currentTime, 0.02);
  }

  function audible() {
    return !prefs.sfxMuted && prefs.sfxVolume > 0;
  }

  function tone(freq, dur, type, vol, delay, slideTo) {
    if (!audible()) return;
    var c = audio();
    if (!c) return;
    var t0 = c.currentTime + (delay || 0);
    var osc = c.createOscillator();
    var gain = c.createGain();
    osc.type = type || "sine";
    osc.frequency.setValueAtTime(freq, t0);
    if (slideTo) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(20, slideTo), t0 + dur);
    }
    gain.gain.setValueAtTime(0.0001, t0);
    gain.gain.exponentialRampToValueAtTime(vol || 0.1, t0 + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(gain);
    gain.connect(master);
    osc.start(t0);
    osc.stop(t0 + dur + 0.03);
  }

  function noise(dur, vol, filterType, freq, q, delay) {
    if (!audible()) return;
    var c = audio();
    if (!c) return;
    if (!noiseBuf) {
      var len = Math.floor(c.sampleRate * 2);
      noiseBuf = c.createBuffer(1, len, c.sampleRate);
      var data = noiseBuf.getChannelData(0);
      for (var i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    }
    var t0 = c.currentTime + (delay || 0);
    var src = c.createBufferSource();
    src.buffer = noiseBuf;
    var filter = c.createBiquadFilter();
    filter.type = filterType || "lowpass";
    filter.frequency.setValueAtTime(freq || 1800, t0);
    filter.Q.value = q || 0.7;
    var gain = c.createGain();
    gain.gain.setValueAtTime(0.0001, t0);
    gain.gain.exponentialRampToValueAtTime(vol || 0.18, t0 + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    src.connect(filter);
    filter.connect(gain);
    gain.connect(master);
    src.start(t0);
    src.stop(t0 + dur + 0.03);
  }

  function hash(text) {
    var h = 2166136261;
    for (var i = 0; i < text.length; i++) {
      h ^= text.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  // Minor-pentatonic steps keep every symbol's cue consonant.
  var SCALE = [0, 2, 3, 5, 7, 10, 12, 14, 15, 17];

  function invoke(key) {
    var h = hash(String(key || "grid"));
    var semis = SCALE[h % SCALE.length];
    var freq = 220 * Math.pow(2, semis / 12);
    tone(freq, 0.16, "triangle", 0.10, 0);
    tone(freq * 1.5, 0.22, "sine", 0.05, 0.012);
    noise(0.09, 0.04, "highpass", 3200, 0.8, 0);
  }

  function spin() {
    noise(0.32, 0.08, "bandpass", 950, 1.4, 0);
    tone(150, 0.28, "sawtooth", 0.04, 0, 300);
  }

  /* One soft click per reel as it locks, rising across the six columns. */
  function lock(column) {
    var index = Math.max(0, Math.min(5, Number(column) || 0));
    tone(520 + index * 55, 0.055, "square", 0.022, 0);
    noise(0.035, 0.018, "highpass", 2800, 0.9, 0);
  }

  var MATCH_NOTES = {
    "8-9":   [523.25, 659.25],
    "10-11": [523.25, 659.25, 783.99, 1046.50],
    "12+":   [523.25, 659.25, 783.99, 1046.50, 1318.51, 1567.98]
  };

  function match(wins) {
    if (!wins || !wins.length) return;
    var tier = "8-9";
    for (var i = 0; i < wins.length; i++) {
      var t = wins[i].tier;
      if (t === "12+") { tier = "12+"; break; }
      if (t === "10-11") tier = "10-11";
    }
    var notes = MATCH_NOTES[tier] || MATCH_NOTES["8-9"];
    notes.forEach(function (freq, index) {
      tone(freq, 0.26, "sine", tier === "12+" ? 0.10 : 0.08, index * 0.055);
      tone(freq * 2, 0.16, "triangle", 0.03, index * 0.055);
    });
    if (tier === "12+") {
      noise(0.5, 0.09, "highpass", 4200, 0.9, 0.12);
      tone(130.81, 0.5, "sine", 0.08, 0);
    }
  }

  function thunder() {
    noise(0.18, 0.32, "highpass", 2400, 0.8, 0);
    noise(1.5, 0.22, "lowpass", 210, 1.0, 0.04);
    tone(54, 1.35, "sine", 0.14, 0.05, 34);
    tone(110, 0.5, "sawtooth", 0.04, 0.02, 58);
  }

  function preview() {
    audio();
    tone(523.25, 0.16, "sine", 0.10, 0);
    tone(659.25, 0.16, "sine", 0.09, 0.09);
    tone(783.99, 0.22, "triangle", 0.08, 0.18);
  }

  /* ── dock and settings mute buttons ── */

  function paintButtons() {
    document.querySelectorAll("[data-sfx-toggle]").forEach(function (btn) {
      var muted = prefs.sfxMuted;
      btn.setAttribute("aria-pressed", muted ? "true" : "false");
      btn.setAttribute("aria-label", (muted ? "Unmute" : "Mute") + " sound effects");
      btn.title = (muted ? "Unmute" : "Mute") + " sound effects";
      btn.classList.toggle("is-muted", muted);
      var label = btn.querySelector("[data-sfx-label]");
      if (label) label.textContent = muted ? "Muted" : "SFX";
    });
  }

  function wireButtons() {
    document.querySelectorAll("[data-sfx-toggle]").forEach(function (btn) {
      if (btn.dataset.sfxBound) return;
      btn.dataset.sfxBound = "1";
      btn.addEventListener("click", function () {
        prefs = window.ROF_AUDIO.write({ sfxMuted: !prefs.sfxMuted });
        if (!prefs.sfxMuted) {
          audio();
          preview();
        }
        paintButtons();
      });
    });
    paintButtons();
  }

  if (window.ROF_AUDIO) {
    window.ROF_AUDIO.subscribe(function (next) {
      prefs = next;
      applyGain();
      paintButtons();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireButtons);
  } else {
    wireButtons();
  }

  // Keep existing call sites working.
  function setMuted(value) {
    if (window.ROF_AUDIO) {
      prefs = window.ROF_AUDIO.write({ sfxMuted: Boolean(value) });
    } else {
      prefs.sfxMuted = Boolean(value);
    }
    applyGain();
    paintButtons();
  }

  window.ROF_SFX = {
    invoke: invoke,
    spin: spin,
    lock: lock,
    match: match,
    thunder: thunder,
    preview: preview,
    setMuted: setMuted,
    unlock: audio
  };
})();
