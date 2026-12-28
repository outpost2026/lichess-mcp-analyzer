// Service worker: the only place that knows the bridge token.
// It never touches the DOM; the content script never touches the network.
importScripts("downloads.js");

const DEFAULTS = {
  bridgePort: 8765,
  bridgeToken: "",
  defaultColor: "auto",
  defaultLlm: false,
  autoAnalyze: false,
  defaultDepth: 14,
  narrativeDepth: "compact",
  jsonDir: LcbDownloads.DEFAULT_DIR,
  mdDir: LcbDownloads.DEFAULT_DIR,
};

async function settings() {
  return chrome.storage.local.get(DEFAULTS);
}

function baseUrl(port) {
  return `http://127.0.0.1:${port}`;
}

async function api(path, init = {}) {
  const { bridgeToken, bridgePort } = await settings();
  if (!bridgeToken) {
    throw new Error("Chybí token. Otevři nastavení rozšíření.");
  }
  let response;
  try {
    response = await fetch(baseUrl(bridgePort) + path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        "X-Bridge-Token": bridgeToken,
        ...(init.headers || {}),
      },
    });
  } catch (error) {
    throw new Error("Bridge neběží na " + baseUrl(bridgePort));
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const base = data.error || `HTTP ${response.status}`;
    throw new Error(data.detail ? `${base}: ${data.detail}` : base);
  }
  return data;
}

async function ensureDownload(file) {
  const { bridgePort, jsonDir } = await settings();
  const filename = LcbDownloads.joinPath(jsonDir, file);
  // Default folder keeps the legacy key, so already downloaded reports stay deduped.
  const key =
    filename === `${LcbDownloads.DEFAULT_DIR}/${file}`
      ? `downloaded:${file}`
      : `downloaded:${filename}`;
  const seen = await chrome.storage.local.get(key);
  if (seen[key]) {
    return false;
  }
  const ticket = await api("/files/ticket", {
    method: "POST",
    body: JSON.stringify({ file }),
  });
  const url =
    `${baseUrl(bridgePort)}/files/${encodeURIComponent(file)}` +
    `?ticket=${encodeURIComponent(ticket.ticket)}`;
  // Mark only after the download was accepted; a failed call must be retryable.
  await chrome.downloads.download({
    url,
    filename,
    conflictAction: "uniquify",
    saveAs: false,
  });
  await chrome.storage.local.set({ [key]: true });
  return true;
}

// One row per analysed game, derived from the card. `side` is the colour the
// user played; for `both` the report does not say, so it stays null and the
// W/L/D counter skips the game instead of guessing.
async function recordGame(file, cards, side) {
  if (!file || !cards) return;
  const { games = [] } = await chrome.storage.local.get({ games: [] });
  if (games.some((game) => game.file === file)) return;
  const entries = Object.entries(cards).filter(([, card]) => card && card.game_id);
  if (!entries.length) return;
  const id = entries[0][1].game_id;
  const sides = entries.map(([color]) => color);
  const results = [...new Set(entries.map(([, card]) => card.result).filter(Boolean))];
  const only = entries.length === 1 ? entries[0][1] : null;
  const known = ["white", "black"].includes(side) ? side : only ? sides[0] : null;
  // One game = one row: an "only white" run followed by "both" must not be
  // counted twice in the cumulative W/L/D tally.
  const index = games.findIndex((game) => game.id === id);
  const existing = index >= 0 ? games[index] : null;
  const byColor = { ...(existing?.flags_by_color || {}) };
  for (const [color, card] of entries) {
    byColor[color] = { flags: card.flags || {}, impacts: card.impact_counts || {} };
  }
  const merged = {
    file,
    id,
    sides: [...new Set([...(existing?.sides || []), ...sides])],
    side: known || existing?.side || null,
    result: results.length === 1 ? results[0] : existing?.result || null,
    acpl: only ? only.acpl : existing?.acpl ?? null,
    accuracy: only ? only.accuracy : existing?.accuracy ?? null,
    quality_share: only ? only.quality_share : existing?.quality_share ?? null,
    warning: only ? only.warning || null : existing?.warning || null,
    opening: entries[0][1].opening || existing?.opening || null,
    tc: entries[0][1].tc || existing?.tc || null,
    speed: entries[0][1].speed || existing?.speed || null,
    engine_policy: entries[0][1].engine_policy || existing?.engine_policy || null,
    detector: entries[0][1].detector_version || existing?.detector || null,
    depth: entries[0][1].depth ?? existing?.depth ?? null,
    hash_mb: entries[0][1].hash_mb ?? existing?.hash_mb ?? null,
    threads: entries[0][1].threads ?? existing?.threads ?? null,
    engine_timeouts:
      entries[0][1].engine_timeouts ?? existing?.engine_timeouts ?? null,
    evaluation_errors:
      entries[0][1].evaluation_errors ?? existing?.evaluation_errors ?? null,
    mate_flags: entries[0][1].mate_flags ?? existing?.mate_flags ?? 0,
    mate_plies: entries[0][1].mate_plies || existing?.mate_plies || [],
    acc_method: entries[0][1].acc_method || existing?.acc_method || null,
    eco: entries[0][1].eco || existing?.eco || null,
    phases_full: entries[0][1].phases_full || existing?.phases_full || null,
    flags_by_color: byColor,
    ts: existing?.ts || Date.now(),
  };
  if (existing) games[index] = merged;
  else games.unshift(merged);
  await chrome.storage.local.set({ games: games.slice(0, 200) });
}

async function timeline({ gameId, refresh, depth }) {
  if (!/^[A-Za-z0-9]{8}$/.test(gameId || "")) {
    throw new Error("Neplatné ID hry.");
  }
  const query = [];
  if (refresh) query.push("refresh=1");
  const chosen = Number(depth);
  if (DEPTH_CHOICES.includes(chosen)) query.push(`depth=${chosen}`);
  return api(`/games/${gameId}/timeline${query.length ? "?" + query.join("&") : ""}`);
}

// Human-feedback notes (S-layer capture): the bridge owns storage and attaches
// the engine snapshot from the report; the service worker only forwards.
async function notesGet({ gameId }) {
  if (!/^[A-Za-z0-9]{8}$/.test(gameId || "")) {
    throw new Error("Neplatné ID hry.");
  }
  return api(`/games/${encodeURIComponent(gameId)}/notes`);
}

async function clocksGet({ gameId }) {
  if (!/^[A-Za-z0-9]{8}$/.test(gameId || "")) {
    throw new Error("Neplatné ID hry.");
  }
  return api(`/games/${encodeURIComponent(gameId)}/clocks`);
}

async function notesSave({ gameId, note, color, depth }) {
  if (!/^[A-Za-z0-9]{8}$/.test(gameId || "")) {
    throw new Error("Neplatné ID hry.");
  }
  const query = [];
  if (color === "white" || color === "black") query.push(`color=${color}`);
  const chosen = Number(depth);
  if (DEPTH_CHOICES.includes(chosen)) query.push(`depth=${chosen}`);
  return api(`/games/${encodeURIComponent(gameId)}/notes${query.length ? "?" + query.join("&") : ""}`, {
    method: "POST",
    body: JSON.stringify(note || {}),
  });
}

async function openReport({ gameId, pov }) {
  const side = ["white", "black"].includes(pov) ? pov : "";
  const query = new URLSearchParams({ game: gameId || "" });
  if (side) query.set("pov", side);
  const url = chrome.runtime.getURL(`report.html?${query.toString()}`);
  await chrome.tabs.create({ url });
}

// Active jobs survive popup closes; the page panel and the popup both poll.
// The bridge stays the source of truth, the storage only mirrors what to watch.
async function trackAdd(entry) {
  const { activeJobs = {} } = await chrome.storage.local.get({ activeJobs: {} });
  activeJobs[entry.jobId] = entry;
  await chrome.storage.local.set({ activeJobs });
}

async function trackRemove(jobId) {
  const { activeJobs = {} } = await chrome.storage.local.get({ activeJobs: {} });
  if (activeJobs[jobId]) {
    delete activeJobs[jobId];
    await chrome.storage.local.set({ activeJobs });
  }
}

const DEPTH_CHOICES = [8, 10, 12, 14, 16, 18, 20];

async function analyze({ gameId, color, llm, side, depth, force }) {
  const chosen = DEPTH_CHOICES.includes(Number(depth)) ? Number(depth) : 14;
  const payload = {
    game_id: gameId,
    color: color || "white",
    llm: Boolean(llm),
    depth: chosen,
  };
  if (force) payload.force = true;
  const seen = ["white", "black"].includes(side) ? side : null;
  const created = await api("/jobs", { method: "POST", body: JSON.stringify(payload) });
  if (created.dedup) {
    const file = created.result?.file || created.dedup;
    await ensureDownload(file);
    await recordGame(file, created.result?.card, seen);
    return { state: "done", file, dedup: true, card: created.result?.card || null };
  }
  await trackAdd({ jobId: created.job_id, gameId, color, llm, side: seen, started: Date.now() });
  return { state: created.state, jobId: created.job_id };
}

async function status({ jobId }) {
  const { activeJobs = {} } = await chrome.storage.local.get({ activeJobs: {} });
  const side = activeJobs[jobId]?.side || null;
  const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
  if (job.state === "done") {
    if (job.result?.file) {
      job.downloaded = await ensureDownload(job.result.file);
      await recordGame(job.result.file, job.result.card, side);
    }
    await trackRemove(jobId);
  } else if (job.state === "error") {
    await trackRemove(jobId);
  }
  return job;
}

async function games() {
  const { games: rows = [] } = await chrome.storage.local.get({ games: [] });
  return rows;
}

async function jobs() {
  const { activeJobs = {} } = await chrome.storage.local.get({ activeJobs: {} });
  return Object.values(activeJobs).sort((a, b) => a.started - b.started);
}

async function narrativeJob(message) {
  if (!/^[A-Za-z0-9]{8}$/.test(message.gameId || "")) {
    throw new Error("Neplatné ID hry.");
  }
  const chosenDepth = Number(message.depth);
  const payload = {
    kind: "narrative",
    game_id: message.gameId,
    color: message.color === "black" ? "black" : "white",
    depth: DEPTH_CHOICES.includes(chosenDepth) ? chosenDepth : 14,
    force: Boolean(message.refresh),
  };
  if (message.narrativeDepth) payload.narrative_depth = String(message.narrativeDepth);
  if (message.profile) payload.profile = String(message.profile);
  if (message.editorProfile !== undefined) {
    payload.editor_profile = String(message.editorProfile);
  }
  payload.include_history = message.includeHistory !== false;
  const created = await api("/jobs", { method: "POST", body: JSON.stringify(payload) });
  if (created.state === "done" && created.result) return created.result;
  const jobId = created.job_id;
  const deadline = Date.now() + 240000;
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
    if (job.state === "done") return job.result;
    if (job.state === "error") {
      throw new Error(job.error?.message || "Generování rozboru selhalo.");
    }
  }
  throw new Error("Generování rozboru překročilo 240 s.");
}

async function positionDeepDive(message) {
  const created = await api("/jobs", {
    method: "POST",
    body: JSON.stringify({
      kind: "position",
      fen: String(message.fen || ""),
      depth: Number(message.depth) || 20,
      multipv: Number(message.multipv) || 3,
    }),
  });
  if (created.state === "done" && created.result) return created.result;
  const jobId = created.job_id;
  if (!jobId) throw new Error("bridge nevrátil ID jobu pozice");
  const deadline = Date.now() + 240000;
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
    if (job.state === "done") return job.result;
    if (job.state === "error") {
      throw new Error(job.error?.message || "analýza pozice selhala");
    }
  }
  throw new Error("analýza pozice překročila 240 s");
}

async function deepRecommendation(message) {
  const params = new URLSearchParams();
  if (message.color) params.set("color", String(message.color));
  const chosen = Number(message.depth);
  if (DEPTH_CHOICES.includes(chosen)) params.set("depth", String(chosen));
  params.set("include_history", message.includeHistory === false ? "0" : "1");
  return api(
    `/games/${encodeURIComponent(message.gameId || "")}/deep-recommendation?${params.toString()}`
  );
}

async function narrative(message) {
  const chosen = Number(message.depth);
  const stored = await settings();
  const narrativeDepth =
    message.narrativeDepth !== undefined
      ? String(message.narrativeDepth)
      : stored.narrativeDepth;
  const wantsGeneration = Boolean(message.generate || message.refresh);
  if (wantsGeneration) {
    // Both compact and deep generation run as async /jobs tasks: compact can
    // take 30-80 s with a validation retry and must not hit the MV3 fetch limit.
    return narrativeJob({ ...message, narrativeDepth });
  }
  const params = new URLSearchParams();
  if (message.color) params.set("color", String(message.color));
  if (DEPTH_CHOICES.includes(chosen)) params.set("depth", String(chosen));
  if (message.generate) params.set("generate", "1");
  if (message.refresh) params.set("refresh", "1");
  if (message.narrativeDepth) params.set("narrative_depth", String(message.narrativeDepth));
  if (message.profile) params.set("profile", String(message.profile));
  if (message.editorProfile !== undefined) {
    params.set("editor_profile", String(message.editorProfile));
  }
  params.set("include_history", message.includeHistory === false ? "0" : "1");
  return api(
    `/games/${encodeURIComponent(message.gameId || "")}/narrative?${params.toString()}`
  );
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const handlers = {
    health: () => api("/health"),
    analyze: () => analyze(message),
    status: () => status(message),
    jobs: () => jobs(),
    games: () => games(),
    timeline: () => timeline(message),
    clocksGet: () => clocksGet(message),
    notesGet: () => notesGet(message),
    notesSave: () => notesSave(message),
    narrative: () => narrative(message),
    deepRecommendation: () => deepRecommendation(message),
    positionDeepDive: () => positionDeepDive(message),
    llmStatus: () => api("/llm/status"),
    llmConfig: () =>
      api("/llm/config", { method: "POST", body: JSON.stringify(message.config || {}) }),
    analyticsOpenings: () =>
      api(
        "/analytics/openings?" +
          [
            message.speed ? `speed=${encodeURIComponent(message.speed)}` : "",
            message.limit ? `limit=${encodeURIComponent(message.limit)}` : "",
          ]
            .filter(Boolean)
            .join("&")
      ),
    openReport: () => openReport(message),
    settings: async () => {
      const stored = await settings();
      return {
        bridgePort: stored.bridgePort,
        hasToken: Boolean(stored.bridgeToken),
        defaultColor: stored.defaultColor,
        defaultLlm: stored.defaultLlm,
        autoAnalyze: stored.autoAnalyze,
        defaultDepth: stored.defaultDepth,
        narrativeDepth: stored.narrativeDepth,
      };
    },
  };
  const handler = handlers[message?.type];
  if (!handler) {
    return false;
  }
  handler()
    .then((data) => sendResponse({ ok: true, data }))
    .catch((error) => sendResponse({ ok: false, error: String(error.message || error) }));
  return true;
});

