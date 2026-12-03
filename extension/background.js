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
  await chrome.storage.local.set({ [key]: true });
  const { bridgeToken, bridgePort } = await settings();
  const url =
    `${baseUrl(bridgePort)}/files/${encodeURIComponent(file)}` +
    `?token=${encodeURIComponent(bridgeToken)}`;
  await chrome.downloads.download({
    url,
    filename: `chess/${file}`,
    conflictAction: "uniquify",
    saveAs: false,
  });
  return true;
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
    return { state: "done", file, dedup: true };
  }
  await trackAdd({ jobId: created.job_id, gameId, color, llm, started: Date.now() });
  return { state: created.state, jobId: created.job_id };
}

async function status({ jobId }) {
  const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
  if (job.state === "done") {
    if (job.result?.file) {
      job.downloaded = await ensureDownload(job.result.file);
    }
    await trackRemove(jobId);
  } else if (job.state === "error") {
    await trackRemove(jobId);
  }
  return job;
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

