/*
 * Shared audio preferences for music and sound effects.
 *
 * Stored as one JSON object so the settings page, the music dock and the
 * effects engine always agree. Same-tab changes dispatch `rof:audio`; other
 * tabs hear the usual `storage` event.
 */
(function () {
  "use strict";

  var KEY = "rof:audio-prefs";
  var LEGACY_MUSIC_MUTE = "rof:music-muted";
  var DEFAULTS = {
    musicVolume: 0.22,
    sfxVolume: 0.9,
    musicMuted: false,
    sfxMuted: false
  };

  function clamp(value, fallback) {
    var number = Number(value);
    if (!isFinite(number)) return fallback;
    return Math.min(1, Math.max(0, number));
  }

  function read() {
    var stored = null;
    try {
      stored = JSON.parse(window.localStorage.getItem(KEY) || "null");
    } catch (err) {
      stored = null;
    }
    var prefs = {
      musicVolume: DEFAULTS.musicVolume,
      sfxVolume: DEFAULTS.sfxVolume,
      musicMuted: DEFAULTS.musicMuted,
      sfxMuted: DEFAULTS.sfxMuted
    };
    if (stored && typeof stored === "object") {
      prefs.musicVolume = clamp(stored.musicVolume, prefs.musicVolume);
      prefs.sfxVolume = clamp(stored.sfxVolume, prefs.sfxVolume);
      prefs.musicMuted = Boolean(stored.musicMuted);
      prefs.sfxMuted = Boolean(stored.sfxMuted);
    } else {
      /* Carry over the old single music-mute flag. */
      try {
        prefs.musicMuted = window.localStorage.getItem(LEGACY_MUSIC_MUTE) === "1";
      } catch (err) {
        /* ignore */
      }
    }
    return prefs;
  }

  function write(patch) {
    var next = read();
    if (patch) {
      Object.keys(patch).forEach(function (key) {
        if (key === "musicVolume" || key === "sfxVolume") {
          next[key] = clamp(patch[key], next[key]);
        } else if (key === "musicMuted" || key === "sfxMuted") {
          next[key] = Boolean(patch[key]);
        }
      });
    }
    try {
      window.localStorage.setItem(KEY, JSON.stringify(next));
    } catch (err) {
      /* storage can be unavailable in private windows */
    }
    window.dispatchEvent(new CustomEvent("rof:audio", { detail: next }));
    return next;
  }

  function subscribe(callback) {
    callback(read());
    window.addEventListener("rof:audio", function (event) {
      callback(event.detail || read());
    });
    window.addEventListener("storage", function (event) {
      if (event.key === KEY) callback(read());
    });
  }

  window.ROF_AUDIO = {
    defaults: DEFAULTS,
    read: read,
    write: write,
    subscribe: subscribe
  };
})();
