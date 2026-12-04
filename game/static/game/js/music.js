/*
 * Reign of Fortune - one music session for the whole app.
 *
 * Browsers refuse to start audio before a gesture, so the first pointer or
 * key press arms playback. The mute preference survives reloads in
 * localStorage; the playback position survives navigation in sessionStorage,
 * so a screen resumes its loop where it left off instead of restarting.
 *
 * There is exactly one owner of the audio session at a time. Every page
 * claims it on load (even a page with no music), and every other open
 * document hears the change through a storage event and stops immediately.
 * That covers the back/forward cache, a second tab, and any missed
 * navigation event. pagehide, freeze and visibilitychange are kept as
 * extra stop paths.
 */
(function () {
  "use strict";

  var OWNER_KEY = "rof:music-owner";
  var POS_KEY = "rof:music-position";

  var token = "m" + Date.now().toString(36) + Math.random().toString(36).slice(2);

  function storageGet(key) {
    try {
      return window.localStorage.getItem(key);
    } catch (err) {
      return null;
    }
  }

  function storageSet(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (err) {
      /* storage can be unavailable in private windows */
    }
  }

  function storageRemove(key) {
    try {
      window.localStorage.removeItem(key);
    } catch (err) {
      /* ignore */
    }
  }

  function claim() {
    storageSet(OWNER_KEY, token);
  }

  function release() {
    if (storageGet(OWNER_KEY) === token) storageRemove(OWNER_KEY);
  }

  // Claim the session before anything else, so a screen without music (the
  // sanctum, a paytable, the title screen) still silences the loop that was
  // playing on the screen before it.
  claim();

  var dock = document.querySelector("[data-music]");
  if (!dock) return;

  var audio = dock.querySelector("[data-music-audio]");
  var toggle = dock.querySelector("[data-music-toggle]");
  var label = dock.querySelector("[data-music-label]");
  if (!audio || !toggle) return;

  var src = audio.getAttribute("src") || "";
  var track = dock.getAttribute("data-track") || "music";
  var prefs = window.ROF_AUDIO
    ? window.ROF_AUDIO.read()
    : { musicMuted: false, musicVolume: 0.22 };
  var muted = prefs.musicMuted;
  var started = false;
  var armed = false;
  var lastSaved = 0;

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
    if (storageGet(OWNER_KEY) !== token) claim();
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

  // Stop this screen's loop and remember where it was, so returning to the
  // screen continues the track instead of starting a second copy.
  function stopPlayback() {
    writePosition();
    if (!audio.paused) audio.pause();
  }

  muted = prefs.musicMuted;
  audio.muted = muted;
  audio.volume = prefs.musicVolume;

  if (window.ROF_AUDIO) {
    window.ROF_AUDIO.subscribe(function (next) {
      prefs = next;
      muted = next.musicMuted;
      audio.muted = muted;
      audio.volume = next.musicVolume;
      paint();
      if (!muted) attempt();
    });
  }

  if (audio.error) {
    dock.hidden = true;
    release();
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
    release();
  });

  // A loop must never outlive the screen that owns it.
  window.addEventListener("pagehide", function () {
    stopPlayback();
    release();
  });
  window.addEventListener("beforeunload", stopPlayback);
  document.addEventListener("freeze", stopPlayback);

  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    claim();
    attempt();
  });

  // Another document took the session: stop at once, even if this page is
  // still sitting in the back/forward cache or in another tab.
  window.addEventListener("storage", function (event) {
    if (event.key !== OWNER_KEY) return;
    if (!event.newValue || event.newValue === token) return;
    stopPlayback();
  });

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") {
      stopPlayback();
    } else {
      // Becoming the visible screen takes the session back, even if another
      // tab claimed it while this one was in the background.
      claim();
      if (started) attempt();
    }
  });

  toggle.addEventListener("click", function () {
    prefs = window.ROF_AUDIO
      ? window.ROF_AUDIO.write({ musicMuted: !muted })
      : { musicMuted: !muted, musicVolume: audio.volume };
    muted = prefs.musicMuted;
    audio.muted = muted;
    paint();
    if (!muted) attempt();
  });

  paint();
  attempt();
})();
