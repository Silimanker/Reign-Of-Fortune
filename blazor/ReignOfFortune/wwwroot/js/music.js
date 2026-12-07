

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

    }
  }

  function storageRemove(key) {
    try {
      window.localStorage.removeItem(key);
    } catch (err) {

    }
  }

  function claim() {
    storageSet(OWNER_KEY, token);
  }

  function release() {
    if (storageGet(OWNER_KEY) === token) storageRemove(OWNER_KEY);
  }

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
  var policyMuted = false;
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

    }
  }

  function paint() {
    var waiting = policyMuted && !muted;
    dock.classList.toggle("is-muted", muted);
    dock.classList.toggle("is-waiting", waiting);
    toggle.setAttribute("aria-pressed", muted ? "true" : "false");
    toggle.setAttribute("aria-label",
      muted ? "Unmute " + track : waiting ? "Start " + track : "Mute " + track);
    toggle.title = muted ? "Unmute " + track
      : waiting ? "Click or tap to start " + track : "Mute " + track;
    if (label) label.textContent = muted ? "Muted" : waiting ? "Tap for music" : "Music";
  }

  function attempt() {
    if (document.visibilityState === "hidden") return;
    if (storageGet(OWNER_KEY) !== token) claim();
    if (muted) return;
    if (!audio.paused) {
      started = true;
      return;
    }
    var promise = audio.play();
    if (promise && typeof promise.catch === "function") {
      promise.then(function () {
        started = true;
      }).catch(function () {
        if (policyMuted) {
          arm();
          return;
        }
        policyMuted = true;
        audio.muted = true;
        paint();
        var retry = audio.play();
        if (retry && typeof retry.catch === "function") {
          retry.catch(function () {
            policyMuted = false;
            audio.muted = false;
            paint();
          });
        }
        arm();
      });
    } else {
      started = true;
    }
  }

  var gestureEvents = ["pointerdown", "keydown", "touchstart"];

  function removeGesture() {
    if (!armed) return;
    armed = false;
    gestureEvents.forEach(function (eventName) {
      window.removeEventListener(eventName, unlock);
    });
  }

  function unlock(event) {
    if (event.target && event.target.closest
        && event.target.closest("[data-music-toggle]")) return;
    removeGesture();
    if (policyMuted) {
      policyMuted = false;
      audio.muted = false;
      paint();
    }
    attempt();
  }

  function arm() {
    if (armed) return;
    armed = true;
    gestureEvents.forEach(function (eventName) {
      window.addEventListener(eventName, unlock, { passive: true });
    });
  }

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

  window.addEventListener("storage", function (event) {
    if (event.key !== OWNER_KEY) return;
    if (!event.newValue || event.newValue === token) return;
    stopPlayback();
  });

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") {
      stopPlayback();
    } else {

      claim();
      if (started) attempt();
    }
  });

  toggle.addEventListener("click", function () {
    var nextMuted = policyMuted ? false : !muted;
    prefs = window.ROF_AUDIO
      ? window.ROF_AUDIO.write({ musicMuted: nextMuted })
      : { musicMuted: nextMuted, musicVolume: audio.volume };
    muted = prefs.musicMuted;
    policyMuted = false;
    audio.muted = muted;
    removeGesture();
    paint();
    if (!muted) attempt();
  });

  paint();
  attempt();
})();
