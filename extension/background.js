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

async function analyze({ gameId, color, llm }) {
  const payload = { game_id: gameId, color: color || "white", llm: Boolean(llm) };
  const created = await api("/jobs", { method: "POST", body: JSON.stringify(payload) });
  if (created.dedup) {
    const file = created.result?.file || created.dedup;
    await ensureDownload(file);
    return { state: "done", file, dedup: true };
  }
  return { state: created.state, jobId: created.job_id };
}

async function status({ jobId }) {
  const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
  if (job.state === "done" && job.result?.file) {
    job.downloaded = await ensureDownload(job.result.file);
  }
  return job;
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const handlers = {
    health: () => api("/health"),
    analyze: () => analyze(message),
    status: () => status(message),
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

chrome.action.onClicked.addListener(() => {
  chrome.runtime.openOptionsPage();
});
