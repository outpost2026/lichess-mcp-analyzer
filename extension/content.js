// Content script: stages the game ID and renders a small panel.
// It never touches the network and never sees the bridge token.

(() => {
  if (window.__lcbContentLoaded) return;
  window.__lcbContentLoaded = true;

  const PANEL_ID = "lcb-panel";
  const MAX_POLLS = 900;
  const STAGE_LIMIT = 50;

  // Top-level lichess routes that look like ids but are not games.
  const RESERVED = new Set([
    "training", "analysis", "practice", "insights", "settings", "streamer",
    "broadcast", "tournament", "challenge", "coordinate", "developers",
    "learn", "games", "forum", "study", "team", "puzzle", "editor", "player",
    "relay", "appeal", "donate", "patron", "support", "privacy", "terms",
    "contact", "mobile", "video", "search", "account", "inbox", "features",
  ]);

  let currentId = null;
  let dismissedId = null;
  let ui = null;
  let busy = false;
  let settingsCache = null;
  let autoRunning = false;
  let autoHandled = false;
  const autoTriggered = new Set();

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function send(message) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(message, (response) => {
          if (chrome.runtime.lastError) {
            resolve({ ok: false, error: chrome.runtime.lastError.message });
            return;
          }
          resolve(response || { ok: false, error: "bez odpovědi" });
        });
      } catch (error) {
        resolve({ ok: false, error: String(error.message || error) });
      }
    });
  }

  function asGameId(segment) {
    if (!segment || RESERVED.has(segment.toLowerCase())) return null;
    // Exactly 8 characters is the real id; up to 4 trailing characters are
    // tolerated because shared links sometimes append them (seen: ...MUin).
    const match = segment.match(/^([A-Za-z0-9]{8})(?:[A-Za-z0-9]{0,4})?$/);
    if (!match) return null;
    const id = match[1];
    return RESERVED.has(id.toLowerCase()) ? null : id;
  }

  function detectGameId() {
    const parts = location.pathname.split("/").filter(Boolean);
    if (parts[0] === "game") return asGameId(parts[1]);
    if (parts.length === 1) return asGameId(parts[0]);
    if (parts.length === 2 && /^(white|black)$/.test(parts[1])) {
      return asGameId(parts[0]);
    }
    // Some round layouts expose the id on the app root instead of the path.
    const node = document.querySelector("[data-game-id]");
    const id = node?.getAttribute("data-game-id") || "";
    return /^[A-Za-z0-9]{8}$/.test(id) ? id : null;
  }

  function detectColor() {
    const wrap = document.querySelector(".cg-wrap");
    if (wrap) {
      if (wrap.classList.contains("orientation-black")) return "black";
      if (wrap.classList.contains("orientation-white")) return "white";
    }
    return null;
  }

  function gameOver() {
    const result = document.querySelector(".result");
    if (result && /^(1-0|0-1|1\/2-1\/2|½-½)$/.test(result.textContent.trim())) {
      return true;
    }
    const status = document.querySelector(".status");
    if (status && /(resign|mate|time|draw|stalemate|abort|cheat)/i.test(status.textContent)) {
      return true;
    }
    return false;
  }

  async function stage(gameId) {
    const { staged = [] } = await chrome.storage.local.get({ staged: [] });
    const finished = gameOver();
    const existing = staged.find((item) => item.id === gameId);
    if (existing) {
      if (finished && existing.phase !== "finished") {
        existing.phase = "finished";
        await chrome.storage.local.set({ staged });
      }
      return;
    }
    staged.unshift({ id: gameId, ts: Date.now(), phase: finished ? "finished" : "live" });
    await chrome.storage.local.set({ staged: staged.slice(0, STAGE_LIMIT) });
  }

  function setStatus(text, kind) {
    if (!ui) return;
    const nextKind = kind || "";
    if (ui.status.textContent === text && ui.status.dataset.kind === nextKind) return;
    ui.status.textContent = text;
    ui.status.dataset.kind = nextKind;
  }

  function showCard(cards) {
    if (!ui) return;
    ui.lastCards = cards || null;
    ui.metrics.textContent =
      window.LcbCard.line(cards, ui.color.value) || "ACPL – · přesnost –";
    // The card already leads with verdict, ACPL and accuracy; the plain
    // metric strip is only a fallback when no card is available.
    ui.metrics.hidden = Boolean(cards);
    window.LcbCard.renderList(ui.card, cards, ui.color.value);
  }

  function buildPanel(gameId, settings) {
    const panel = document.createElement("div");
    panel.id = PANEL_ID;

    const head = document.createElement("div");
    head.className = "lcb-head";
    const title = document.createElement("span");
    title.className = "lcb-title";
    title.textContent = "Coach";
    const code = document.createElement("code");
    code.textContent = gameId;
    const close = document.createElement("button");
    close.className = "lcb-close";
    close.type = "button";
    close.title = "Skrýt panel";
    close.setAttribute("aria-label", "Skrýt panel");
    close.textContent = "×";
    const fold = document.createElement("button");
    fold.className = "lcb-fold";
    fold.type = "button";
    fold.title = "Sbalit / rozbalit panel";
    fold.setAttribute("aria-label", "Sbalit panel");
    fold.setAttribute("aria-expanded", "true");
    fold.textContent = "–";
    fold.addEventListener("click", () => {
      const min = panel.classList.toggle("lcb-min");
      fold.setAttribute("aria-expanded", String(!min));
      fold.setAttribute("aria-label", min ? "Rozbalit panel" : "Sbalit panel");
      fold.textContent = min ? "+" : "–";
    });
    head.append(title, code, fold, close);

    const row = document.createElement("div");
    row.className = "lcb-row";

    const color = document.createElement("select");
    color.title = "Perspektiva";
    color.setAttribute("aria-label", "Perspektiva analýzy");
    for (const [value, label] of [
      ["white", "Bílý"],
      ["black", "Černý"],
      ["both", "Obě barvy (2× čas)"],
    ]) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      color.append(option);
    }
    const detected = detectColor();
    const preferred = detected || settings.defaultColor;
    color.value = ["white", "black", "both"].includes(preferred) ? preferred : "both";

    const llmWrap = document.createElement("label");
    llmWrap.className = "lcb-check";
    const llm = document.createElement("input");
    llm.type = "checkbox";
    llm.checked = Boolean(settings.defaultLlm);
    llmWrap.append(llm, document.createTextNode(" LLM"));

    const autoWrap = document.createElement("label");
    autoWrap.className = "lcb-check";
    const auto = document.createElement("input");
    auto.type = "checkbox";
    auto.checked = Boolean(settings.autoAnalyze);
    autoWrap.append(auto, document.createTextNode(" Auto JSON"));

    const depth = document.createElement("select");
    depth.title = "Hloubka Stockfish";
    depth.setAttribute("aria-label", "Hloubka Stockfish");
    for (const value of [8, 10, 12, 14, 16, 18, 20]) {
      const option = document.createElement("option");
      option.value = String(value);
      option.textContent = `d${value}`;
      depth.append(option);
    }
    depth.value = String(settings.defaultDepth || 14);

    row.append(color, llmWrap, autoWrap, depth);

    const button = document.createElement("button");
    button.className = "lcb-run";
    button.type = "button";
    button.textContent = "Export JSON";

    const curve = document.createElement("button");
    curve.className = "lcb-curve";
    curve.type = "button";
    curve.textContent = "Analýza";
    curve.title = "Otevřít graf výhry v průběhu hry";

    const actions = document.createElement("div");
    actions.className = "lcb-actions";
    actions.append(button, curve);

    const status = document.createElement("div");
    status.className = "lcb-status";
    status.setAttribute("aria-live", "polite");
    status.setAttribute("role", "status");

    const card = document.createElement("div");
    card.className = "lcb-card-slot";

    const metrics = document.createElement("div");
    metrics.className = "lcb-metrics";
    metrics.textContent = "ACPL – · přesnost –";
    metrics.title = "Rychlý přehled: ACPL a interní přesnost z karty.";

    panel.append(head, metrics, row, actions, status, card);
    document.body.append(panel);

    ui = {
      panel, color, llm, auto, depth, button, curve, status, card, metrics, gameId,
      lastCards: null,
    };

    close.addEventListener("click", () => {
      dismissedId = ui ? ui.gameId : gameId;
      panel.remove();
      ui = null;
      busy = false;
      autoRunning = false;
    });

    button.addEventListener("click", () => runAnalysis());

    curve.addEventListener("click", () => {
      const pov =
        detectColor() ||
        (["white", "black"].includes(color.value) ? color.value : null);
      send({ type: "openReport", gameId, pov }).then((response) => {
        if (!response.ok) setStatus("Analýza: " + response.error, "error");
      });
    });

    color.addEventListener("change", () => {
      if (ui && ui.lastCards) {
        ui.metrics.textContent =
          window.LcbCard.line(ui.lastCards, ui.color.value) || "ACPL – · přesnost –";
        window.LcbCard.renderList(ui.card, ui.lastCards, ui.color.value);
      }
    });

    auto.addEventListener("change", async () => {
      settingsCache = { ...(settingsCache || {}), autoAnalyze: auto.checked };
      await chrome.storage.local.set({ autoAnalyze: auto.checked });
      setStatus(
        auto.checked ? "Auto JSON zapnuto — čekám na konec hry." : "Auto JSON vypnuto.",
        ""
      );
      if (auto.checked && gameOver() && currentId) maybeAutoAnalyze(currentId);
    });

    depth.addEventListener("change", async () => {
      const value = Number(depth.value);
      settingsCache = { ...(settingsCache || {}), defaultDepth: value };
      await chrome.storage.local.set({ defaultDepth: value });
    });

    if (!detected) {
      setStatus("Barvu nelze přečíst z desky — zkontroluj výběr.", "warn");
    } else if (gameOver()) {
      setStatus("Hra skončila — připraveno k vyhodnocení.", "");
    } else {
      setStatus("Hra běží — ID je uložené.", "");
    }
  }

  async function runAnalysis() {
    if (!ui || busy) return;
    const { gameId, color, llm, depth, button } = ui;
    busy = true;
    button.disabled = true;
    showCard(null);
    setStatus("Spouštím…", "");

    const started = await send({
      type: "analyze",
      gameId,
      color: color.value,
      llm: llm.checked,
      side: detectColor(),
      depth: Number(depth.value),
    });
    if (!started.ok) {
      setStatus("Chyba: " + started.error, "error");
      busy = false;
      button.disabled = false;
      return;
    }
    if (started.data.state === "done") {
      showCard(started.data.card);
      setStatus(
        `Hotovo: ${started.data.file}`,
        "done"
      );
      if (ui) ui.status.title = `Soubor: ${started.data.file}`;
      busy = false;
      button.disabled = false;
      return;
    }
    await poll(started.data.jobId);
  }

  async function poll(jobId) {
    const prefix = autoRunning ? "Auto: " : "";
    const owner = ui;
    let finished = false;
    let lastState = "";
    try {
      for (let i = 0; i < MAX_POLLS; i += 1) {
        await sleep(1000);
        if (!ui || ui !== owner) return;
        const response = await send({ type: "status", jobId });
        if (!ui || ui !== owner) return;
        if (!response.ok) {
          setStatus(prefix + "Chyba: " + response.error, "error");
          break;
        }
        const job = response.data;
        const elapsed = i + 1;
        if (job.state === "running") {
          if (lastState !== "running") {
            setStatus(`${prefix}Export běží…`, "running");
            lastState = "running";
          }
          ui.status.title = `Běží ${elapsed} s`;
        } else if (job.state === "queued" || job.state === "pending") {
          if (lastState !== "queued") {
            setStatus(`${prefix}Ve frontě — čeká na volný engine.`, "queued");
            lastState = "queued";
          }
          ui.status.title = `Ve frontě ${elapsed} s`;
        } else if (job.state === "done") {
          showCard(job.result?.card);
          setStatus(`${prefix}Hotovo: ${job.result.file}`, "done");
          ui.status.title = `Soubor: ${job.result.file}`;
          lastState = "done";
          finished = true;
          break;
        } else if (job.state === "error") {
          setStatus(prefix + "Chyba: " + (job.error?.message || "nezjištěno"), "error");
          ui.status.title = "";
          lastState = "error";
          finished = true;
          break;
        } else if (lastState !== "waiting") {
          setStatus(`${prefix}Čekám na odpověď bridge…`, "running");
          lastState = "waiting";
        }
      }
      if (!finished && ui === owner) {
        setStatus(
          `${prefix}Export trvá déle než 15 min. Zkus tlačítko znovu — existující soubor se nepočítá dvakrát.`,
          "warn"
        );
      }
    } finally {
      if (!ui || ui === owner) {
        autoRunning = false;
        busy = false;
        if (ui) ui.button.disabled = false;
      }
    }
  }

  async function maybeAutoAnalyze(gameId) {
    const settings = settingsCache;
    if (
      !settings?.autoAnalyze ||
      !settings.hasToken ||
      busy ||
      autoTriggered.has(gameId)
    ) {
      return;
    }
    autoTriggered.add(gameId);
    autoHandled = true;
    const { autoSeen = [] } = await chrome.storage.local.get({ autoSeen: [] });
    if (autoSeen.includes(gameId)) return;
    autoSeen.unshift(gameId);
    await chrome.storage.local.set({ autoSeen: autoSeen.slice(0, 50) });
    const side = detectColor();
    if (!side) {
      setStatus("Auto: přeskočeno — barvu nelze určit.", "warn");
      return;
    }
    const response = await send({
      type: "analyze",
      gameId,
      color: side,
      llm: Boolean(settings.defaultLlm),
      side,
      depth: Number(settings.defaultDepth || 14),
      auto: true,
    });
    if (!response.ok) {
      setStatus("Auto: chyba — " + response.error, "error");
      return;
    }
    autoRunning = true;
    busy = true;
    if (ui) ui.button.disabled = true;
    if (response.data?.state === "done") {
      showCard(response.data.card);
      setStatus("Auto: hotovo: " + response.data.file, "done");
      if (ui) ui.status.title = `Soubor: ${response.data.file}`;
      autoRunning = false;
      busy = false;
      if (ui) ui.button.disabled = false;
      return;
    }
    await poll(response.data?.jobId);
  }

  async function init(gameId) {
    currentId = gameId;
    await stage(gameId);
    const response = await send({ type: "settings" });
    const settings = response.ok
      ? response.data
      : { defaultColor: "both", defaultLlm: false, hasToken: false };
    settingsCache = settings;
    if (currentId !== gameId) return;
    if (document.getElementById(PANEL_ID)) return;
    buildPanel(gameId, settings);
    if (!settings.hasToken) {
      setStatus("Token není nastavený — otevři nastavení rozšíření.", "warn");
    } else {
      const jobs = await send({ type: "jobs" });
      const active = jobs.ok
        ? (jobs.data || []).find((job) => job.gameId === gameId)
        : null;
      if (active) {
        autoRunning = true;
        busy = true;
        if (ui) ui.button.disabled = true;
        await poll(active.jobId);
      }
    }
  }

  function tick() {
    const id = detectGameId();
    if (id !== currentId) {
      if (ui) {
        ui.panel.remove();
        ui = null;
      }
      if (dismissedId && dismissedId !== id) {
        dismissedId = null;
      }
      currentId = id;
      autoHandled = false;
      if (id && id !== dismissedId) init(id);
      return;
    }
    if (gameOver() && currentId && !autoHandled) {
      if (ui && ui.status.dataset.kind !== "done" && !busy) {
        if (!ui.status.textContent.startsWith("Hra skončila")) {
          setStatus("Hra skončila — připraveno k vyhodnocení.", "");
        }
      }
      maybeAutoAnalyze(currentId);
    }
  }

  chrome.storage.onChanged.addListener((changes) => {
    if (!settingsCache) return;
    if (changes.autoAnalyze) {
      settingsCache.autoAnalyze = Boolean(changes.autoAnalyze.newValue);
      if (ui) ui.auto.checked = settingsCache.autoAnalyze;
    }
    if (changes.defaultDepth) {
      settingsCache.defaultDepth = Number(changes.defaultDepth.newValue) || 14;
      if (ui) ui.depth.value = String(settingsCache.defaultDepth);
    }
    if (changes.bridgeToken) {
      settingsCache.hasToken = Boolean(changes.bridgeToken.newValue);
    }
  });

  tick();
  setInterval(tick, 1000);

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "ping") {
      sendResponse({
        gameId: detectGameId(),
        color: detectColor(),
        hasPanel: Boolean(ui),
        path: location.pathname,
      });
      return false;
    }
    if (message?.type === "open-panel") {
      const id = detectGameId();
      if (!id) {
        sendResponse({ ok: false, reason: "not_a_game" });
        return false;
      }
      dismissedId = null;
      if (ui) {
        runAnalysis();
      } else {
        init(id).then(() => {
          if (ui) runAnalysis();
        });
      }
      sendResponse({ ok: true });
      return false;
    }
    return false;
  });
})();
