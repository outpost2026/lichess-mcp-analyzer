// Options page: stores the bridge token and defaults in chrome.storage.local.

const DEFAULTS = {
  bridgePort: 8765,
  bridgeToken: "",
  defaultColor: "auto",
  defaultLlm: false,
  autoAnalyze: false,
  defaultDepth: 14,
  jsonDir: LcbDownloads.DEFAULT_DIR,
  mdDir: LcbDownloads.DEFAULT_DIR,
};

const $ = (id) => document.getElementById(id);

function setStatus(text, kind) {
  const el = $("status");
  el.textContent = text;
  el.className = kind || "";
}

async function load() {
  const stored = await chrome.storage.local.get(DEFAULTS);
  $("token").value = stored.bridgeToken;
  $("port").value = stored.bridgePort;
  $("color").value = stored.defaultColor;
  $("llm").checked = Boolean(stored.defaultLlm);
  $("auto").checked = Boolean(stored.autoAnalyze);
  $("depth").value = String(stored.defaultDepth || 14);
  $("json-dir").value = LcbDownloads.normalizeDir(stored.jsonDir);
  $("md-dir").value = LcbDownloads.normalizeDir(stored.mdDir);
}

async function save() {
  const token = $("token").value.trim();
  const port = Number($("port").value);
  if (!Number.isInteger(port) || port < 1024 || port > 65535) {
    setStatus("Port musí být celé číslo 1024–65535.", "error");
    return;
  }
  const jsonDir = LcbDownloads.cleanDir($("json-dir").value);
  if (jsonDir === null) {
    setStatus(
      "Složka pro JSON reporty musí být relativní cesta ve Stahování (bez .., absolutních cest a znaků <>:\"|?*).",
      "error"
    );
    return;
  }
  const mdDir = LcbDownloads.cleanDir($("md-dir").value);
  if (mdDir === null) {
    setStatus(
      "Složka pro MD reporty musí být relativní cesta ve Stahování (bez .., absolutních cest a znaků <>:\"|?*).",
      "error"
    );
    return;
  }
  await chrome.storage.local.set({
    bridgeToken: token,
    bridgePort: port,
    defaultColor: $("color").value,
    defaultLlm: $("llm").checked,
    autoAnalyze: $("auto").checked,
    defaultDepth: Number($("depth").value),
    jsonDir: jsonDir || LcbDownloads.DEFAULT_DIR,
    mdDir: mdDir || LcbDownloads.DEFAULT_DIR,
  });
  setStatus("Uloženo.", "ok");
}

async function test() {
  setStatus("Zkouším připojení…");
  const response = await chrome.runtime.sendMessage({ type: "health" });
  if (!response?.ok) {
    setStatus("Bridge neodpovídá: " + (response?.error || "neznámá chyba"), "error");
    return;
  }
  const { version, busy, queue } = response.data;
  setStatus(`Bridge ${version} běží. ${busy ? "Analýza probíhá" : "Volný"}, fronta ${queue}.`, "ok");
}

$("save").addEventListener("click", save);
$("test").addEventListener("click", test);
load();
