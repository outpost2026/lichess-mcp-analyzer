// Options page: bridge basics in chrome.storage.local; LLM profile and provider
// keys live on the local bridge and are never stored in the browser profile.

const DEFAULTS = {
  bridgePort: 8765,
  bridgeToken: "",
  defaultColor: "auto",
  defaultLlm: false,
  autoAnalyze: false,
  defaultDepth: 14,
  animSpeed: "normal",
  narrativeDepth: "compact",
  jsonDir: LcbDownloads.DEFAULT_DIR,
  mdDir: LcbDownloads.DEFAULT_DIR,
};

const $ = (id) => document.getElementById(id);

function setStatus(text, kind) {
  const el = $("status");
  const nextKind = kind || "";
  if (el.textContent !== text) el.textContent = text;
  el.className = nextKind;
  el.dataset.kind = nextKind === "ok" ? "done" : nextKind || "idle";
}

function markInvalid(id, message) {
  setStatus(message, "error");
  const el = $(id);
  if (!el) return;
  el.setAttribute("aria-invalid", "true");
  el.focus();
}

function clearInvalid(id) {
  const el = $(id);
  if (el) el.removeAttribute("aria-invalid");
}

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

function option(value, label) {
  const item = document.createElement("option");
  item.value = value;
  item.textContent = label;
  return item;
}

function toggleCustom() {
  $("llm-custom-row").hidden = $("llm-profile").value !== "custom";
}

async function refreshLlm() {
  const response = await send({ type: "llmStatus" });
  if (!response?.ok) {
    $("llm-status").textContent =
      "LLM nastavení bridge zatím nelze načíst (nejdřív ulož token a ověř připojení): " +
      (response?.error || "bez odpovědi");
    return null;
  }
  const data = response.data || {};
  const profiles = data.profiles || [];
  const providers = data.providers || [];
  const selected = data.selected || {};

  const profile = $("llm-profile");
  profile.textContent = "";
  for (const item of profiles) {
    profile.append(
      option(item.id, `${item.label}${item.available ? "" : " (klíč není nastaven)"}`)
    );
  }
  profile.value = selected.profile || "default";
  if (!profile.value) profile.value = "default";

  const editor = $("llm-editor-profile");
  editor.textContent = "";
  editor.append(option("", "Stejný jako draft"));
  for (const item of profiles) {
    if (item.id === "custom") continue;
    editor.append(option(item.id, item.label));
  }
  editor.value = selected.editor_profile || "";

  const customProvider = $("llm-custom-provider");
  const keyProvider = $("llm-key-provider");
  const previousKeyProvider = keyProvider.value;
  customProvider.textContent = "";
  keyProvider.textContent = "";
  for (const item of providers) {
    customProvider.append(option(item.provider, item.provider));
    keyProvider.append(
      option(
        item.provider,
        `${item.provider} (${item.key_set ? "klíč " + (item.source === "env" ? "env" : "uložen") : "bez klíče"})`
      )
    );
  }
  customProvider.value = selected.provider || providers[0]?.provider || "";
  const preferredKey =
    previousKeyProvider || selected.provider || providers[0]?.provider || "";
  keyProvider.value = providers.some((p) => p.provider === preferredKey)
    ? preferredKey
    : providers[0]?.provider || "";
  $("llm-custom-model").value = selected.model || "";
  $("narrative-depth").value = selected.depth || "compact";
  toggleCustom();

  $("llm-status").textContent =
    "Klíče: " +
    (providers
      .map((p) => `${p.provider} ${p.key_set ? "OK" : "chybí"}`)
      .join("; ") || "žádný provider");
  return data;
}

async function load() {
  const stored = await chrome.storage.local.get(DEFAULTS);
  $("token").value = stored.bridgeToken;
  $("port").value = stored.bridgePort;
  $("color").value = stored.defaultColor;
  $("llm").checked = Boolean(stored.defaultLlm);
  $("auto").checked = Boolean(stored.autoAnalyze);
  $("depth").value = String(stored.defaultDepth || 14);
  $("anim-speed").value = ["slow", "normal", "fast"].includes(stored.animSpeed)
    ? stored.animSpeed
    : "normal";
  $("narrative-depth").value = stored.narrativeDepth || "compact";
  $("json-dir").value = LcbDownloads.normalizeDir(stored.jsonDir);
  $("md-dir").value = LcbDownloads.normalizeDir(stored.mdDir);
  if (stored.bridgeToken) refreshLlm();
}

async function save() {
  const token = $("token").value.trim();
  const port = Number($("port").value);
  clearInvalid("port");
  clearInvalid("json-dir");
  clearInvalid("md-dir");
  if (!Number.isInteger(port) || port < 1024 || port > 65535) {
    markInvalid("port", "Port musí být celé číslo 1024-65535.");
    return;
  }
  const jsonDir = LcbDownloads.cleanDir($("json-dir").value);
  if (jsonDir === null) {
    markInvalid(
      "json-dir",
      "Složka pro JSON reporty musí být relativní cesta ve Stahování (bez .., absolutních cest a znaků <>:\"|?*)."
    );
    return;
  }
  const mdDir = LcbDownloads.cleanDir($("md-dir").value);
  if (mdDir === null) {
    markInvalid(
      "md-dir",
      "Složka pro MD reporty musí být relativní cesta ve Stahování (bez .., absolutních cest a znaků <>:\"|?*)."
    );
    return;
  }
  const narrativeDepth = $("narrative-depth").value;
  await chrome.storage.local.set({
    bridgeToken: token,
    bridgePort: port,
    defaultColor: $("color").value,
    defaultLlm: $("llm").checked,
    autoAnalyze: $("auto").checked,
    defaultDepth: Number($("depth").value),
    animSpeed: $("anim-speed").value,
    narrativeDepth,
    jsonDir: jsonDir || LcbDownloads.DEFAULT_DIR,
    mdDir: mdDir || LcbDownloads.DEFAULT_DIR,
  });

  const profile = $("llm-profile").value;
  const config = {
    depth: narrativeDepth,
    profile,
    editor_profile: $("llm-editor-profile").value,
  };
  if (profile === "custom") {
    config.provider = $("llm-custom-provider").value;
    config.model = $("llm-custom-model").value.trim();
  }
  const saved = await send({ type: "llmConfig", config });
  if (!saved?.ok) {
    setStatus(
      "Základní nastavení uloženo, ale LLM profil bridge odmítl: " +
        (saved?.error || "bez odpovědi"),
      "error"
    );
    return;
  }
  setStatus("Uloženo včetně LLM profilu.", "ok");
  await refreshLlm();
}

async function saveKey(clear) {
  const provider = $("llm-key-provider").value;
  if (!provider) {
    setStatus("Není dostupný žádný provider.", "error");
    return;
  }
  const config = clear
    ? { key_provider: provider, clear_key: true }
    : { key_provider: provider, api_key: $("llm-key").value.trim() };
  if (!clear && !config.api_key) {
    markInvalid("llm-key", "Vlož API klíč nebo použij Smazat uložený klíč.");
    return;
  }
  clearInvalid("llm-key");
  const saved = await send({ type: "llmConfig", config });
  if (!saved?.ok) {
    setStatus("Uložení klíče selhalo: " + (saved?.error || "bez odpovědi"), "error");
    return;
  }
  $("llm-key").value = "";
  setStatus(clear ? "Uložený klíč byl smazán." : "API klíč uložen do lokálního bridge.", "ok");
  await refreshLlm();
}

async function test() {
  setStatus("Zkouším připojení");
  const response = await send({ type: "health" });
  if (!response?.ok) {
    setStatus("Bridge neodpovídá: " + (response?.error || "neznámá chyba"), "error");
    return;
  }
  const { version, busy, queue } = response.data;
  setStatus(`Bridge ${version} běží. ${busy ? "Analýza probíhá" : "Volný"}, fronta ${queue}.`, "ok");
  refreshLlm();
}

$("save").addEventListener("click", save);
$("test").addEventListener("click", test);
$("llm-save-key").addEventListener("click", () => saveKey(false));
$("llm-clear-key").addEventListener("click", () => saveKey(true));
$("llm-profile").addEventListener("change", toggleCustom);
for (const id of ["port", "json-dir", "md-dir", "llm-key"]) {
  $(id).addEventListener("input", () => clearInvalid(id));
}
load();
