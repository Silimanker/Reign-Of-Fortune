/*
 * Reign of Fortune - per-screen music.
 *
 * Browsers refuse to start audio before a gesture, so the first pointer or
 * key press arms playback. The mute preference survives reloads in
 * localStorage; the playback position survives navigation in sessionStorage,
 * so a screen resumes its loop where it left off instead of restarting.
 *
 * Every exit path pauses the loop: pagehide for normal navigation, freeze
 * for the back/forward cache, and visibilitychange for a background tab.
 * Only one screen should ever be audible at a time.
 */
(function () {
  "use strict";

  var dock = document.querySelector("[data-music]");
  if (!dock) return;

  var audio = dock.querySelector("[data-music-audio]");
  var toggle = dock.querySelector("[data-music-toggle]");
  var label = dock.querySelector("[data-music-label]");
  if (!audio || !toggle) return;

  var MUTE_KEY = "rof:music-muted";
  var POS_KEY = "rof:music-position";
  var src = audio.getAttribute("src") || "";
  var track = dock.getAttribute("data-track") || "music";
  var muted = false;
  var started = false;
  var armed = false;
  var lastSaved = 0;
  var wasPlaying = false;

  function readMuted() {
    try {
      return window.localStorage.getItem(MUTE_KEY) === "1";
    } catch (err) {
      return false;
    }
  }

  function writeMuted(value) {
    try {
      window.localStorage.setItem(MUTE_KEY, value ? "1" : "0");
    } catch (err) {
      /* storage can be unavailable in private windows */
    }
  }

  function readPosition() {
    try {
      return JSON.parse(window.sessionStorage.getItem(POS_KEY) || "null");
    } catch (err) {
      return null;
    }
  }

  function writePosition() {
    if (!started || !audio.duration || !isFinite(audio.duration)) return;
    try {
      window.sessionStorage.setItem(
        POS_KEY,
        JSON.stringify({ src: src, t: audio.currentTime })
      );
    } catch (err) {
      /* ignore */
    }
  }

  function paint() {
    dock.classList.toggle("is-muted", muted);
    toggle.setAttribute("aria-pressed", muted ? "true" : "false");
    toggle.setAttribute("aria-label", (muted ? "Unmute " : "Mute ") + track);
    toggle.title = (muted ? "Unmute " : "Mute ") + track;
    if (label) label.textContent = muted ? "Muted" : "Music";
  }

  function attempt() {
    // A background tab should not start a loop while another screen is in
    // front of the player.
    if (document.visibilityState === "hidden") return;
    if (!audio.paused) {
      started = true;
      return;
    }
    var promise = audio.play();
    if (promise && typeof promise.catch === "function") {
      promise.then(function () {
        started = true;
      }).catch(function () {
        arm();
      });
    } else {
      started = true;
    }
  }

  function arm() {
    if (armed) return;
    armed = true;
    ["pointerdown", "keydown", "touchstart"].forEach(function (eventName) {
      window.addEventListener(eventName, function once() {
        window.removeEventListener(eventName, once);
        attempt();
      }, { passive: true });
    });
  }

  // A page left in the back/forward cache can keep its media element alive.
  // Pause on every exit so the next screen never plays over this one.
  function stopPlayback() {
    writePosition();
    if (!audio.paused) audio.pause();
  }

  muted = readMuted();
  audio.muted = muted;
  audio.volume = 0.6;

  if (audio.error) {
    dock.hidden = true;
    return;
  }

  var saved = readPosition();
  if (saved && saved.src === src && typeof saved.t === "number") {
    audio.addEventListener("loadedmetadata", function () {
      if (saved.t > 1 && saved.t < audio.duration - 2) {
        audio.currentTime = saved.t;
      }
    }, { once: true });
  }

  audio.addEventListener("playing", function () {
    started = true;
  });
  audio.addEventListener("timeupdate", function () {
    var now = Date.now();
    if (now - lastSaved > 2000) {
      lastSaved = now;
      writePosition();
    }
  });
  audio.addEventListener("error", function () {
    dock.hidden = true;
  });
  window.addEventListener("pagehide", stopPlayback);
  document.addEventListener("freeze", stopPlayback);
  window.addEventListener("pageshow", function (event) {
    if (event.persisted) attempt();
  });
  // A second tab (or a backgrounded tab) must not keep its loop running
  // under the screen the player is actually looking at.
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") {
      wasPlaying = !audio.paused;
      stopPlayback();
    } else if (wasPlaying) {
      wasPlaying = false;
      attempt();
    }
  });

  toggle.addEventListener("click", function () {
    muted = !muted;
    audio.muted = muted;
    writeMuted(muted);
    paint();
    if (!muted) attempt();
  });

  paint();
  attempt();
})();
