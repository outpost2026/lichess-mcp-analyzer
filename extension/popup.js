// Popup: reads the game ID from the active tab, injects the content script
// into tabs that were open before the extension was loaded, and starts one
// analysis. The page panel keeps showing progress too.

const $ = (id) => document.getElementById(id);

let state = { tabId: null, gameId: null, jobId: null, polling: false };

function setStatus(text, kind) {
  const el = $("status");
  el.textContent = text;
  el.className = kind || "";
}

function setGame(gameId) {
  const el = $("game");
  if (gameId) {
    el.textContent = gameId;
    el.className = "";
  } else {
    el.textContent = "tato stránka není hra";
    el.className = "empty";
  }
  $("run").disabled = !gameId;
}

async function activeTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab || null;
}

function ping(tabId) {
  return new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, { type: "ping" }, (response) => {
      resolve(chrome.runtime.lastError ? null : response || null);
    });
  });
}

async function inject(tabId) {
  await chrome.scripting.insertCSS({ target: { tabId }, files: ["panel.css"] });
  await chrome.scripting.executeScript({ target: { tabId }, files: ["content.js"] });
}

// A tab opened before "Load unpacked" has no content script until it reloads.
// Injecting on demand is friendlier than telling the user to press F5.
async function ensureContent(tab) {
  let answer = await ping(tab.id);
  if (answer) return answer;
  if (!/^https:\/\/(www\.)?lichess\.org\//.test(tab.url || "")) return null;
  try {
    await inject(tab.id);
  } catch (error) {
    return { error: String(error.message || error) };
  }
  return await ping(tab.id);
}

async function start() {
  const tab = await activeTab();
  if (!tab?.id) {
    setStatus("Není aktivní tab.", "error");
    return;
  }
  state.tabId = tab.id;

  const answer = await ensureContent(tab);
  if (answer?.error) {
    setStatus(
      "Obsah stránky nejde načíst: " + answer.error + " — zkus tab obnovit (F5).",
      "error"
    );
    return;
  }
  if (!answer) {
    setGame(null);
    setStatus("Otevři hru na lichess.org a klikni znovu.", "");
    return;
  }

  state.gameId = answer.gameId;
  setGame(answer.gameId);
  if (!answer.gameId) {
    setStatus("Panel se ukáže jen na adrese lichess.org/<id>.", "");
    return;
  }
  if (!answer.hasPanel) {
    setStatus("Panel je na stránce — vpravo dole.", "");
  } else {
    setStatus("Připraveno.", "");
  }

  const settings = await chrome.runtime.sendMessage({ type: "settings" });
  if (settings?.ok) {
    const { hasToken, defaultLlm, defaultColor } = settings.data;
    $("llm").checked = Boolean(defaultLlm);
    if (["white", "black", "both"].includes(defaultColor)) {
      $("color").value = defaultColor;
    }
    if (!hasToken) {
      setStatus("Token není uložený — otevři Nastavení.", "error");
      $("run").disabled = true;
    }
  }
}

async function poll(jobId) {
  if (state.polling) return;
  state.polling = true;
  for (let i = 0; i < 900; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    const response = await chrome.runtime.sendMessage({ type: "status", jobId });
    if (!response?.ok) {
      setStatus("Chyba: " + (response?.error || "bez odpovědi"), "error");
      break;
    }
    const job = response.data;
    if (job.state === "running") {
      setStatus("Analýza běží…", "");
    } else if (job.state === "done") {
      setStatus("Hotovo: " + job.result.file, "ok");
      break;
    } else if (job.state === "error") {
      setStatus("Chyba: " + (job.error?.message || "nezjištěno"), "error");
      break;
    }
  }
  state.polling = false;
  state.jobId = null;
  $("run").disabled = !state.gameId;
}

async function resume() {
  const response = await chrome.runtime.sendMessage({ type: "jobs" });
  if (!response?.ok) return;
  const jobs = response.data || [];
  if (!jobs.length) return;
  const job = jobs[jobs.length - 1];
  state.jobId = job.jobId;
  state.gameId = job.gameId;
  setGame(job.gameId);
  $("run").disabled = true;
  setStatus("Navazuji na běžící analýzu…", "");
  await poll(job.jobId);
}

async function run() {
  if (!state.gameId) return;
  $("run").disabled = true;
  setStatus("Spouštím…", "");

  const response = await chrome.runtime.sendMessage({
    type: "analyze",
    gameId: state.gameId,
    color: $("color").value,
    llm: $("llm").checked,
  });
  if (!response?.ok) {
    setStatus("Chyba: " + (response?.error || "bez odpovědi"), "error");
    $("run").disabled = false;
    return;
  }
  if (response.data.state === "done") {
    setStatus("Hotovo (už analyzováno): " + response.data.file, "ok");
    $("run").disabled = false;
    return;
  }
  state.jobId = response.data.jobId;
  await poll(state.jobId);
}

$("run").addEventListener("click", run);
$("options").addEventListener("click", () => chrome.runtime.openOptionsPage());
start().then(resume);
