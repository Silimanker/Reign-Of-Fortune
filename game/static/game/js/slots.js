/* Reign of Fortune – scatter-pay slot controller
 *
 * The server owns all outcomes. This file:
 *   1. Sends a spin request with the chosen stake.
 *   2. Rolls each reel column down and settles it on the server's grid.
 *   3. Highlights winning cells, collapses them, and repeats.
 *   4. Replays every free spin of a Heavenly Tribulation automatically.
 *   5. Shows banners and updates the wallet display.
 *
 * No randomness happens here. The JS is purely cosmetic.
 */
(function () {
  "use strict";

  var cfgEl = document.getElementById("rof-config");
  if (!cfgEl) return;
  var cfg = JSON.parse(cfgEl.textContent);

  /* ── element refs ── */
  var spinBtn      = document.getElementById("spinBtn");
  var spinLabel    = document.getElementById("spinLabel");
  var stakeInput   = document.getElementById("stakeInput");
  var ringValue    = document.getElementById("ringValue");
  var balanceValue = document.getElementById("balanceValue");
  var winPotential = document.getElementById("winPotential");
  var winBanner    = document.getElementById("winBanner");
  var lossBanner   = document.getElementById("lossBanner");
  var winLabel     = document.getElementById("winLabel");
  var winAmount    = document.getElementById("winAmount");
  var cascadeLabel = document.getElementById("cascadeLabel");
  var winMsg       = document.getElementById("winMsg");
  var lossMsg      = document.getElementById("lossMsg");
  var winPopup     = document.getElementById("winPopup");
  var winPopupLabel = document.getElementById("winPopupLabel");
  var winPopupAmount = document.getElementById("winPopupAmount");
  var winPopupMeta = document.getElementById("winPopupMeta");
  var winPopupIcon = document.getElementById("winPopupIcon");
  var winPopupTimer = null;
  var favorBar     = document.getElementById("favorBar");
  var favorPct     = document.getElementById("favorPct");
  var bonusBar     = document.getElementById("bonusBar");
  var bonusSpinsLeft = document.getElementById("bonusSpinsLeft");
  var bonusMult    = document.getElementById("bonusMult");
  var bonusWin     = document.getElementById("bonusWin");
  var skipFeatureBtn = document.getElementById("skipFeatureBtn");
  var featureOverlay = document.getElementById("featureOverlay");
  var featureOverlayText = document.getElementById("featureOverlayText");
  var closeFeatureOverlay = document.getElementById("closeFeatureOverlay");
  var featPlayed   = document.getElementById("featPlayed");
  var featBestMult = document.getElementById("featBestMult");
  var featTotal    = document.getElementById("featTotal");
  var gridEl       = document.getElementById("slotGrid");
  var csrfMeta     = document.querySelector('meta[name="csrf-token"]');
  var eventAlert = document.getElementById("eventAlert");
  var eventAlertIcons = document.getElementById("eventAlertIcons");
  var eventAlertTitle = document.getElementById("eventAlertTitle");
  var eventAlertMessages = document.getElementById("eventAlertMessages");
  var autoRollCount = document.getElementById("autoRollCount");
  var autoRollBtn = document.getElementById("autoRollBtn");
  var autoRollStatus = document.getElementById("autoRollStatus");
  var betaCount = document.getElementById("betaCount");
  var betaStatus = document.getElementById("betaStatus");

  /* ── symbol lookup (from server config) ── */
  var symMap = {};
  cfg.symbols.forEach(function (s) { symMap[s.key] = s; });

  /* The five ladder symbols that earn their own centred popup. */
  var POPUP_TIERS = {
    demon_core: 1,
    talisman: 2,
    immortal_pill: 3,
    flying_sword: 4,
    phoenix_feather: 5
  };

  /* ── state ── */
  var state = {
    spinning: false,
    balance:  cfg.player.balance,
    favor:    cfg.player.fortuneFavor,
    stake:    cfg.mode.default,
    rollTimer: null,
    autoActive: false,
    autoRemaining: 0,
    autoTimer: null,
    currentAutoSpin: false,
    featureRun: null,
  };

  /* ──────────────── helpers ──────────────── */

  function money(v) {
    return Number(v).toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  /* Header and wallet chips stay one line even at nine figures. The exact
     figure lives in a title tooltip and on the wallet page. */
  function compactMoney(v) {
    var n = Number(v) || 0;
    var abs = Math.abs(n);
    if (abs >= 1000000000) return (n / 1000000000).toFixed(2) + "B";
    if (abs >= 1000000) return (n / 1000000).toFixed(2) + "M";
    return Number.isInteger(n)
      ? n.toLocaleString("en-PH", { maximumFractionDigits: 0 })
      : money(n);
  }

  function sleep(ms) {
    return new Promise(function (resolve) {
      window.setTimeout(resolve, ms);
    });
  }

  function toast(msg, isError) {
    var host = document.getElementById("jsToasts");
    if (!host) {
      host = document.createElement("div");
      host.id = "jsToasts";
      host.className = "pointer-events-none fixed inset-x-0 bottom-0 z-50 flex flex-col items-center gap-2 p-4 sm:items-end sm:p-6";
      document.body.appendChild(host);
    }
    var el = document.createElement("div");
    el.className = "result-pop pointer-events-auto flex max-w-md items-start gap-3 rounded-xl border border-line bg-ink-3 px-4 py-3 shadow-2xl";
    var dot = isError ? "bg-ember" : "bg-jade";
    el.innerHTML = '<span class="mt-1 h-2 w-2 shrink-0 rounded-full ' + dot + '"></span><p class="text-sm leading-snug text-mist"></p>';
    el.querySelector("p").textContent = msg;
    host.appendChild(el);
    setTimeout(function () { el.remove(); }, 6000);
  }

  /* A cancellable delay used while the bonus is auto-playing. The Skip
     button marks the run and wakes every waiting step at once. */
  function makeRun() {
    return { skip: false, timers: [], resolvers: [] };
  }

  function runSleep(run, ms) {
    if (!run) return sleep(ms);
    if (run.skip) return Promise.resolve();
    return new Promise(function (resolve) {
      var timer = window.setTimeout(finish, ms);
      function finish() {
        window.clearTimeout(timer);
        var ti = run.timers.indexOf(timer);
        if (ti >= 0) run.timers.splice(ti, 1);
        var ri = run.resolvers.indexOf(finish);
        if (ri >= 0) run.resolvers.splice(ri, 1);
        resolve();
      }
      run.timers.push(timer);
      run.resolvers.push(finish);
    });
  }

  function cancelRun(run) {
    if (!run || run.skip) return;
    run.skip = true;
    run.timers.forEach(function (timer) { window.clearTimeout(timer); });
    run.timers = [];
    var resolvers = run.resolvers.slice();
    run.resolvers = [];
    resolvers.forEach(function (resolve) { resolve(); });
  }

  /* ──────────────── grid rendering ──────────────── */

  function makeCell(key) {
    var el = document.createElement("div");
    el.className = "slot-cell slot-idle aspect-square flex items-center justify-center relative overflow-hidden";
    el.setAttribute("role", "gridcell");
    setCellSymbol(el, key);
    return el;
  }

  function setCellSymbol(el, key) {
    var sym = symMap[key] || {};
    el.dataset.key = key;
    el.setAttribute("aria-label", sym.name || key);
    var inner = document.createElement("div");
    inner.className = "flex flex-col items-center justify-center w-full h-full p-0.5";

    if (sym.icon) {
      var img = document.createElement("img");
      img.src   = sym.icon;
      img.alt   = sym.name || key;
      img.className = "w-full max-w-[94%] object-contain drop-shadow-sm";
      inner.appendChild(img);
    } else if (sym.glyph) {
      var span = document.createElement("span");
      span.textContent = sym.glyph;
      span.className   = "font-display text-lg font-bold";
      span.style.color = sym.color || "#e8eaef";
      inner.appendChild(span);
    }

    el.replaceChildren(inner);
  }

  function renderGrid(keys) {
    /* keys: array of 30 symbol-key strings */
    gridEl.innerHTML = "";
    keys.forEach(function (k) {
      gridEl.appendChild(makeCell(k));
    });
  }

  function highlightCells(indices, winColor) {
    var cells = gridEl.querySelectorAll(".slot-cell");
    indices.forEach(function (i) {
      var c = cells[i];
      if (!c) return;
      c.classList.remove("slot-idle");
      c.classList.add("slot-win");
      c.style.borderColor = winColor || "rgba(69,195,147,0.7)";
      c.style.background  = "rgba(69,195,147,0.12)";
      c.style.boxShadow   = "0 0 16px rgba(69,195,147,0.3)";
    });
  }

  function dimNonWinning(winIndices) {
    var cells = gridEl.querySelectorAll(".slot-cell");
    var set   = {};
    winIndices.forEach(function (i) { set[i] = true; });
    cells.forEach(function (c, i) {
      if (!set[i]) {
        c.style.opacity = "0.35";
      }
    });
  }

  function resetCells() {
    var cells = gridEl.querySelectorAll(".slot-cell");
    cells.forEach(function (c) {
      c.classList.remove("slot-win");
      c.style.borderColor = "";
      c.style.background  = "";
      c.style.boxShadow   = "";
      c.style.opacity     = "";
    });
  }

  function flashWinCells(cells) {
    /* brief pulse animation on winning cells */
    cells.forEach(function (i) {
      var c = gridEl.querySelectorAll(".slot-cell")[i];
      if (!c) return;
      c.style.transform = "scale(1.06)";
      setTimeout(function () { c.style.transform = ""; }, 250);
    });
  }

  /* ──────────────── scatter pip indicator ──────────────── */

  function updatePips(n) {
    var pips = document.querySelectorAll("[data-pip]");
    pips.forEach(function (p, idx) {
      var active = idx < n;
      p.style.borderColor = active ? "#9d7bf0" : "";
      p.style.background  = active ? "rgba(157,123,240,.35)" : "";
      p.style.boxShadow   = active ? "0 0 8px rgba(157,123,240,.6)" : "";
    });
  }

  /* ──────────────── wallet display ──────────────── */

  function paintWallet() {
    var txt = compactMoney(state.balance);
    var exact = money(state.balance) + " SS";
    if (ringValue) {
      ringValue.textContent = txt;
      ringValue.title = exact;
    }
    if (balanceValue) {
      balanceValue.textContent = txt;
      balanceValue.title = exact;
    }

    var fv = Math.min(100, state.favor);
    if (favorBar) favorBar.style.width = fv + "%";
    if (favorPct) favorPct.textContent = fv + "%";
  }

  function paintPotential() {
    var stake = Number(stakeInput.value) || state.stake;
    /* Top paytable tier shown for one qualifying symbol cluster. */
    winPotential.textContent = money(stake * 500) + " SS";
  }

  /* ──────────────── spin controls ──────────────── */

  function setBusy(busy) {
    spinBtn.disabled = busy || state.autoActive;
    stakeInput.disabled = busy || state.autoActive;
    document.querySelectorAll("[data-stake]").forEach(function (b) {
      b.disabled = busy || state.autoActive;
    });
    syncAutoControls();
  }

  function syncAutoControls() {
    spinBtn.disabled = state.spinning || state.autoActive;
    stakeInput.disabled = state.spinning || state.autoActive;
    document.querySelectorAll("[data-stake]").forEach(function (b) {
      b.disabled = state.spinning || state.autoActive;
    });
    autoRollBtn.textContent = state.autoActive
      ? "Stop auto (" + state.autoRemaining + " left)"
      : "Start auto";
    autoRollBtn.setAttribute("aria-pressed", state.autoActive ? "true" : "false");
    autoRollBtn.disabled = state.spinning && !state.autoActive;
    autoRollCount.disabled = state.autoActive || state.spinning;
    document.querySelectorAll("[data-beta-symbol]").forEach(function (b) {
      b.disabled = state.spinning;
    });
  }

  function stopAutoRoll(message) {
    var wasActive = state.autoActive;
    state.autoActive = false;
    state.autoRemaining = 0;
    window.clearTimeout(state.autoTimer);
    state.autoTimer = null;
    if (wasActive && message) autoRollStatus.textContent = message;
    syncAutoControls();
  }

  function startAutoRoll() {
    if (state.spinning) return;
    state.autoRemaining = Number(autoRollCount.value);
    if (!state.autoRemaining) return;
    state.autoActive = true;
    autoRollStatus.textContent = "Auto-roll active: " + state.autoRemaining + " spins remaining.";
    syncAutoControls();
    doSpin();
  }

  function showEventAlerts(data) {
    var messages = [];
    var icons = [];
    var notable = false;

    if (data.scatters > 0) {
      if (data.feature) {
        messages.push(data.scatters + " scatter seals — Heavenly Tribulation triggered.");
      } else {
        messages.push(data.scatters + " scatter seal" + (data.scatters === 1 ? "" : "s") +
          " landed; " + cfg.scatterMin + " needed to trigger the feature.");
      }
      icons.push("dao_emblem", "heavenly_tribulation");
    }

    (data.steps || []).forEach(function (step) {
      (step.wins || []).forEach(function (win) {
        var symbol = symMap[win.key];
        if (!symbol || symbol.tier !== "high") return;
        var message = symbol.name + " — " + win.count + " matching (" + win.tier +
          "), " + win.mult + "× stake";
        if (step.mult > 1) message += " × " + step.mult + " cascade multiplier";
        messages.push(message + ".");
        icons.push(symbol.key);
        notable = true;
      });
    });

    if (data.feature && data.feature.bestMult > 1) {
      messages.push("Free-spin cascade multiplier reached ×" +
        data.feature.bestMult.toFixed(1) + ".");
      icons.push("flying_sword");
      notable = true;
    }

    eventAlertIcons.replaceChildren();
    icons.slice(0, 3).forEach(function (key) {
      var symbol = symMap[key];
      if (!symbol || !symbol.icon) return;
      var icon = document.createElement("img");
      icon.src = symbol.icon;
      icon.alt = symbol.name;
      icon.className = "h-9 w-9 rounded-full border border-line bg-ink-3 object-contain p-1";
      eventAlertIcons.appendChild(icon);
    });
    eventAlertMessages.replaceChildren();
    messages.forEach(function (message) {
      var item = document.createElement("li");
      item.textContent = message;
      eventAlertMessages.appendChild(item);
    });
    eventAlertTitle.textContent = data.feature
      ? "Feature triggered"
      : notable ? "High-tier payout" : "Scatter alert";
    eventAlert.classList.toggle("hidden", messages.length === 0);
    return notable || Boolean(data.feature) || data.scatters > 0;
  }

  /* ──────────────── reel roll-down ────────────────
     All six columns tumble together. They settle left to right, each one
     dropping onto the server's grid for that column, so the result is
     readable in about seven-tenths of a second after the response lands. */

  function clearRollTimer() {
    if (state.rollTimer !== null) {
      window.clearInterval(state.rollTimer);
      state.rollTimer = null;
    }
  }

  function startSpinAnimation() {
    clearRollTimer();
    var cells = gridEl.querySelectorAll(".slot-cell");
    cells.forEach(function (cell) {
      cell.classList.remove("slot-win", "slot-settle");
      cell.classList.add("slot-spinning");
    });
    state.rollTimer = window.setInterval(function () {
      cells.forEach(function (cell) {
        if (!cell.classList.contains("slot-spinning")) return;
        var symbol = cfg.symbols[Math.floor(Math.random() * cfg.symbols.length)];
        setCellSymbol(cell, symbol.key);
      });
    }, 65);
  }

  function settleSpin(grid, run) {
    return (async function () {
      if (run && run.skip) return;

      var cells = gridEl.querySelectorAll(".slot-cell");
      if (cells.length !== grid.length) {
        renderGrid(grid);
        cells = gridEl.querySelectorAll(".slot-cell");
      }

      var lastDelay = 0;
      for (var col = 0; col < 6; col++) {
        (function (column) {
          var delay = 30 + column * 55 + Math.random() * 35;
          lastDelay = Math.max(lastDelay, delay);
          var timer = window.setTimeout(function () {
            if (run && run.skip) return;
            for (var row = 0; row < 5; row++) {
              var index = row * 6 + column;
              var cell = cells[index];
              if (!cell) continue;
              setCellSymbol(cell, grid[index]);
              cell.classList.remove("slot-spinning");
              cell.classList.add("slot-settle");
              (function (settled) {
                window.setTimeout(function () {
                  settled.classList.remove("slot-settle");
                }, 180);
              })(cell);
            }
            if (window.ROF_SFX) window.ROF_SFX.lock(column);
          }, delay);
          if (run) run.timers.push(timer);
        })(col);
      }

      await runSleep(run, lastDelay + 170);
      clearRollTimer();
      cells.forEach(function (cell) {
        cell.classList.remove("slot-spinning", "slot-settle");
      });
    })();
  }

  function rollIn(grid, duration, run) {
    return (async function () {
      if (run && run.skip) return;
      startSpinAnimation();
      await runSleep(run, duration);
      if (run && run.skip) return;
      await settleSpin(grid, run);
    })();
  }

  /* Animate a cascade chain: highlight cells, wait, then show next grid.
     Free spins pass ``quick`` so ten of them do not take half a minute. */
  function playCascades(steps, finalGrid, run, quick) {
    return (async function () {
      if (!steps || steps.length === 0) {
        renderGrid(finalGrid);
        return;
      }

      var startWait = quick ? 100 : 170;
      var stepWait = quick ? 360 : 620;

      for (var i = 0; i < steps.length; i++) {
        if (run && run.skip) break;
        var step = steps[i];
        resetCells();
        renderGrid(step.grid);
        await runSleep(run, startWait);
        if (run && run.skip) break;
        if (window.ROF_SFX) window.ROF_SFX.match(step.wins);
        highlightCells(step.cells);
        dimNonWinning(step.cells);
        flashWinCells(step.cells);
        await runSleep(run, stepWait);
      }

      resetCells();
      renderGrid(finalGrid);
    })();
  }

  /* ──────────────── bonus presentation ──────────────── */

  function playFeature(feat, finalGrid, run) {
    return (async function () {
      if (!feat || !feat.spins || !feat.spins.length) return;

      bonusBar.classList.remove("hidden");
      bonusSpinsLeft.textContent = String(feat.spins.length);
      bonusMult.textContent = "×1";
      bonusWin.textContent = "0.00 SS";

      var playedWin = 0;
      for (var i = 0; i < feat.spins.length; i++) {
        if (run.skip) break;
        var spin = feat.spins[i];
        bonusSpinsLeft.textContent = String(feat.spins.length - i);
        bonusMult.textContent = "×" + Number(spin.mult || 1).toFixed(1);

        await rollIn(spin.grid, 170, run);
        if (run.skip) break;
        await playCascades(spin.steps, spin.finalGrid || spin.grid, run, true);

        playedWin += Number(spin.payout) || 0;
        bonusWin.textContent = money(playedWin) + " SS";
        bonusSpinsLeft.textContent = String(Math.max(0, feat.spins.length - i - 1));
        if (run.skip) break;
        await runSleep(run, 140);
      }

      bonusSpinsLeft.textContent = "0";
      bonusWin.textContent = money(feat.total) + " SS";
      if (run.skip) renderGrid(finalGrid);
    })();
  }

  /* The overlay is the end-of-feature receipt. During auto-roll it stays
     closed so the next spin is never blocked behind a modal; the bonus bar
     above the reels already carries the same totals. */
  function showFeature(feat, opts) {
    if (!feat) {
      bonusBar.classList.add("hidden");
      return;
    }
    bonusBar.classList.remove("hidden");
    bonusSpinsLeft.textContent = "0";
    bonusMult.textContent      = "×" + feat.bestMult.toFixed(1);
    bonusWin.textContent       = money(feat.total) + " SS";
    featPlayed.textContent     = feat.played;
    featBestMult.textContent   = "×" + feat.bestMult.toFixed(1);
    featTotal.textContent      = "+" + money(feat.total) + " SS";

    if (opts && opts.silent) return;

    featureOverlayText.textContent =
      feat.played + " spins beneath the storm. The Flying Sword never sleeps.";
    featureOverlay.classList.add("is-open");
    if (window.ROF_SFX) window.ROF_SFX.thunder();
    closeFeatureOverlay.focus();
  }

  function hideWinPopup() {
    window.clearTimeout(winPopupTimer);
    winPopupTimer = null;
    if (winPopup) winPopup.classList.remove("is-visible");
  }

  /* Find the highest ladder symbol paid anywhere in the spin (including the
     free spins), so the centred popup carries the best match of the round. */
  function bestPopupMatch(data) {
    var best = null;
    function scan(steps) {
      (steps || []).forEach(function (step) {
        (step.wins || []).forEach(function (win) {
          var rank = POPUP_TIERS[win.key];
          if (!rank) return;
          if (!best || rank > best.rank) {
            best = { key: win.key, rank: rank, win: win };
          }
        });
      });
    }
    scan(data.steps);
    if (data.feature && data.feature.spins) {
      data.feature.spins.forEach(function (spin) { scan(spin.steps); });
    }
    return best;
  }

  /* A centred, symbol-themed receipt for the high ladder. The inline banner
     still reports the result; this layer adds the flourish. */
  function showWinPopup(data, match) {
    if (match === undefined) match = bestPopupMatch(data);
    var notable = Boolean(match) || Boolean(data.feature)
      || Number(data.cascades) >= 3
      || Number(data.payout) >= Number(data.stake) * 5;
    if (!winPopup || !data.win || !notable) {
      hideWinPopup();
      return;
    }

    winPopup.className = "win-popup";
    if (winPopupIcon) winPopupIcon.replaceChildren();

    if (match) {
      var symbol = symMap[match.key] || {};
      winPopup.classList.add("has-icon", "win-popup--" + match.key);
      winPopupLabel.textContent = symbol.name || "High match";

      if (winPopupIcon) {
        if (symbol.icon) {
          var img = document.createElement("img");
          img.src = symbol.icon;
          img.alt = "";
          winPopupIcon.appendChild(img);
        } else if (symbol.glyph) {
          var glyph = document.createElement("span");
          glyph.textContent = symbol.glyph;
          glyph.style.color = symbol.color || "";
          glyph.style.fontSize = "2rem";
          glyph.style.fontWeight = "700";
          winPopupIcon.appendChild(glyph);
        }
      }

      var matchMeta = [];
      if (match.win.count) matchMeta.push(match.win.count + " matching");
      if (match.win.tier) matchMeta.push(match.win.tier);
      if (match.win.mult) matchMeta.push("\u00d7" + Number(match.win.mult).toFixed(0) + " stake");
      winPopupMeta.textContent = matchMeta.join(" \u00b7 ");
    } else {
      winPopupLabel.textContent = data.feature
        ? "Heavenly Tribulation"
        : data.cascades > 1 ? "Cascade win" : "Win";

      var meta = [];
      if (data.cascades > 1) meta.push(data.cascades + " cascades");
      if (Number(data.favorBoost) > 0) {
        meta.push("Favor +" + Math.round(Number(data.favorBoost) * 100) + "%");
      }
      winPopupMeta.textContent = meta.join(" \u00b7 ");
    }

    winPopupAmount.textContent = "+" + money(data.payout) + " SS";

    winPopup.classList.remove("is-visible");
    void winPopup.offsetWidth;
    winPopup.classList.add("is-visible");

    window.clearTimeout(winPopupTimer);
    winPopupTimer = window.setTimeout(hideWinPopup, match ? 3400 : 2600);
  }

  function showBanners(data) {
    /* One receipt per win: a ladder symbol earns the centred popup, while
       everything else keeps the inline banner underneath the reels. */
    var match = data.win ? bestPopupMatch(data) : null;

    if (data.win) {
      winBanner.classList.toggle("hidden", Boolean(match));
      lossBanner.classList.add("hidden");

      winLabel.textContent   = data.cascades > 1
        ? "Cascade Win ×" + data.cascades
        : data.feature ? "Bonus Win" : "Win";
      winAmount.textContent  = "+" + money(data.payout) + " SS";
      winMsg.textContent     = data.message;
      cascadeLabel.textContent = data.cascades > 1
        ? data.cascades + " cascades"
        : "";
      showWinPopup(data, match);
      if (match) return;
    } else {
      winBanner.classList.add("hidden");
      lossBanner.classList.remove("hidden");
      lossMsg.textContent = data.message;
      hideWinPopup();
    }

    /* Bounce-in animation */
    var banner = data.win ? winBanner : lossBanner;
    banner.classList.remove("result-pop");
    void banner.offsetWidth;
    banner.classList.add("result-pop");
  }

  function prependRecent(data) {
    var list = document.getElementById("recentSpins");
    if (!list) return;
    var empty = list.querySelector("[data-empty]");
    if (empty) empty.remove();

    /* find the first symbol from first step */
    var key   = (data.steps && data.steps.length && data.steps[0].wins && data.steps[0].wins.length)
                ? data.steps[0].wins[0].key : "dao_emblem";
    var sym   = symMap[key] || {};
    var won   = data.win;

    var li = document.createElement("li");
    li.className = "flex items-center gap-3 rounded-lg border border-line/70 bg-ink-2/70 px-3 py-2 result-pop";
    var iconHtml = sym.icon
      ? '<img src="' + sym.icon + '" alt="" class="h-7 w-7 object-contain">'
      : '<span class="flex h-7 w-7 items-center justify-center text-sm font-bold text-mist-faint">\u25c6</span>';
    li.innerHTML = iconHtml
      + '<span class="min-w-0 flex-1 truncate text-sm text-mist">' + cfg.mode.name + '</span>'
      + '<span class="num text-xs ' + (won ? "text-jade" : "text-mist-faint") + '">'
      + (won ? "+" : "\u2212") + money(won ? data.payout : data.stake) + '</span>';
    list.insertBefore(li, list.firstChild);
    while (list.children.length > 8) list.removeChild(list.lastChild);
  }

  /* ──────────────── spin ──────────────── */

  async function doSpin(force) {
    if (state.spinning) return;
    var stake = Number(stakeInput.value) || 0;
    state.stake = stake;

    if (stake < cfg.mode.min || stake > cfg.mode.max) {
      toast("This table takes " + cfg.mode.min.toLocaleString() + " to " + cfg.mode.max.toLocaleString() + " SS.", true);
      stopAutoRoll("Auto-roll stopped: stake is outside this table's limits.");
      return;
    }
    if (stake > state.balance) {
      toast("Your wallet cannot cover that stake.", true);
      stopAutoRoll("Auto-roll stopped: balance cannot cover the next stake.");
      return;
    }

    var body = { mode: cfg.mode.slug, stake: stake };
    if (force && typeof force === "object" && force.symbol) body.force = force;

    if (window.ROF_SFX) window.ROF_SFX.spin();

    state.spinning = true;
    state.currentAutoSpin = state.autoActive;
    setBusy(true);
    spinLabel.textContent = "Invoking…";
    winBanner.classList.add("hidden");
    lossBanner.classList.add("hidden");
    hideWinPopup();
    updatePips(0);
    eventAlert.classList.add("hidden");
    featureOverlay.classList.remove("is-open");
    if (state.featureRun) cancelRun(state.featureRun);
    state.featureRun = null;
    bonusBar.classList.add("hidden");

    var spinStartedAt = Date.now();
    startSpinAnimation();

    try {
      var res = await fetch(cfg.spinUrl, {
        method: "POST",
        headers: {
          "Content-Type":  "application/json",
          "X-CSRFToken":   csrfMeta ? csrfMeta.content : ""
        },
        body: JSON.stringify(body)
      });
      var data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || "The mountain refused.");

      /* Leave the reels tumbling for a moment even on a fast response, then
         settle each column onto the real grid. */
      var remainingRoll = Math.max(0, 1000 - (Date.now() - spinStartedAt));
      if (remainingRoll > 0) await sleep(remainingRoll);

      var firstGrid = (data.steps && data.steps.length) ? data.steps[0].grid : data.grid;
      await settleSpin(firstGrid);
      updatePips(Math.min(data.scatters || 0, 4));
      await playCascades(data.steps, data.grid);

      if (data.feature) {
        var run = makeRun();
        state.featureRun = run;
        await playFeature(data.feature, data.grid, run);
        state.featureRun = null;
      }

      state.balance = Number(data.balance);
      state.favor   = Number(data.fortuneFavor);
      paintWallet();
      showBanners(data);
      showFeature(data.feature, { silent: state.currentAutoSpin });
      showEventAlerts(data);
      prependRecent(data);

      if (state.currentAutoSpin) state.autoRemaining -= 1;
      state.currentAutoSpin = false;
      state.spinning = false;
      setBusy(false);
      spinLabel.textContent = "Invoke the Grid";

      if (data.forced) {
        stopAutoRoll("Test spin complete. Auto-roll is off while testing.");
        if (betaStatus) {
          betaStatus.textContent = "Forced outcome played. "
            + (data.win ? "Paid +" + money(data.payout) + " SS." : "No win this time.")
            + (data.feature ? " Heavenly Tribulation opened." : "");
        }
      } else if (state.autoActive && state.autoRemaining <= 0) {
        stopAutoRoll("Auto-roll finished its selected spin limit.");
      } else if (state.autoActive) {
        autoRollStatus.textContent = "Auto-roll active: " + state.autoRemaining + " spins remaining.";
        state.autoTimer = window.setTimeout(function () { doSpin(); }, 450);
      }
    } catch (err) {
      clearRollTimer();
      state.spinning = false;
      setBusy(false);
      spinLabel.textContent = "Invoke the Grid";
      state.currentAutoSpin = false;
      stopAutoRoll("Auto-roll stopped because the spin request failed.");
      if (betaStatus) betaStatus.textContent = "Test spin failed: " + (err.message || "unknown error");
      toast(err.message || "Something went wrong.", true);
    }
  }

  /* ──────────────── wiring ──────────────── */

  spinBtn.addEventListener("click", function () { doSpin(); });
  autoRollBtn.addEventListener("click", function () {
    if (state.autoActive) {
      stopAutoRoll("Auto-roll stopped. The current spin, if any, will finish.");
    } else {
      startAutoRoll();
    }
  });

  if (skipFeatureBtn) {
    skipFeatureBtn.addEventListener("click", function () {
      if (!state.featureRun) return;
      cancelRun(state.featureRun);
      autoRollStatus.textContent = "Bonus skipped to the result.";
    });
  }

  closeFeatureOverlay.addEventListener("click", function () {
    featureOverlay.classList.remove("is-open");
    spinBtn.focus();
  });

  /* Beta tester: one button per symbol forces a grid holding N copies of it.
     The server replays it through the normal cascade and bonus rules. */
  document.querySelectorAll("[data-beta-symbol]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (state.spinning) return;
      var key = btn.dataset.betaSymbol;
      var sym = symMap[key] || {};
      var count = Number(betaCount && betaCount.value) || 8;
      if (window.ROF_SFX) window.ROF_SFX.invoke(key);
      stopAutoRoll("Auto-roll stopped for a test spin.");
      if (betaStatus) {
        betaStatus.textContent = "Forcing " + count + " \u00d7 " + (sym.name || key) + "\u2026";
      }
      doSpin({ symbol: key, count: count });
    });
  });

  document.querySelectorAll("[data-stake]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      stakeInput.value = btn.dataset.stake;
      state.stake = Number(btn.dataset.stake);
      paintPotential();
    });
  });

  stakeInput.addEventListener("input", function () {
    state.stake = Number(stakeInput.value) || 0;
    paintPotential();
  });

  /* The idle grid is a preview, not a spin result; show the full symbol set. */
  var previewSymbols = [];
  while (previewSymbols.length < 30) {
    cfg.symbols.forEach(function (symbol) { previewSymbols.push(symbol.key); });
  }
  previewSymbols = previewSymbols.slice(0, 30);
  for (var i = previewSymbols.length - 1; i > 0; i--) {
    var j = Math.floor(Math.random() * (i + 1));
    var key = previewSymbols[i];
    previewSymbols[i] = previewSymbols[j];
    previewSymbols[j] = key;
  }
  renderGrid(previewSymbols);
  syncAutoControls();
  paintWallet();
  paintPotential();

})();
