// Service worker: the only place that knows the bridge token.
// It never touches the DOM; the content script never touches the network.

const DEFAULTS = {
  bridgePort: 8765,
  bridgeToken: "",
  defaultColor: "auto",
  defaultLlm: false,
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
    throw new Error(data.error || `HTTP ${response.status}`);
  }
  return data;
}

async function ensureDownload(file) {
  const key = `downloaded:${file}`;
  const seen = await chrome.storage.local.get(key);
  if (seen[key]) {
    return false;
  }
  const { bridgeToken, bridgePort } = await settings();
  const url =
    `${baseUrl(bridgePort)}/files/${encodeURIComponent(file)}` +
    `?token=${encodeURIComponent(bridgeToken)}`;
  // Mark only after the download was accepted; a failed call must be retryable.
  await chrome.downloads.download({
    url,
    filename: `chess/${file}`,
    conflictAction: "uniquify",
    saveAs: false,
  });
  await chrome.storage.local.set({ [key]: true });
  return true;
}

// One row per analysed game, derived from the card. `side` is the colour the
// user played; for `both` the report does not say, so it stays null and the
// W/L/D counter skips the game instead of guessing.
async function recordGame(file, cards) {
  if (!file || !cards) return;
  const { games = [] } = await chrome.storage.local.get({ games: [] });
  if (games.some((game) => game.file === file)) return;
  const entries = Object.entries(cards).filter(([, card]) => card && card.game_id);
  if (!entries.length) return;
  const sides = entries.map(([color]) => color);
  const results = [...new Set(entries.map(([, card]) => card.result).filter(Boolean))];
  const only = entries.length === 1 ? entries[0][1] : null;
  games.unshift({
    file,
    id: entries[0][1].game_id,
    sides,
    side: only ? sides[0] : null,
    result: results.length === 1 ? results[0] : null,
    acpl: only ? only.acpl : null,
    accuracy: only ? only.accuracy : null,
    opening: entries[0][1].opening || null,
    tc: entries[0][1].tc || null,
    ts: Date.now(),
  });
  await chrome.storage.local.set({ games: games.slice(0, 200) });
}

async function timeline({ gameId, refresh }) {
  if (!/^[A-Za-z0-9]{8}$/.test(gameId || "")) {
    throw new Error("Neplatné ID hry.");
  }
  return api(`/games/${gameId}/timeline${refresh ? "?refresh=1" : ""}`);
}

async function openReport({ gameId }) {
  const url = chrome.runtime.getURL(
    `report.html?game=${encodeURIComponent(gameId || "")}`
  );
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

async function analyze({ gameId, color, llm }) {
  const payload = { game_id: gameId, color: color || "white", llm: Boolean(llm) };
  const created = await api("/jobs", { method: "POST", body: JSON.stringify(payload) });
  if (created.dedup) {
    const file = created.result?.file || created.dedup;
    await ensureDownload(file);
    await recordGame(file, created.result?.card);
    return { state: "done", file, dedup: true, card: created.result?.card || null };
  }
  await trackAdd({ jobId: created.job_id, gameId, color, llm, started: Date.now() });
  return { state: created.state, jobId: created.job_id };
}

async function status({ jobId }) {
  const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
  if (job.state === "done") {
    if (job.result?.file) {
      job.downloaded = await ensureDownload(job.result.file);
      await recordGame(job.result.file, job.result.card);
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

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const handlers = {
    health: () => api("/health"),
    analyze: () => analyze(message),
    status: () => status(message),
    jobs: () => jobs(),
    games: () => games(),
    timeline: () => timeline(message),
    openReport: () => openReport(message),
    settings: async () => {
      const { bridgePort, bridgeToken, defaultColor, defaultLlm } = await settings();
      return { bridgePort, hasToken: Boolean(bridgeToken), defaultColor, defaultLlm };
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

