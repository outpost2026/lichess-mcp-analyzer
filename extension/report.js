// Game curve: `game_full` 1.0 from the local bridge, drawn as an SVG.
// The page is an extension page, so it talks to the service worker only;
// it never sees the bridge token.

const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";

const CLASS_COLOR = {
  inaccuracy: "#d8c07a",
  mistake: "#e0a05a",
  blunder: "#e06a6a",
};
const CLASS_LABEL = {
  inaccuracy: "nepřesnost",
  mistake: "chyba",
  blunder: "hrubá chyba",
};

const gameId = new URLSearchParams(location.search).get("game") || "";

function el(name, attrs = {}) {
  const node = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attrs)) {
    node.setAttribute(key, String(value));
  }
  return node;
}

function text(name, attrs = {}) {
  const node = document.createElement("span");
  if (attrs.className) node.className = attrs.className;
  return node;
}

function num(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return Number(value).toFixed(digits).replace(".", ",");
}

function signed(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "–";
  const sign = n < 0 ? "−" : "+";
  return sign + (Math.abs(n) / 100).toFixed(2).replace(".", ",");
}

function moveLabel(ply, mover) {
  const n = Math.ceil(ply / 2);
  return mover === "black" ? `${n}…` : `${n}.`;
}

function setState(message, kind) {
  const node = $("state");
  node.textContent = message;
  node.className = "state" + (kind ? " " + kind : "");
  node.hidden = false;
}

function summarize(data) {
  const game = data.game || {};
  $("gid").textContent = game.id || gameId;
  $("players").textContent = [game.white, game.black].filter(Boolean).join(" vs ");
  $("result").textContent = game.result || "?";
  $("meta").textContent = [
    game.opening,
    game.eco,
    game.tc,
    game.date,
    game.url,
  ]
    .filter(Boolean)
    .join(" · ");

  const source = data.source || {};
  const bits = [];
  for (const color of ["white", "black"]) {
    const block = source[color] || {};
    if (!block.available) continue;
    const label = color === "white" ? "bílý" : "černý";
    bits.push(`${label} ACPL ${num(block.acpl)} · ${block.moves_measured} tahů`);
  }
  const coverage = data.coverage || {};
  bits.push(`půltahů ${coverage.merged_plies ?? "?"}/${coverage.expected_plies ?? "?"}`);
  bits.push(
    data.status === "complete" ? "kompletní" : "částečné — jen jedna perspektiva"
  );
  $("summary").textContent = bits.join("  ·  ");

  const note = [];
  const missing = (data.missing_plies || []).length;
  const unanalyzed = (data.unanalyzed_plies || []).length;
  if (missing) note.push(`${missing} půltahů nemá měření (chybí druhá perspektiva).`);
  if (unanalyzed) note.push(`${unanalyzed} půltahů engine nedoběhl.`);
  note.push("Křivka je White POV; body jsou měřené pozice, mezi nimi se interpoluje.");
  $("note").textContent = note.join(" ");
}

function points(plies) {
  const map = new Map();
  for (const ply of plies) {
    if (typeof ply.win_prob_white_before === "number") {
      map.set(ply.ply - 1, ply.win_prob_white_before);
    }
    if (typeof ply.win_prob_white_after === "number") {
      map.set(ply.ply, ply.win_prob_white_after);
    }
  }
  return [...map.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([ply, prob]) => ({ ply, prob }));
}

function drawChart(data) {
  const svg = $("chart");
  svg.textContent = "";
  const plies = data.plies || [];
  const pts = points(plies);
  if (!pts.length) {
    setState("Timeline neobsahuje měřené pozice.", "error");
    return;
  }

  const W = 760;
  const H = 300;
  const L = 52;
  const R = 18;
  const T = 18;
  const B = 40;
  const maxPly = Math.max(
    Number(data.plies_total) || 0,
    plies.length ? plies[plies.length - 1].ply : 0,
    1
  );
  const x = (ply) => L + (ply / maxPly) * (W - L - R);
  const y = (prob) => T + (1 - prob) * (H - T - B);

  const bg = el("rect", { x: 0, y: 0, width: W, height: H, fill: "#141414" });
  svg.append(bg);

  for (const value of [0, 0.25, 0.5, 0.75, 1]) {
    const line = el("line", {
      x1: L,
      x2: W - R,
      y1: y(value),
      y2: y(value),
      stroke: value === 0.5 ? "#4a4a4a" : "#262626",
      "stroke-width": 1,
      "stroke-dasharray": value === 0.5 ? "4 4" : "",
    });
    svg.append(line);
    const label = el("text", {
      x: L - 8,
      y: y(value) + 4,
      fill: "#7a7a7a",
      "text-anchor": "end",
      "font-size": 10,
    });
    label.textContent = Math.round(value * 100) + " %";
    svg.append(label);
  }

  // Area under the curve: a filled band makes the direction readable at a glance.
  const area = pts
    .map((p, index) => `${index ? "L" : "M"}${x(p.ply).toFixed(1)},${y(p.prob).toFixed(1)}`)
    .join(" ");
  const baseline = y(0).toFixed(1);
  svg.append(
    el("path", {
      d: `${area} L${x(pts[pts.length - 1].ply).toFixed(1)},${baseline} L${x(pts[0].ply).toFixed(1)},${baseline} Z`,
      fill: "rgba(210, 230, 215, 0.07)",
    })
  );
  svg.append(
    el("path", {
      d: area,
      fill: "none",
      stroke: "#d8e3da",
      "stroke-width": 2,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    })
  );

  for (let ply = 10; ply <= maxPly; ply += 10) {
    const tick = el("text", {
      x: x(ply),
      y: H - B + 18,
      fill: "#6f6f6f",
      "text-anchor": "middle",
      "font-size": 10,
    });
    tick.textContent = String(ply / 2);
    svg.append(tick);
  }

  const byPly = new Map(plies.map((ply) => [ply.ply, ply]));
  for (const p of pts) {
    const ply = byPly.get(p.ply);
    const cls = ply?.class;
    const color = CLASS_COLOR[cls];
    if (!color) continue;
    const dot = el("circle", {
      cx: x(p.ply),
      cy: y(p.prob),
      r: 4.5,
      fill: color,
      stroke: "#141414",
      "stroke-width": 1.5,
      "data-ply": p.ply,
    });
    const title = el("title");
    title.textContent = `${moveLabel(p.ply, ply.mover_color)} ${ply.san} · ${CLASS_LABEL[cls]} · ${signed(-Math.abs(ply.cp_loss))}`;
    dot.append(title);
    dot.addEventListener("click", () => select(ply, data));
    svg.append(dot);
  }
}

function select(ply, data) {
  if (!ply) return;
  const root = $("detail");
  root.textContent = "";
  const head = text("span");
  const parts = [
    moveLabel(ply.ply, ply.mover_color),
    ply.san || ply.uci || "?",
    CLASS_LABEL[ply.class] || ply.class || "tah",
  ];
  head.append(parts.filter(Boolean).join(" "));
  if (ply.cp_loss !== null && ply.cp_loss !== undefined) {
    const loss = document.createElement("b");
    loss.textContent = "  −" + (Number(ply.cp_loss) / 100).toFixed(2).replace(".", ",");
    head.append(loss);
  }
  if (ply.best) {
    head.append(" · best ");
    const best = document.createElement("b");
    best.textContent = ply.best;
    head.append(best);
  }
  if (ply.mover_color) head.append(ply.mover_color === "white" ? " · bílý" : " · černý");
  root.append(head);
  if (ply.fen_before) {
    const fen = document.createElement("span");
    fen.className = "fen";
    fen.textContent = ply.fen_before;
    root.append(fen);
  }
  const dots = $("chart").querySelectorAll("circle[data-ply]");
  for (const dot of dots) {
    dot.setAttribute("r", Number(dot.getAttribute("data-ply")) === ply.ply ? 7 : 4.5);
    dot.setAttribute("stroke", Number(dot.getAttribute("data-ply")) === ply.ply ? "#fff" : "#141414");
  }
}

function renderErrors(data) {
  const box = $("errors");
  box.textContent = "";
  const flagged = (data.plies || []).filter((ply) => CLASS_COLOR[ply.class]);
  flagged.sort((a, b) => Number(b.cp_loss || 0) - Number(a.cp_loss || 0));
  if (!flagged.length) {
    box.textContent = "Žádná flagovaná chyba.";
    return;
  }
  for (const ply of flagged) {
    const row = document.createElement("button");
    row.type = "button";

    const number = document.createElement("span");
    number.className = "ply";
    number.textContent = moveLabel(ply.ply, ply.mover_color);

    const move = document.createElement("span");
    move.textContent = ply.san || ply.uci || "?";

    const cls = document.createElement("span");
    cls.className = "cls " + ply.class;
    cls.textContent = CLASS_LABEL[ply.class] || ply.class;

    const loss = document.createElement("span");
    loss.className = "loss";
    loss.textContent = "−" + (Number(ply.cp_loss || 0) / 100).toFixed(2).replace(".", ",");

    row.append(number, move, cls, loss);
    if (ply.best) {
      const best = document.createElement("span");
      best.className = "best";
      best.textContent = "nejlepší: " + ply.best;
      row.append(best);
    }
    row.addEventListener("click", () => {
      select(ply, data);
      $("chart").scrollIntoView({ behavior: "smooth", block: "center" });
    });
    box.append(row);
  }
}

async function load(refresh) {
  if (!gameId) {
    setState("Chybí ID hry v adrese. Otevři stránku z panelu na lichess.org.", "error");
    return;
  }
  $("gid").textContent = gameId;
  setState("Počítám timeline… studená cache znamená analýzu obou barev (až ~30 s).");
  const slow = setTimeout(() => {
    setState("Pořád počítám — bridge dopočítává druhou perspektivu…");
  }, 4000);

  const response = await chrome.runtime.sendMessage({
    type: "timeline",
    gameId,
    refresh: Boolean(refresh),
  });
  clearTimeout(slow);

  if (!response?.ok) {
    setState(
      "Timeline se nepodařilo načíst: " +
        (response?.error || "bez odpovědi") +
        ". Běží bridge na 127.0.0.1?",
      "error"
    );
    const retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = "Zkusit znovu";
    retry.addEventListener("click", () => load(true));
    $("state").append(retry);
    return;
  }

  const data = response.data;
  $("state").hidden = true;
  $("content").hidden = false;
  summarize(data);
  drawChart(data);
  renderErrors(data);
}

load(false);
