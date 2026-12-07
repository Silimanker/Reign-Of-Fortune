(function () {
  "use strict";

  var prefs = window.ROF_AUDIO
    ? window.ROF_AUDIO.read()
    : { musicVolume: 0.22, sfxVolume: 0.9, musicMuted: false, sfxMuted: false };

  var audioEl = null;
  var currentSrc = "";
  var currentLabel = "Music";
  var pendingPlay = false;

  function audio() {
    if (!audioEl) {
      audioEl = document.querySelector("[data-music-audio]");
    }
    return audioEl;
  }

  function applyVolume() {
    var el = audio();
    if (!el) return;
    el.volume = prefs.musicMuted ? 0 : prefs.musicVolume;
  }

  function tryPlay() {
    var el = audio();
    if (!el || !currentSrc || prefs.musicMuted) return;
    var result = el.play();
    if (result && result.catch) {
      result.catch(function () { pendingPlay = true; });
    }
  }

  function setTrack(src, label) {
    currentSrc = src || "";
    currentLabel = label || "Music";

    var el = audio();
    if (!el) return;

    if (!currentSrc) {
      el.pause();
      el.removeAttribute("src");
      el.load();
      refresh();
      return;
    }

    if (el.getAttribute("src") !== currentSrc) {
      el.setAttribute("src", currentSrc);
      el.load();
    }
    applyVolume();
    tryPlay();
    refresh();
  }

  function refresh() {
    document.querySelectorAll("[data-music-toggle]").forEach(function (btn) {
      var muted = prefs.musicMuted;
      btn.setAttribute("aria-pressed", muted ? "true" : "false");
      btn.setAttribute("aria-label", (muted ? "Unmute" : "Mute") + " music");
      btn.title = (muted ? "Unmute" : "Mute") + " music";
      btn.classList.toggle("is-muted", muted);
      var label = btn.querySelector("[data-music-label]");
      if (label) label.textContent = muted ? "Muted" : currentLabel;
    });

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

  function toggleMusic() {
    if (window.ROF_AUDIO) {
      prefs = window.ROF_AUDIO.write({ musicMuted: !prefs.musicMuted });
    } else {
      prefs.musicMuted = !prefs.musicMuted;
    }
    applyVolume();
    if (!prefs.musicMuted) tryPlay();
    refresh();
  }

  function toggleSfx() {
    if (window.ROF_AUDIO) {
      prefs = window.ROF_AUDIO.write({ sfxMuted: !prefs.sfxMuted });
    } else {
      prefs.sfxMuted = !prefs.sfxMuted;
    }
    if (window.ROF_SFX) {
      window.ROF_SFX.setMuted(prefs.sfxMuted);
      if (!prefs.sfxMuted) window.ROF_SFX.preview();
    }
    refresh();
  }

  function unlock() {
    if (pendingPlay) {
      pendingPlay = false;
      tryPlay();
    }
  }

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!target || !target.closest) return;

    if (target.closest("[data-music-toggle]")) {
      event.preventDefault();
      toggleMusic();
      return;
    }
    if (target.closest("[data-sfx-toggle]")) {
      event.preventDefault();
      toggleSfx();
    }
  });

  document.addEventListener("pointerdown", unlock);
  document.addEventListener("keydown", unlock);

  if (window.ROF_AUDIO) {
    window.ROF_AUDIO.subscribe(function (next) {
      prefs = next;
      applyVolume();
      refresh();
    });
  }

  window.rofAudio = {
    setTrack: setTrack,
    refresh: refresh,
    toggleMusic: toggleMusic,
    toggleSfx: toggleSfx,
    readPrefs: function () { return prefs; },
    setMusicVolume: function (value) {
      if (window.ROF_AUDIO) {
        prefs = window.ROF_AUDIO.write({ musicVolume: Number(value) });
      } else {
        prefs.musicVolume = Number(value);
      }
      applyVolume();
      refresh();
    },
    setSfxVolume: function (value) {
      if (window.ROF_AUDIO) {
        prefs = window.ROF_AUDIO.write({ sfxVolume: Number(value) });
      } else {
        prefs.sfxVolume = Number(value);
      }
      if (window.ROF_SFX) window.ROF_SFX.setMuted(prefs.sfxMuted);
      refresh();
    }
  };

  refresh();
})();
