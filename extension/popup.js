// Popup: reads the game ID from the active tab, injects the content script
// into tabs that were open before the extension was loaded, and starts one
// analysis. It also shows the last card, the W/L/D tally and a link to the
// game curve.

const $ = (id) => document.getElementById(id);

let state = {
  tabId: null,
  gameId: null,
  side: null,
  detected: null,
  jobId: null,
  polling: false,
};

function setStatus(text, kind) {
  const el = $("status");
  const nextKind = kind || "";
  const dataKind = nextKind === "ok" ? "done" : nextKind || "idle";
  if (el.textContent !== text) el.textContent = text;
  if (el.className !== nextKind) el.className = nextKind;
  if (el.dataset.kind !== dataKind) el.dataset.kind = dataKind;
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
  $("curve").disabled = !gameId;
  if (!gameId) $("card").textContent = "";
}

function showCard(cards) {
  const slot = $("card");
  state.lastCards = cards || null;
  const selected = $("color").value;
  const preferred = ["white", "black"].includes(selected) ? selected : null;
  $("metrics").textContent =
    window.LcbCard.line(cards, preferred) || "ACPL – · přesnost –";
  $("metrics").hidden = Boolean(cards);
  if (!cards) {
    slot.textContent = "";
    return;
  }
  state.side = preferred;
  window.LcbCard.renderList(slot, cards, preferred);
}

function tally(rows) {
  const out = { total: rows.length, known: 0, win: 0, loss: 0, draw: 0 };
  for (const row of rows) {
    if (!row.side || !row.result) continue;
    out.known += 1;
    if (row.result === "1/2-1/2" || row.result === "½-½") out.draw += 1;
    else if ((row.side === "white") === (row.result === "1-0")) out.win += 1;
    else out.loss += 1;
  }
  return out;
}

async function renderStats() {
  const response = await chrome.runtime.sendMessage({ type: "games" });
  if (!response?.ok) return;
  const { cumulativeStart = null } = await chrome.storage.local.get({
    cumulativeStart: null,
  });
  let rows = response.data || [];
  if (cumulativeStart) {
    rows = rows.filter((row) => (row.ts || 0) >= cumulativeStart);
  }
  const t = tally(rows);
  const el = $("stats");
  el.textContent = "";
  if (!t.total) {
    el.textContent = "zatím žádná analyzovaná hra";
    return;
  }
  el.append("kumulativně ");
  const total = document.createElement("b");
  total.textContent = String(t.total);
  el.append(total);
  if (t.known) {
    el.append(" · ");
    const record = document.createElement("b");
    record.textContent = `${t.win}–${t.loss}–${t.draw}`;
    el.append(record, " (V–P–R)");
    if (t.total > t.known) {
      el.append(` · ${t.total - t.known}× bez známé strany`);
    }
  } else {
    el.append(" · strana neznámá (analýza obou barev)");
  }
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
  await chrome.scripting.insertCSS({ target: { tabId }, files: ["tokens.css", "panel.css", "card.css"] });
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["card.js", "content.js"],
  });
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
  state.detected = answer.color || null;
  setGame(answer.gameId);
  if (!answer.gameId) {
    setStatus("Panel se ukáže jen na adrese lichess.org/<id>.", "");
    return;
  }
  if (answer.hasPanel) {
    setStatus("Panel je na stránce — vpravo dole.", "");
  } else {
    setStatus("Panel se zobrazí po obnovení stránky (F5).", "");
  }

  const settings = await chrome.runtime.sendMessage({ type: "settings" });
  if (settings?.ok) {
    const { hasToken, defaultLlm, defaultColor, autoAnalyze, defaultDepth } =
      settings.data;
    $("llm").checked = Boolean(defaultLlm);
    $("auto").checked = Boolean(autoAnalyze);
    $("depth").value = String(defaultDepth || 14);
    const preferred =
      defaultColor === "auto" ? answer.color || "both" : defaultColor;
    if (["white", "black", "both"].includes(preferred)) {
      $("color").value = preferred;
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
  $("card").setAttribute("aria-busy", "true");
  let finished = false;
  let lastState = "";
  try {
    for (let i = 0; i < 900; i += 1) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      const response = await chrome.runtime.sendMessage({ type: "status", jobId });
      if (!response?.ok) {
        setStatus("Chyba: " + (response?.error || "bez odpovědi"), "error");
        $("status").title = "";
        break;
      }
      const job = response.data;
      if (job.state === "running") {
        if (lastState !== "running") {
          setStatus("Export běží…", "running");
          lastState = "running";
        }
        $("status").title = `Běží ${i + 1} s`;
      } else if (job.state === "queued" || job.state === "pending") {
        if (lastState !== "queued") {
          setStatus("Ve frontě — čeká na volný engine.", "queued");
          lastState = "queued";
        }
        $("status").title = `Ve frontě ${i + 1} s`;
      } else if (job.state === "done") {
        showCard(job.result?.card);
        setStatus(
          "Hotovo: " + job.result.file,
          "ok"
        );
        $("status").title = `Soubor: ${job.result.file}`;
        lastState = "done";
        finished = true;
        break;
      } else if (job.state === "error") {
        setStatus("Chyba: " + (job.error?.message || "nezjištěno"), "error");
        $("status").title = "";
        lastState = "error";
        finished = true;
        break;
      } else if (lastState !== "waiting") {
        setStatus("Čekám na odpověď bridge…", "running");
        lastState = "waiting";
      }
    }
    if (!finished) {
      setStatus("Export trvá déle než 15 min. Zkus tlačítko znovu.", "error");
      $("status").title = "";
    }
  } finally {
    state.polling = false;
    state.jobId = null;
    $("card").removeAttribute("aria-busy");
    $("run").disabled = !state.gameId;
    renderStats();
  }
}

async function resume() {
  const response = await chrome.runtime.sendMessage({ type: "jobs" });
  if (!response?.ok) return;
  const jobs = response.data || [];
  if (!jobs.length) return;
  const job = jobs[jobs.length - 1];
  if (state.gameId && job.gameId && job.gameId !== state.gameId) return;
  state.jobId = job.jobId;
  if (!state.gameId && job.gameId) {
    state.gameId = job.gameId;
    setGame(job.gameId);
  }
  $("run").disabled = true;
  setStatus("Navazuji na běžící analýzu…", "");
  await poll(job.jobId);
}

async function run() {
  if (!state.gameId) return;
  $("run").disabled = true;
  $("card").setAttribute("aria-busy", "true");
  setStatus("Spouštím…", "running");
  $("status").title = "";

  const response = await chrome.runtime.sendMessage({
    type: "analyze",
    gameId: state.gameId,
    color: $("color").value,
    llm: $("llm").checked,
    side: state.detected,
    depth: Number($("depth").value),
  });
  if (!response?.ok) {
    setStatus("Chyba: " + (response?.error || "bez odpovědi"), "error");
    $("card").removeAttribute("aria-busy");
    $("run").disabled = false;
    return;
  }
  if (response.data.state === "done") {
    showCard(response.data.card);
    setStatus(
      "Hotovo (už exportováno): " + response.data.file,
      "ok"
    );
    $("status").title = `Soubor: ${response.data.file}`;
    $("card").removeAttribute("aria-busy");
    $("run").disabled = false;
    renderStats();
    return;
  }
  state.jobId = response.data.jobId;
  await poll(state.jobId);
}

$("auto").addEventListener("change", async (event) => {
  await chrome.storage.local.set({ autoAnalyze: event.target.checked });
});

$("color").addEventListener("change", () => {
  const chosen = $("color").value;
  state.side = ["white", "black"].includes(chosen) ? chosen : null;
  if (state.lastCards) showCard(state.lastCards);
});

$("run").addEventListener("click", run);
$("curve").addEventListener("click", () => {
  if (!state.gameId) return;
  const select = $("color").value;
  const pov =
    state.detected || (["white", "black"].includes(select) ? select : null);
  chrome.runtime.sendMessage({ type: "openReport", gameId: state.gameId, pov });
});
$("options").addEventListener("click", () => chrome.runtime.openOptionsPage());
start().then(renderStats).then(resume);
