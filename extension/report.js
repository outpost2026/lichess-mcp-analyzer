// Game curve: `game_full` 1.0 from the local bridge, drawn as an SVG.
// The page is an extension page, so it talks to the service worker only;
// it never sees the bridge token. The curve follows the player's side of
// the board, but every printed evaluation keeps the classic White POV
// (+ = White is better, - = Black is better); the payload stays White POV.

const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";

const CLASS_COLOR = {
  inaccuracy: "#66c2d4",
  mistake: "#f09a4a",
  blunder: "#f06666",
};
const CLASS_LABEL = {
  inaccuracy: "nepřesnost",
  mistake: "chyba",
  blunder: "hrubá chyba",
};
const SPEED_LABEL = {
  ultra_bullet: "ultra bullet",
  bullet: "bullet",
  blitz: "blitz",
  rapid: "rapid",
  classical: "klasická",
  correspondence: "korespondenční",
};
const MATE_CP = 9000;
const ARROW_COLOR = "#7aa6d8"; // played move without an error (best/good)
const BOOK_ARROW_COLOR = "#d0b45f"; // gambit repertoire book move (not a mistake)
const BEST_ARROW_COLOR = "#6fd07c"; // Lichess-style pale-green engine suggestion
// A flagged played move is drawn in its severity colour: blue reads as neutral,
// so errors reuse the chart-legend palette (cyan / orange / red).
const CLASS_ARROW_COLOR = {
  inaccuracy: CLASS_COLOR.inaccuracy,
  mistake: CLASS_COLOR.mistake,
  blunder: CLASS_COLOR.blunder,
};
// Slide speed is a user setting (options page, chrome.storage.local.animSpeed):
// base = the original 210 ms slide / 1100 ms line step, with − (slower) and +
// (faster) tiers. Both the piece slide and the auto-play step scale together.
const ANIM_SPEED = {
  slow: { slide: 380, step: 1600 },
  normal: { slide: 210, step: 1100 },
  fast: { slide: 110, step: 720 },
};
let ANIM_MS = ANIM_SPEED.normal.slide;
let PV_STEP_MS = ANIM_SPEED.normal.step;
function applyAnimSpeed(value) {
  const spec = ANIM_SPEED[value] || ANIM_SPEED.normal;
  ANIM_MS = spec.slide;
  PV_STEP_MS = spec.step;
}
const ARROW_OPACITY = 0.6;
const BOARD_STATUS_DEFAULT =
  "odehraný tah: tyrkysová = nepřesnost, oranžová = chyba, červená = hrubá chyba, modrá = bez chyby · zelená = nejlepší tah enginu";

function playedArrowColor(ply) {
  if (isBookPly(ply)) return BOOK_ARROW_COLOR;
  return CLASS_ARROW_COLOR[ply?.class] || ARROW_COLOR;
}

function gambitMatches() {
  const matches = LAST_TIMELINE?.game?.repertoire_matches;
  return Array.isArray(matches) ? matches : [];
}

function repertoireMatchForPly(ply) {
  if (!ply) return null;
  const side = ply.mover_color;
  const number = Number(ply.ply);
  return (
    gambitMatches().find(
      (match) => match.side === side && Number(match.gambit_ply) === number
    ) || null
  );
}

function isBookPly(ply) {
  return Boolean(repertoireMatchForPly(ply));
}

function gambitMoveText(match) {
  const side = match.side === "white" ? "bílý" : "černý";
  return `${match.name_cs} (${side}, ${moveLabel(match.gambit_ply, match.side)})`;
}

function boardAnimationsAllowed() {
  try {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
    return typeof Element !== "undefined" && typeof Element.prototype.animate === "function";
  } catch (error) {
    return false;
  }
}

const gameId = new URLSearchParams(location.search).get("game") || "";
const requestedPov = new URLSearchParams(location.search).get("pov");
let POV = ["white", "black"].includes(requestedPov) ? requestedPov : null;
let povSource = POV ? "url" : null; // url | storage | source | default
let FLAGGED = [];
let ALL_FLAGGED = [];
let sideFilter = "all"; // "all" or a colour
let speedFilter = "all"; // "all" or bullet/blitz/rapid/classical
let LAST_ROWS = [];
let LAST_ACPL = null;
let CURRENT_PLY = null;
let CHART_GUIDE = null;
let LAST_TIMELINE = null;
let GAME_DEPTH = null;
let MOMENT_NARRATION = null; // { primary: Map<ply, entry>, secondary: Map<ply, entry[]> }
let NARRATIVE_TEXT = "";
let NARRATIVE_STATE = "idle"; // idle | loading | ready | empty
let PV_PLAYER = null; // active engine-line replay for the selected ply
let GAME_REPLAY_MODE = false; // false = engine line (default), true = exact game flow
let GAME_REPLAY_STEPS = []; // [{ply, fenBefore, fenAfter, uci}] in timeline order
let GAME_REPLAY = null; // { index: 0..steps.length, playing, timer }
let HUMAN_NOTES = null; // human_notes_v1 document from the bridge (S-layer capture)
let GAME_CLOCKS = null; // game_clocks_v1 from the bridge (measured %clk only)
let HUMAN_NOTES_ERROR = "";
let GAME_NOTE_ERROR = "";
const NOTE_DRAFTS = new Map(); // "m:<ply>" | "g:<id>" -> unsaved textarea text
const NOTE_SAVING = new Set(); // keys currently in flight
const MOVE_NOTE_ERRORS = new Map(); // "m:<ply>" -> last save error
const NOTE_DRAFT_SAVE_MS = 400;
let NOTE_DRAFTS_LOADED_FOR = "";
let NOTE_DRAFT_TIMER = null;
let NOTE_DRAFT_ERROR = "";
function setupReanalysis() {
  const select = $("reanalysis-depth");
  const button = $("reanalysis-run");
  const status = $("reanalysis-status");
  if (!select || !button || !status) return;
  const candidates = [16, 18, 20].filter(
    (value) => !Number.isFinite(Number(GAME_DEPTH)) || value > Number(GAME_DEPTH)
  );
  select.textContent = "";
  for (const value of candidates.length ? candidates : [16, 18, 20]) {
    const option = document.createElement("option");
    option.value = String(value);
    option.textContent = String(value);
    select.append(option);
  }
  if (!candidates.length) {
    button.disabled = true;
    select.disabled = true;
    status.textContent =
      "Hra je už na nejvyšší nabízené hloubce; přepočet na stejné hloubce spusť z panelu analýzy.";
    return;
  }
  select.value = String(candidates[0]);
  button.disabled = false;
  status.textContent =
    `Aktuální hloubka: ${GAME_DEPTH ?? "?"} · nový běh enginu, čísla nejsou srovnatelná s původní hloubkou`;
}

async function runReanalysis() {
  const select = $("reanalysis-depth");
  const button = $("reanalysis-run");
  const status = $("reanalysis-status");
  const depth = Number(select.value);
  if (!gameId || !POV || ![16, 18, 20].includes(depth)) return;
  const confirmed = window.confirm(
    `Spustit novou analýzu hry na hloubce ${depth}?\n\n` +
      "Jde o nový engine běh; ACPL, chyby ani graf nebudou srovnatelné s původním reportem. " +
      "Původní JSON soubor zůstane ve složce Stahování, nový se uloží vedle něj a stránka ho po dokončení načte."
  );
  if (!confirmed) return;
  button.disabled = true;
  status.textContent = `Spouštím novou analýzu na hloubce ${depth}…`;
  try {
    const created = await chrome.runtime.sendMessage({
      type: "analyze",
      gameId,
      color: POV,
      llm: false,
      side: POV,
      depth,
      force: true,
    });
    if (!created?.ok) throw new Error(created?.error || "spuštění jobu selhalo");
    if (created.data?.state === "done") {
      status.textContent = "Hotovo – načítám nový report…";
      location.reload();
      return;
    }
    const jobId = created.data?.jobId;
    if (!jobId) throw new Error("bridge nevrátil ID jobu");
    const deadline = Date.now() + 900000;
    while (Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 2000));
      const stateResponse = await chrome.runtime.sendMessage({ type: "status", jobId });
      if (!stateResponse?.ok) {
        throw new Error(stateResponse?.error || "stav jobu není dostupný");
      }
      const job = stateResponse.data || {};
      if (job.state === "done") {
        status.textContent = "Hotovo – načítám nový report…";
        location.reload();
        return;
      }
      if (job.state === "error") {
        throw new Error(job.error?.message || job.error?.code || "analýza selhala");
      }
      status.textContent = `Počítám hloubku ${depth}… (${job.state || "queued"})`;
    }
    throw new Error("časový limit 900 s vypršel");
  } catch (error) {
    status.textContent = `Přepočet selhal: ${error?.message || error}`;
    button.disabled = false;
  }
}

let NARRATIVE_CONFIG = {
  depth: "",
  profile: "",
  editorProfile: undefined,
  useHistory: true,
};
const CHART_X = new Map();

function el(name, attrs = {}) {
  const node = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attrs)) {
    node.setAttribute(key, String(value));
  }
  return node;
}

function parseFen(fen) {
  if (typeof fen !== "string") return null;
  const fields = fen.trim().split(/\s+/);
  const [placement, side] = fields;
  if (!placement) return null;
  const ranks = placement.split("/");
  if (ranks.length !== 8) return null;
  const cells = [];
  for (const rank of ranks) {
    for (const char of rank) {
      if (/\d/.test(char)) {
        for (let i = 0; i < Number(char); i += 1) cells.push(null);
      } else {
        cells.push(char);
      }
    }
  }
  return cells.length === 64
    ? {
        cells,
        side: side === "b" ? "black" : "white",
        castling: fields[2] || "-",
        ep: fields[3] || "-",
      }
    : null;
}

function pieceSvg(piece) {
  const key =
    (piece === piece.toUpperCase() ? "w" : "b") + piece.toUpperCase();
  const markup = (window.LCB_PIECES || {})[key];
  const svg = el("svg", { viewBox: "0 0 45 45", "aria-hidden": "true" });
  if (!markup) return svg;
  const parsed = new DOMParser().parseFromString(
    `<svg xmlns="${NS}">${markup}</svg>`,
    "image/svg+xml"
  );
  for (const node of Array.from(parsed.documentElement.childNodes)) {
    svg.append(document.importNode(node, true));
  }
  return svg;
}

function squareXY(square, flipped) {
  const file = square.charCodeAt(0) - 97;
  const rank = Number(square[1]) - 1;
  const row = flipped ? rank : 7 - rank;
  const col = flipped ? 7 - file : file;
  return { x: (col + 0.5) * 100, y: (row + 0.5) * 100 };
}

// Compact payloads carry the engine's best move as SAN only. Resolve it against
// fen_before so the board can show a second (green) arrow. A pseudo-legal match
// is NOT enough: two same pieces can reach the target while only one is legal
// (e.g. one knight is pinned). Every candidate is therefore simulated and the
// own king must not be left in check; ambiguity returns null instead of
// guessing the first pseudo-legal piece (GT/P59: legal-only replay).
function cellIndex(file, rank) {
  return (8 - rank) * 8 + file;
}

function squareName(file, rank) {
  return String.fromCharCode(97 + file) + String(rank);
}

function findKing(cells, white) {
  const king = white ? "K" : "k";
  for (let i = 0; i < 64; i += 1) {
    if (cells[i] === king) return { file: i % 8, rank: 8 - Math.floor(i / 8) };
  }
  return null;
}

function squareAttacked(cells, targetFile, targetRank, byWhite) {
  const idx = cellIndex;
  const onBoard = (file, rank) => file >= 0 && file < 8 && rank >= 1 && rank <= 8;
  const enemy = (piece, kind) =>
    piece === (byWhite ? kind.toUpperCase() : kind.toLowerCase());
  // Pawns attack diagonally from the previous rank.
  const pawnRank = byWhite ? targetRank - 1 : targetRank + 1;
  for (const df of [-1, 1]) {
    const f = targetFile + df;
    if (onBoard(f, pawnRank) && enemy(cells[idx(f, pawnRank)], "P")) return true;
  }
  for (const [df, dr] of [[1, 2], [2, 1], [-1, 2], [-2, 1], [1, -2], [2, -1], [-1, -2], [-2, -1]]) {
    const f = targetFile + df;
    const r = targetRank + dr;
    if (onBoard(f, r) && enemy(cells[idx(f, r)], "N")) return true;
  }
  for (const [df, dr] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) {
    const f = targetFile + df;
    const r = targetRank + dr;
    if (onBoard(f, r) && enemy(cells[idx(f, r)], "K")) return true;
  }
  const slide = (dirs, kinds) => {
    for (const [df, dr] of dirs) {
      let f = targetFile + df;
      let r = targetRank + dr;
      while (onBoard(f, r)) {
        const piece = cells[idx(f, r)];
        if (piece) {
          const isWhitePiece = piece === piece.toUpperCase();
          const kind = piece.toUpperCase();
          if (isWhitePiece === byWhite && kinds.includes(kind)) return true;
          break;
        }
        f += df;
        r += dr;
      }
    }
    return false;
  };
  if (slide([[1, 0], [-1, 0], [0, 1], [0, -1]], ["R", "Q"])) return true;
  return slide([[1, 1], [1, -1], [-1, 1], [-1, -1]], ["B", "Q"]);
}

function applyMoveToCells(cells, fromFile, fromRank, toFile, toRank, piece) {
  const idx = cellIndex;
  const next = cells.slice();
  const kind = piece.toUpperCase();
  const white = piece === piece.toUpperCase();
  const target = next[idx(toFile, toRank)];
  if (kind === "P" && fromFile !== toFile && target === null) {
    const victim = idx(toFile, fromRank);
    if (next[victim] === (white ? "p" : "P")) next[victim] = null;
  }
  next[idx(fromFile, fromRank)] = null;
  const promotion = kind === "P" && (toRank === 8 || toRank === 1);
  next[idx(toFile, toRank)] = promotion ? (white ? "Q" : "q") : piece;
  if (kind === "K" && Math.abs(toFile - fromFile) === 2) {
    const rookFrom = toFile > fromFile ? 7 : 0;
    const rookTo = toFile > fromFile ? 5 : 3;
    next[idx(rookTo, fromRank)] = next[idx(rookFrom, fromRank)];
    next[idx(rookFrom, fromRank)] = null;
  }
  return next;
}

function sanToUci(fen, san, mover) {
  if (typeof san !== "string" || !san.trim()) return null;
  const parsed = parseFen(fen);
  if (!parsed) return null;
  const side = mover === "black" ? "black" : "white";
  if (parsed.side !== side) return null;
  const cells = parsed.cells;
  const white = side === "white";
  const idx = cellIndex;
  const name = squareName;
  const onBoard = (file, rank) => file >= 0 && file < 8 && rank >= 1 && rank <= 8;
  let text = san.replace(/0/g, "O").trim();
  const promo = /=([QRBN])/i.exec(text);
  const promoSuffix = promo ? promo[1].toLowerCase() : "";
  text = text.replace(/=[QRBN]/i, "").replace(/[+#?!]+$/g, "");

  if (text === "O-O" || text === "O-O-O") {
    const rank = white ? 1 : 8;
    const king = white ? "K" : "k";
    const rook = white ? "R" : "r";
    const short = text === "O-O";
    const right = white ? (short ? "K" : "Q") : short ? "k" : "q";
    if (!parsed.castling.includes(right)) return null;
    if (cells[idx(4, rank)] !== king || cells[idx(short ? 7 : 0, rank)] !== rook) return null;
    const emptyFiles = short ? [5, 6] : [1, 2, 3];
    if (emptyFiles.some((file) => cells[idx(file, rank)] !== null)) return null;
    const kingPath = short ? [4, 5, 6] : [4, 3, 2];
    if (kingPath.some((file) => squareAttacked(cells, file, rank, !white))) return null;
    return `${name(4, rank)}${name(short ? 6 : 2, rank)}`;
  }

  const pieceLetter = /^[KQRBN]/.exec(text)?.[0] || "";
  const kind = pieceLetter || "P";
  const piece = white ? kind : kind.toLowerCase();
  let rest = pieceLetter ? text.slice(1) : text;
  const isCapture = rest.includes("x");
  rest = rest.replace(/x/g, "");
  if (!/^[a-h][1-8]$/.test(rest.slice(-2))) return null;
  const toFile = rest.charCodeAt(rest.length - 2) - 97;
  const toRank = Number(rest[rest.length - 1]);
  const hint = rest.slice(0, -2);
  if (hint && !/^[a-h]?[1-8]?$/.test(hint)) return null;
  const target = cells[idx(toFile, toRank)];
  if (target && (target === target.toUpperCase()) === white) return null;

  const pathClear = (fromFile, fromRank) => {
    const df = Math.sign(toFile - fromFile);
    const dr = Math.sign(toRank - fromRank);
    let file = fromFile + df;
    let rank = fromRank + dr;
    while (file !== toFile || rank !== toRank) {
      if (cells[idx(file, rank)]) return false;
      file += df;
      rank += dr;
    }
    return true;
  };

  const candidates = [];
  for (let file = 0; file < 8; file += 1) {
    for (let rank = 1; rank <= 8; rank += 1) {
      if (cells[idx(file, rank)] !== piece) continue;
      if (/[a-h]/.test(hint) && !hint.includes(String.fromCharCode(97 + file))) continue;
      if (/[1-8]/.test(hint) && !hint.includes(String(rank))) continue;
      const df = toFile - file;
      const dr = toRank - rank;
      const adf = Math.abs(df);
      const adr = Math.abs(dr);
      let geometry = false;
      if (kind === "P") {
        const dir = white ? 1 : -1;
        const startRank = white ? 2 : 7;
        if (isCapture) {
          if (adf === 1 && dr === dir) {
            if (target) geometry = true;
            else if (parsed.ep && parsed.ep.slice(0, 2) === name(toFile, toRank)) {
              geometry = cells[idx(toFile, rank)] === (white ? "p" : "P");
            }
          }
        } else if (df === 0 && !target) {
          if (dr === dir) geometry = true;
          else if (dr === 2 * dir && rank === startRank && !cells[idx(file, rank + dir)]) {
            geometry = true;
          }
        }
      } else if (kind === "N") {
        geometry = (adf === 1 && adr === 2) || (adf === 2 && adr === 1);
      } else if (kind === "K") {
        geometry = Math.max(adf, adr) === 1;
      } else if (kind === "B") {
        geometry = adf === adr && adf > 0 && pathClear(file, rank);
      } else if (kind === "R") {
        geometry = (df === 0 || dr === 0) && adf + adr > 0 && pathClear(file, rank);
      } else if (kind === "Q") {
        geometry =
          (adf === adr || df === 0 || dr === 0) && adf + adr > 0 && pathClear(file, rank);
      }
      if (!geometry) continue;
      const simulated = applyMoveToCells(cells, file, rank, toFile, toRank, piece);
      const ownKing = findKing(simulated, white);
      if (ownKing && squareAttacked(simulated, ownKing.file, ownKing.rank, !white)) continue;
      candidates.push(`${name(file, rank)}${name(toFile, toRank)}${promoSuffix}`);
    }
  }
  // Canonical SAN disambiguates whenever two legal pieces reach the target.
  // More than one survivor means the input SAN was ambiguous: abstain instead
  // of drawing an arrow for an arbitrary piece.
  return candidates.length === 1 ? candidates[0] : null;
}

// `opts` is only used by the main board:
//   boardMoveText - label of the shown position (PV replay step)
//   lineMove      - {uci, color} arrow of the line move just played
//   highlight     - UCI of the last line move; its from/to squares get a ring
function renderBoard(fen, ply, target, opts = {}) {
  const box = target || $("board");
  const main = box === $("board");
  const lineMove = main ? opts.lineMove || null : null;
  const highlight = main && typeof opts.highlight === "string" ? opts.highlight : "";
  const fromSquare = highlight.slice(0, 2);
  const toSquare = highlight.slice(2, 4);
  if (main) {
    if (highlight && opts.highlightColor) box.style.setProperty("--sq-last-color", opts.highlightColor);
    else box.style.removeProperty("--sq-last-color");
  }
  box.textContent = "";
  const parsed = parseFen(fen);
  if (!parsed) {
    if (main) $("board-move").textContent = opts.boardMoveText || "–";
    return;
  }
  const flipped = POV === "black";
  for (let row = 0; row < 8; row += 1) {
    for (let col = 0; col < 8; col += 1) {
      const cellRow = flipped ? 7 - row : row;
      const cellCol = flipped ? 7 - col : col;
      const piece = parsed.cells[cellRow * 8 + cellCol];
      const square = document.createElement("div");
      square.className = "sq " + ((cellRow + cellCol) % 2 === 0 ? "light" : "dark");
      square.dataset.square =
        String.fromCharCode(97 + cellCol) + String(8 - cellRow);
      if (highlight && (square.dataset.square === fromSquare || square.dataset.square === toSquare)) {
        square.classList.add("sq-last");
      }
      if (main) {
        square.title = square.dataset.square;
        if (row === 7) {
          const file = document.createElement("span");
          file.className = "coord file";
          file.textContent = String.fromCharCode(97 + cellCol);
          square.append(file);
        }
        if (col === 0) {
          const rank = document.createElement("span");
          rank.className = "coord rank";
          rank.textContent = String(8 - cellRow);
          square.append(rank);
        }
      }
      if (piece) square.append(pieceSvg(piece));
      box.append(square);
    }
  }
  if (main) {
    const move = ply
      ? `${moveLabel(ply.ply, ply.mover_color)} ${ply.san || ply.uci || "?"}`
      : "neznámý tah";
    const headText = opts.boardMoveText || (ply ? move : "–");
    $("board-move").textContent = headText;
    const boardMode = opts.boardMode || "before";
    const modeNode = $("board-mode");
    if (modeNode) {
      modeNode.textContent =
        boardMode === "after"
          ? "pozice po tahu"
          : boardMode === "line"
            ? "linie"
            : boardMode === "start"
              ? "začátek partie"
              : "pozice před tahem";
    }
    const positionText = lineMove
      ? `Pozice v linii enginu po tahu ${lineMove.san}`
      : boardMode === "after"
        ? `Pozice po tahu ${move}`
        : boardMode === "start"
          ? "Začátek partie"
          : `Pozice před tahem ${move}`;
    box.setAttribute(
      "aria-label",
      `${positionText}, hodnocení po tahu ${evalText(ply?.eval_after_white_cp)} ` +
        `(White POV), perspektiva ${POV === "white" ? "bílého" : "černého"}` +
        (ply?.best ? `, nejlepší tah enginu ${ply.best}` : "")
    );
  }

  // Chessground-style arrow: a round-capped shaft plus a triangular head that
  // lands on the destination centre (no ring over the piece). Coordinates are
  // in the 800x800 viewBox (100 per square), so all sizes scale with the board.
  const addArrow = (uci, color, className, lineWidth, titleText) => {
    if (typeof uci !== "string" || uci.length < 4) return;
    const from = squareXY(uci.slice(0, 2), flipped);
    const to = squareXY(uci.slice(2, 4), flipped);
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const dist = Math.hypot(dx, dy);
    const overlay = el("svg", {
      class: "board-arrow " + className,
      viewBox: "0 0 800 800",
      "aria-hidden": "true",
    });
    const tip = el("title");
    tip.textContent = titleText;
    overlay.append(tip);
    if (dist < 40) {
      overlay.append(
        el("line", {
          x1: from.x,
          y1: from.y,
          x2: to.x,
          y2: to.y,
          stroke: color,
          "stroke-width": lineWidth,
          "stroke-linecap": "round",
          opacity: ARROW_OPACITY,
        })
      );
      box.append(overlay);
      return;
    }
    const ux = dx / dist;
    const uy = dy / dist;
    const headLen = lineWidth * 3.1;
    const headHalf = lineWidth * 1.7;
    const tipX = to.x + ux * lineWidth * 0.55;
    const tipY = to.y + uy * lineWidth * 0.55;
    const baseX = tipX - ux * headLen;
    const baseY = tipY - uy * headLen;
    overlay.append(
      el("line", {
        x1: from.x + ux * lineWidth * 0.35,
        y1: from.y + uy * lineWidth * 0.35,
        x2: baseX + ux * lineWidth * 0.4,
        y2: baseY + uy * lineWidth * 0.4,
        stroke: color,
        "stroke-width": lineWidth,
        "stroke-linecap": "round",
        opacity: ARROW_OPACITY,
      }),
      el("polygon", {
        points:
          `${tipX.toFixed(2)},${tipY.toFixed(2)} ` +
          `${(baseX + uy * headHalf).toFixed(2)},${(baseY - ux * headHalf).toFixed(2)} ` +
          `${(baseX - uy * headHalf).toFixed(2)},${(baseY + ux * headHalf).toFixed(2)}`,
        fill: color,
        stroke: color,
        "stroke-width": lineWidth * 0.35,
        "stroke-linejoin": "round",
        opacity: ARROW_OPACITY,
      })
    );
    box.append(overlay);
  };

  if (lineMove) {
    // PV replay: the arrow is the move of the engine line, not the played move.
    addArrow(
      lineMove.uci,
      lineMove.color || BEST_ARROW_COLOR,
      "board-arrow--line",
      14,
      `Šipka linie: ${lineMove.san}`
    );
    return;
  }

  // Engine suggestion first (green), played move on top in its severity colour
  // (yellow/orange/red for a flagged move, blue only when there is no error).
  // The best move belongs to fen_before even when the board currently shows
  // the position AFTER the played move (flag view): resolving SAN against the
  // after-FEN drops or misplaces the green arrow. Prefer the exact legal
  // best_uci emitted by the timeline; SAN resolution is only the fallback.
  if (main && ply?.best && opts.showBest !== false && !isBookPly(ply)) {
    const bestFen = ply.fen_before || fen;
    const bestUci = ply.best_uci || sanToUci(bestFen, ply.best, ply.mover_color);
    addArrow(
      bestUci,
      BEST_ARROW_COLOR,
      "board-arrow--best",
      12,
      `Zelená šipka: nejlepší tah enginu ${ply.best}`
    );
  }
  const playedColor = playedArrowColor(ply);
  const playedLabel = CLASS_LABEL[ply?.class] ? ` (${CLASS_LABEL[ply.class]})` : "";
  addArrow(
    ply?.uci,
    playedColor,
    "board-arrow--played",
    15,
    `Šipka odehraného tahu: ${ply?.san || ""}${playedLabel}`
  );
  // piece_reads coordinates belong to the sequential PV branch, not to the
  // static fen_before board shown here. They are listed as text in the detail
  // HUD instead of drawing a ring on a square that may hold a different piece.
}

// --- piece motion -----------------------------------------------------------
// Lichess slides pieces between squares; GT-075/P59: a PV is a sequential
// variation, so each replay step moves exactly the piece the move touches.
// Motion uses the Web Animations API on the already rendered .sq svg (no DOM
// diffing library) and is skipped under prefers-reduced-motion.

function cellName(index) {
  return String.fromCharCode(97 + (index % 8)) + String(8 - Math.floor(index / 8));
}

function cellDistance(a, b) {
  const dx = (a.charCodeAt(0) - 97) - (b.charCodeAt(0) - 97);
  const dy = Number(a[1]) - Number(b[1]);
  return dx * dx + dy * dy;
}

// Compare two FEN placements: squares that lost a piece and squares that
// gained one. Same piece (colour+type) pairs to the nearest source; otherwise
// a same-colour source is used (promotion). Returns [{from, to}].
function diffBoardMoves(oldFen, newFen) {
  const a = parseFen(oldFen);
  const b = parseFen(newFen);
  if (!a || !b) return [];
  const gone = [];
  const born = [];
  for (let i = 0; i < 64; i += 1) {
    if (a.cells[i] === b.cells[i]) continue;
    if (a.cells[i]) gone.push({ sq: cellName(i), piece: a.cells[i] });
    if (b.cells[i]) born.push({ sq: cellName(i), piece: b.cells[i] });
  }
  const used = new Set();
  const moves = [];
  for (const target of born) {
    let best = null;
    let bestDist = Infinity;
    for (const src of gone) {
      if (used.has(src) || src.piece !== target.piece) continue;
      const d = cellDistance(src.sq, target.sq);
      if (d < bestDist) {
        best = src;
        bestDist = d;
      }
    }
    if (!best) {
      for (const src of gone) {
        if (used.has(src)) continue;
        if (src.piece.toLowerCase() !== target.piece.toLowerCase()) continue;
        const d = cellDistance(src.sq, target.sq);
        if (d < bestDist) {
          best = src;
          bestDist = d;
        }
      }
    }
    if (best) {
      used.add(best);
      moves.push({ from: best.sq, to: target.sq });
    }
  }
  return moves;
}

function slidePieceElement(piece, fromSquare, toSquare, duration) {
  const board = $("board");
  if (!board || !piece) return;
  const flipped = POV === "black";
  const fromPt = squareXY(fromSquare, flipped);
  const toPt = squareXY(toSquare, flipped);
  const size = (board.clientWidth || 320) / 800;
  const dx = (fromPt.x - toPt.x) * size;
  const dy = (fromPt.y - toPt.y) * size;
  if (!dx && !dy) return;
  const animation = piece.animate(
    [
      { transform: `translate(${dx}px, ${dy}px)` },
      { transform: "translate(0px, 0px)" },
    ],
    { duration: duration || ANIM_MS, easing: "cubic-bezier(.2,.75,.25,1)" }
  );
  animation.addEventListener("finish", () => {
    piece.style.transform = "";
  });
}

// Slide every piece that changed square between two rendered positions.
// A castling move yields king + rook; a capture slides only the capturer.
function animateBoardTransition(oldFen, newFen) {
  if (!boardAnimationsAllowed() || !oldFen || !newFen || oldFen === newFen) return;
  const board = $("board");
  if (!board) return;
  const moves = diffBoardMoves(oldFen, newFen);
  if (!moves.length || moves.length > 8) return;
  for (const move of moves) {
    const sq = board.querySelector(`.sq[data-square="${move.to}"]`);
    slidePieceElement(sq?.querySelector("svg"), move.from, move.to, ANIM_MS);
  }
}

// Selecting a flagged ply shows the position AFTER the played move with the
// flag arrow (and the best-move arrow) still drawn, and the piece itself slides
// to the destination (same motion as the engine line). "před tahem" in the
// replay returns to fen_before; no ghost overlay is used.
function flagFenAfter(ply) {
  if (!ply?.fen_before || typeof ply.uci !== "string" || ply.uci.length < 4) return null;
  return applyUciToFen(ply.fen_before, ply.uci);
}

function updateEvalBar(ply) {
  const cp = Number(ply?.eval_after_white_cp);
  $("eval-text").textContent = evalText(ply?.eval_after_white_cp);
  const probability = Number(ply?.win_prob_white_after);
  const estimated = !Number.isFinite(probability);
  $("eval-bar").title = estimated
    ? "Odhad šance z hodnocení (win_prob chybí)."
    : "Výška = win_prob z game_full; číslo = White POV hodnocení.";
  const clamped = Number.isFinite(cp) ? Math.max(-1000, Math.min(1000, cp)) : 0;
  const whitePct = Number.isFinite(probability)
    ? probability * 100
    : Number.isFinite(cp)
      ? 50 + (clamped / 1000) * 50
      : 50;
  // No POV flip: white column = White advantage, black column = Black advantage.
  $("eval-white").style.height = Math.max(0, Math.min(100, whitePct)) + "%";
}

function num(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return Number(value).toFixed(digits).replace(".", ",");
}

function moveLabel(ply, mover) {
  const n = Math.ceil(Number(ply) / 2);
  return Number.isFinite(n) ? `${n}${mover === "black" ? "…" : "."}` : "?";
}

// Classic evaluation: always White POV, + = White, - = Black. Mate sentinels
// become M. Never flipped to the player: that is the ACPL convention.
function evalText(whiteCp) {
  if (typeof whiteCp !== "number") return "–";
  if (Math.abs(whiteCp) >= MATE_CP) {
    const mateIn = 10000 - Math.abs(whiteCp);
    return (whiteCp > 0 ? "M" : "−M") + mateIn;
  }
  return (
    (whiteCp >= 0 ? "+" : "−") +
    (Math.abs(whiteCp) / 100).toFixed(2).replace(".", ",")
  );
}

function lossText(cpLoss) {
  const n = Number(cpLoss);
  if (!Number.isFinite(n)) return "–";
  if (n >= MATE_CP) return "mat";
  return (n / 100).toFixed(2).replace(".", ",");
}

function lossValueText(cpLoss) {
  const n = Number(cpLoss);
  if (!Number.isFinite(n)) return "–";
  return n >= MATE_CP ? "mat" : lossText(n) + " p.";
}

function speedFromTc(tc) {
  const match = /^(\d+)\s*\+\s*(\d+)$/.exec(String(tc || "").trim());
  if (!match) return null;
  const minutes = Number(match[1]) / 60 + (Number(match[2]) * 40) / 60;
  if (minutes < 3) return "bullet";
  if (minutes < 8) return "blitz";
  if (minutes < 25) return "rapid";
  return "classical";
}

function speedOf(game) {
  return game.speed || speedFromTc(game.tc) || null;
}

// D51: ACPL is only comparable inside one engine/detector policy.
function provenanceKey(game) {
  if (!game.engine_policy) return null;
  return [
    game.engine_policy,
    game.depth ?? "",
    game.hash_mb ?? "",
    game.threads ?? "",
    game.detector ?? "",
    game.engine_timeouts ?? "",
    game.evaluation_errors ?? "",
  ].join("|");
}

function dateLabel(ts) {
  if (!ts) return "–";
  return new Date(ts).toLocaleString("cs-CZ", {
    day: "numeric",
    month: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function povReliable() {
  return povSource === "url" || povSource === "storage";
}

function setState(message, kind) {
  const box = $("state");
  box.textContent = message;
  box.className = "state-box" + (kind ? " " + kind : "");
  box.hidden = false;
}

function addStateAction(label, onClick) {
  const wrap = document.createElement("div");
  wrap.className = "state-actions";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn";
  button.textContent = label;
  button.addEventListener("click", onClick);
  wrap.append(button);
  $("state").append(wrap);
}

function verdict(result, side) {
  if (!result || !side) return ["", ""];
  if (result === "1/2-1/2" || result === "½-½") return ["remíza", "draw"];
  const won = (side === "white") === (result === "1-0");
  return won ? ["výhra", "win"] : ["prohra", "loss"];
}

function resolvePov(data) {
  if (POV) return POV;
  const source = data.source || {};
  const white = Boolean(source.white?.available);
  const black = Boolean(source.black?.available);
  if (black && !white) {
    povSource = "source";
    return "black";
  }
  if (white && !black) {
    povSource = "source";
    return "white";
  }
  return "white";
}

function renderGameInfo(data) {
  const box = $("game-info");
  box.textContent = "";
  const game = data.game || {};
  const title = document.createElement("b");
  title.className = "game-info-title";
  title.textContent = "Detail hry";
  const meta = document.createElement("span");
  meta.className = "game-info-meta";
  const speed = speedOf(game);
  meta.textContent = [
    game.eco,
    game.tc,
    SPEED_LABEL[speed],
    game.date,
    game.result,
  ]
    .filter(Boolean)
    .join(" · ");
  box.append(title, meta);
  const matches = Array.isArray(game.repertoire_matches) ? game.repertoire_matches : [];
  for (const match of matches) {
    const note = document.createElement("span");
    note.className = "gambit-info";
    note.dataset.gambitId = match.id || "";
    note.textContent = `Gambit: ${gambitMoveText(match)} · tah je kniha, ne chyba`;
    note.title =
      [match.strategic_idea_cs, match.common_pitfall_cs ? `Pozor: ${match.common_pitfall_cs}` : ""]
        .filter(Boolean)
        .join("\n") || match.name_cs;
    box.append(note);
  }
  box.title = [game.white, game.black].filter(Boolean).join(" vs ");
}

function renderHero(data) {
  const game = data.game || {};
  $("gid").textContent = game.id || gameId;
  $("game-opening").textContent = game.opening || "Neznámé zahájení";
  $("players").textContent = "";
  const white = document.createElement("b");
  white.textContent = game.white || "?";
  const black = document.createElement("b");
  black.textContent = game.black || "?";
  $("players").append(white, " (bílý) vs ", black, " (černý)");

  const [label, kind] = verdict(game.result, POV);
  const result = $("result");
  result.textContent = game.result ? `${game.result}${label ? " · " + label : ""}` : "?";
  result.className = "pill" + (kind ? " " + kind : "");

  const pov = $("pov-pill");
  const povLabel = POV === "white" ? "bílého" : "černého";
  pov.textContent =
    "perspektiva " + povLabel + (povSource === "default" ? " (výchozí)" : "");
  pov.title =
    povSource === "url"
      ? "Podle orientace desky v prohlížeči při analýze."
      : povSource === "storage"
        ? "Podle strany zaznamenané při analýze."
        : povSource === "source"
          ? "Určeno podle jediné dostupné analýzy; skutečnou stranu hráče nešlo ověřit."
          : "Orientace desky nebyla známá; křivka je z pohledu bílého.";

  const meta = $("meta");
  meta.textContent = "";
  const speed = speedOf(game);
  const bits = [
    game.eco,
    game.tc,
    speed ? SPEED_LABEL[speed] : null,
    game.date,
  ].filter(Boolean);
  if (bits.length) meta.append(bits.join(" · "));
  if (game.url) {
    if (bits.length) meta.append(" · ");
    const link = document.createElement("a");
    link.href = game.url;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = "Lichess ↗";
    meta.append(link);
  }
  $("legend-note").textContent =
    "plný kruh = bílý, kroužek = černý · nahoře = vyšší šance na výhru (" +
    (POV === "white" ? "bílý" : "černý") +
    ")";
  $("chart").setAttribute(
    "aria-label",
    `Vývoj pravděpodobnosti výhry v průběhu hry z perspektivy ${povLabel}; ` +
      "markery označují závažnost chyby a hráče (plný kruh bílý, kroužek černý)"
  );
}

const QUALITY_CLASSES = new Set(["best", "good", "inaccuracy", "mistake", "blunder"]);

function qualityCountsForPov(data) {
  const counts = {
    best: 0,
    good: 0,
    inaccuracy: 0,
    mistake: 0,
    blunder: 0,
    total: 0,
    share: null,
  };
  for (const ply of data?.plies || []) {
    if (ply.mover_color !== POV || ply.analyzed !== true || isBookPly(ply)) continue;
    const cls = ply.class;
    if (!QUALITY_CLASSES.has(cls)) continue;
    counts[cls] += 1;
    counts.total += 1;
  }
  if (counts.total) counts.share = (counts.best + counts.good) / counts.total;
  return counts;
}

function qualityShareText(share) {
  if (share === null || share === undefined || !Number.isFinite(Number(share))) return "–";
  return `${num(Number(share) * 100, 1)} %`;
}

function renderQualityForGame(data) {
  const q = qualityCountsForPov(data);
  const value = qualityShareText(q.share);
  const sub = q.total
    ? `best ${q.best} · good ${q.good} · ${q.total} tahů`
    : "žádné měřené tahy";
  const title =
    "Kvalita tahů = podíl tahů best + good na všech měřených tazích hráče " +
    "(stejná definice jako v toastu; gambitové book tahy se nepočítají).";
  for (const [id, subId] of [
    ["hero-quality-game", "hero-quality-game-sub"],
    ["quality-game", "quality-game-sub"],
  ]) {
    const valueNode = $(id);
    const subNode = $(subId);
    if (valueNode) {
      valueNode.textContent = value;
      valueNode.title = title;
    }
    if (subNode) subNode.textContent = sub;
  }
  return q;
}

function renderFlowSummary(data) {
  const node = $("flow-summary");
  if (!node) return;
  const game = data?.game || {};
  const q = qualityCountsForPov(data);
  const eco = game.eco ? `${game.eco} · ` : "";
  const opening = game.opening || "Otevírání neuvedeno";
  const quality = q.total
    ? `kvalita tahů ${qualityShareText(q.share)} (best ${q.best} · good ${q.good})`
    : "kvalita tahů –";
  node.textContent = `${eco}${opening} · ${quality}`;
  node.title = node.textContent;
}

function qualityAggregate(rows) {
  const shares = (rows || [])
    .map((game) => Number(game.quality_share))
    .filter((value) => Number.isFinite(value) && value >= 0 && value <= 1);
  if (!shares.length) return { share: null, n: 0, trend: null };
  const mean = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
  const recent = shares.slice(-5);
  const previous = shares.slice(-10, -5);
  const trend =
    recent.length >= 2 && previous.length >= 2 ? mean(recent) - mean(previous) : null;
  return { share: mean(shares), n: shares.length, trend };
}

function renderQualityAggregate(rows) {
  const stats = qualityAggregate(rows);
  const value = qualityShareText(stats.share);
  let sub = "žádná hra s kvalitou tahů";
  let kind = "";
  if (stats.n) {
    sub = `aritmetický průměr ${stats.n} her`;
    if (stats.trend === null) {
      sub += " · trend: málo dat";
    } else {
      const delta = Math.abs(stats.trend) * 100;
      sub += ` · trend ${stats.trend >= 0 ? "+" : "-"}${num(delta, 1)} p.b. (5 vs 5)`;
      kind = stats.trend > 0 ? "good" : stats.trend < 0 ? "bad" : "";
    }
  }
  for (const [id, subId] of [
    ["hero-quality-agg", "hero-quality-agg-sub"],
    ["quality-agg", "quality-agg-sub"],
  ]) {
    const valueNode = $(id);
    const subNode = $(subId);
    if (valueNode) {
      valueNode.textContent = value;
      valueNode.className =
        (id.startsWith("hero-") ? "hero-stat-value" : "stat-value") +
        (kind ? " " + kind : "");
      valueNode.title =
        "Dlouhodobá kvalita tahů = aritmetický průměr quality_share přes hry " +
        "s dostupnou kvalitou (každá hra má stejnou váhu; trend = posledních 5 vs předchozích 5).";
    }
    if (subNode) subNode.textContent = sub;
  }
}

function effectiveAcplForPov(data) {
  const source = data.source || {};
  const own = source[POV] || {};
  const matches = Array.isArray(data.game?.repertoire_matches)
    ? data.game.repertoire_matches
    : [];
  const bookPlies = new Set(
    matches.filter((match) => match.side === POV).map((match) => Number(match.gambit_ply))
  );
  if (!own.available || !bookPlies.size) {
    return { acpl: own.acpl, moves: own.moves_measured, adjusted: false };
  }
  const measured = (data.plies || []).filter(
    (ply) =>
      ply.mover_color === POV &&
      ply.analyzed === true &&
      typeof ply.cp_loss === "number" &&
      Number.isFinite(ply.cp_loss) &&
      !bookPlies.has(Number(ply.ply))
  );
  if (!measured.length) {
    return { acpl: own.acpl, moves: own.moves_measured, adjusted: false };
  }
  const acpl = measured.reduce((sum, ply) => sum + Number(ply.cp_loss), 0) / measured.length;
  return { acpl, moves: measured.length, adjusted: true };
}

function renderGameStat(data) {
  const source = data.source || {};
  const own = source[POV] || {};
  const other = source[POV === "white" ? "black" : "white"] || {};
  if (own.available) {
    const effective = effectiveAcplForPov(data);
    $("game-eval").textContent = "ACPL " + num(effective.acpl);
    $("game-eval").title = effective.adjusted
      ? "ACPL bez gambitového tahu z knihy (stejné pravidlo jako gambitová KB)."
      : "Průměrná ztráta centipawnů na měřený tah.";
    $("hero-game").textContent = num(effective.acpl);
    const plies = data.plies || [];
    const last = plies.length ? plies[plies.length - 1] : null;
    const final = last ? evalText(last.eval_after_white_cp) : "–";
    const sub =
      `${effective.moves ?? "?"} tahů` +
      (effective.adjusted ? " (bez gambitu)" : "") +
      ` · konečné ${final}`;
    $("game-sub").textContent = sub;
    $("hero-game-sub").textContent = sub;
    return;
  }
  $("game-eval").textContent = "–";
  $("hero-game").textContent = "–";
  const none = other.available
    ? `chybí analýza ${POV === "white" ? "bílého" : "černého"}`
    : "žádná analýza";
  $("game-sub").textContent = none;
  $("hero-game-sub").textContent = none;
}

function tally(rows) {
  const out = { total: rows.length, known: 0, win: 0, loss: 0, draw: 0, unknown: 0 };
  for (const row of rows) {
    if (!row.side || !row.result) {
      out.unknown += 1;
      continue;
    }
    out.known += 1;
    if (row.result === "1/2-1/2" || row.result === "½-½") out.draw += 1;
    else if ((row.side === "white") === (row.result === "1-0")) out.win += 1;
    else out.loss += 1;
  }
  return out;
}

function record(t) {
  return `${t.win}–${t.loss}–${t.draw}`;
}

function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[mid]
    : (sorted[mid - 1] + sorted[mid]) / 2;
}

function acplSeries(rows) {
  return rows
    .filter(
      (game) =>
        ["white", "black"].includes(game.side) &&
        Number.isFinite(Number(game.acpl))
    )
    .map((game) => ({
      acpl: Number(game.acpl),
      ts: Number(game.ts) || 0,
      provenance: provenanceKey(game),
      mate: Number(game.mate_flags) || 0,
    }))
    .sort((a, b) => a.ts - b.ts);
}

function computeAcpl(rows) {
  const series = acplSeries(rows);
  const mateCount = series.filter((point) => point.mate > 0).length;
  const policies = new Set(series.map((point) => point.provenance).filter(Boolean));
  const missing = series.filter((point) => !point.provenance).length;
  return {
    series,
    mateCount,
    policies,
    missing,
    comparable: Boolean(series.length) && !missing && policies.size <= 1,
    clean: series.filter((point) => !point.mate),
  };
}

function drawAcplSpark(series) {
  const svg = $("acpl-spark");
  svg.textContent = "";
  const pts = series.slice(-12);
  if (pts.length < 2) return;
  const W = 240;
  const H = 46;
  const P = 4;
  const values = pts.map((point) => point.acpl);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const x = (index) => P + (index / (pts.length - 1)) * (W - 2 * P);
  const y = (value) => H - P - ((value - lo) / span) * (H - 2 * P);
  const line = pts
    .map((point, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(point.acpl).toFixed(1)}`)
    .join(" ");
  svg.append(
    el("path", {
      d: line,
      fill: "none",
      stroke: "#8fd39a",
      "stroke-width": 1.6,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    })
  );
  svg.append(
    el("circle", {
      cx: x(pts.length - 1),
      cy: y(pts[pts.length - 1].acpl),
      r: 2.6,
      fill: "#8fd39a",
    })
  );
}

async function renderTally() {
  const setHero = (key, value, sub, kind) => {
    const node = $("hero-" + key);
    if (node) {
      node.textContent = value;
      node.className = "hero-stat-value" + (kind ? " " + kind : "");
    }
    const subNode = $("hero-" + key + "-sub");
    if (subNode) subNode.textContent = sub;
  };

  let games = [];
  let sessionStart = null;
  let cumulativeStart = null;
  try {
    const stored = await chrome.storage.local.get({
      games: [],
      sessionStart: null,
      cumulativeStart: null,
    });
    games = stored.games || [];
    sessionStart = stored.sessionStart || null;
    cumulativeStart = stored.cumulativeStart || null;
  } catch (error) {
    $("cum-sub").textContent = "historii nelze načíst";
    setHero("cum", "–", "historii nelze načíst");
    return;
  }

  if (speedFilter !== "all") {
    games = games.filter((game) => speedOf(game) === speedFilter);
  }

  const cumRows = cumulativeStart
    ? games.filter((game) => (game.ts || 0) >= cumulativeStart)
    : games;
  const firstTs = games.reduce(
    (min, game) => (game.ts ? Math.min(min, game.ts) : min),
    Infinity
  );
  const cumFrom = cumulativeStart || (Number.isFinite(firstTs) ? firstTs : null);
  LAST_ROWS = cumRows;
  LAST_ACPL = computeAcpl(cumRows);
  renderQualityAggregate(cumRows);
  $("cross-count").textContent = `(n=${cumRows.length})`;
  const cum = tally(cumRows);
  const cumSub =
    `${cumRows.length} her · od ${cumFrom ? dateLabel(cumFrom) : "začátku"}` +
    (cum.unknown ? ` · ${cum.unknown} bez strany` : "");
  $("cum").textContent = cum.known ? record(cum) : "–";
  $("cum-sub").textContent = cumSub;
  setHero("cum", cum.known ? record(cum) : "–", cumSub);

  if (sessionStart) {
    const rows = games.filter((game) => (game.ts || 0) >= sessionStart);
    const ses = tally(rows);
    const sesSub =
      `od ${dateLabel(sessionStart)} · ${rows.length} her` +
      (ses.unknown ? ` · ${ses.unknown} bez strany` : "");
    $("ses").textContent = ses.known ? record(ses) : "–";
    $("ses-sub").textContent = sesSub;
    setHero("session", ses.known ? record(ses) : "–", sesSub);
    $("session-end").disabled = false;
  } else {
    $("ses").textContent = "–";
    $("ses-sub").textContent = "neběží — začni tlačítkem";
    setHero("session", "–", "neběží — začni tlačítkem");
    $("session-end").disabled = true;
  }

  const series = LAST_ACPL.series;
  const agg = $("acpl-agg");
  const spark = $("acpl-spark");
  if (!series.length) {
    agg.textContent = "–";
    agg.className = "stat-value";
    $("acpl-sub").textContent = "žádná hra se známou stranou";
    setHero("acpl", "–", "žádná hra se známou stranou");
    spark.textContent = "";
    return;
  }

  const mateCount = LAST_ACPL.mateCount;
  if (LAST_ACPL.missing || LAST_ACPL.policies.size > 1) {
    // D51: never rank or trend across different K0 policies or unknown provenance.
    agg.textContent = "–";
    agg.className = "stat-value";
    const sub =
      `ne porovnatelné · ${LAST_ACPL.policies.size || 1} engine politika` +
      (LAST_ACPL.missing ? ` · ${LAST_ACPL.missing} bez provenance` : "") +
      (mateCount ? ` · ${mateCount} matová hra` : "");
    $("acpl-sub").textContent = sub;
    setHero("acpl", "–", sub);
    spark.textContent = "";
    return;
  }

  const clean = LAST_ACPL.clean;
  if (!clean.length) {
    agg.textContent = "–";
    agg.className = "stat-value";
    const sub = `jen matové hry (${mateCount}) · ACPL neporovnatelný`;
    $("acpl-sub").textContent = sub;
    setHero("acpl", "–", sub);
    spark.textContent = "";
    return;
  }
  const values = clean.map((point) => point.acpl);
  const recent = values.slice(-5);
  const previous = values.slice(-10, -5);
  agg.textContent = num(median(values));
  let sub = `medián · ${values.length} her`;
  if (mateCount) sub += ` · ${mateCount} matových odděleno`;
  let kind = "";
  if (previous.length >= 2 && recent.length >= 2) {
    const delta = median(recent) - median(previous);
    sub +=
      ` · trend ${delta >= 0 ? "+" : "−"}${num(Math.abs(delta))}` +
      ` (${recent.length} vs ${previous.length})`;
    kind = delta <= 0 ? "good" : "bad";
  } else {
    sub += " · trend: málo dat";
  }
  agg.className = "stat-value" + (kind ? " " + kind : "");
  $("acpl-sub").textContent = sub;
  setHero("acpl", agg.textContent, sub, kind);
  drawAcplSpark(clean);
}

function aggRow(name, value, sub, ratio) {
  const row = document.createElement("div");
  row.className = "agg-row";
  const label = document.createElement("span");
  label.className = "agg-name";
  label.textContent = name;
  const bar = document.createElement("div");
  bar.className = "agg-bar";
  const fill = document.createElement("i");
  fill.style.width = Number.isFinite(ratio)
    ? Math.max(2, Math.min(100, ratio * 100)) + "%"
    : "0%";
  bar.append(fill);
  const val = document.createElement("b");
  val.className = "agg-value";
  val.textContent = value;
  const detail = document.createElement("span");
  detail.className = "agg-sub";
  detail.textContent = sub;
  row.append(label, bar, val, detail);
  return row;
}

const PHASE_LABEL = {
  opening: "zahájení",
  middlegame: "střední hra",
  endgame: "koncovka",
};

function renderPhases() {
  const box = $("phase-list");
  box.textContent = "";
  const rows = LAST_ROWS.filter(
    (game) => game.phases_full && typeof game.phases_full === "object"
  );
  if (!rows.length) {
    box.textContent = "Fázová data nejsou v historii (starší analýzy).";
    $("phase-note").textContent = "";
    return;
  }
  const stats = {};
  for (const key of Object.keys(PHASE_LABEL)) {
    let sum = 0;
    let moves = 0;
    let flags = 0;
    let games = 0;
    for (const game of rows) {
      const phase = game.phases_full[key];
      if (!phase) continue;
      const acpl = Number(phase.acpl);
      if (!Number.isFinite(acpl)) continue;
      sum += acpl * (Number(phase.moves) || 1);
      moves += Number(phase.moves) || 1;
      flags += Number(phase.flagged) || 0;
      games += 1;
    }
    stats[key] = {
      acpl: moves ? sum / moves : null,
      moves,
      flags,
      games,
    };
  }
  const capped = Object.values(stats)
    .map((item) => Math.min(Number(item.acpl) || 0, 200))
    .filter((value) => value > 0);
  const max = Math.max(60, ...capped);
  const comparable = Boolean(LAST_ACPL?.comparable);
  $("phase-note").textContent = comparable
    ? "ACPL vážený počtem tahů"
    : "provenance neporovnatelná — jen počty";
  for (const [key, label] of Object.entries(PHASE_LABEL)) {
    const item = stats[key];
    const value = comparable && item.acpl !== null ? num(item.acpl) : "–";
    const ratio = comparable && item.acpl !== null ? Math.min(item.acpl, 200) / max : NaN;
    const sub = `${item.games} her · ${item.moves} tahů · ${item.flags} flagů`;
    box.append(aggRow(label, value, sub, ratio));
  }
}

function gameCount(n) {
  if (n === 1) return "1 hra";
  if (n >= 2 && n <= 4) return `${n} hry`;
  return `${n} her`;
}

function openingInfo(game) {
  const opening = (game.opening || "").trim();
  const match = /^([A-Z]\d{2})\b/i.exec(opening);
  const eco = String(game.eco || (match ? match[1] : "") || "?").trim().toUpperCase();
  const name = opening.replace(/^[A-Z]\d{2}\s*/i, "").trim() || opening || eco;
  return { eco, name };
}

function openingList(rows) {
  const groups = new Map();
  for (const row of rows) {
    const { eco, name } = openingInfo(row);
    if (!groups.has(eco)) groups.set(eco, { eco, name, rows: [] });
    const group = groups.get(eco);
    if ((!group.name || group.name === group.eco) && name) group.name = name;
    group.rows.push(row);
  }
  return [...groups.values()].sort(
    (a, b) => b.rows.length - a.rows.length || a.eco.localeCompare(b.eco)
  );
}

// One ECO row with the win/draw/loss frequency bar; shared by session and DB.
function ecoRow(label, value, sub, tally, count, max) {
  const row = aggRow(label, value, sub, max ? count / max : NaN);
  row.classList.add("eco-row");
  const bar = row.querySelector(".agg-bar");
  if (bar) {
    bar.className = "eco-bar";
    bar.textContent = "";
    bar.setAttribute("role", "img");
    bar.setAttribute(
      "aria-label",
      `${count}× hráno · výhry ${tally.win}, remízy ${tally.draw}, prohry ${tally.loss}` +
        (tally.unknown ? `, neurčeno ${tally.unknown}` : "")
    );
    for (const key of ["win", "draw", "loss", "unknown"]) {
      const amount = tally[key] || 0;
      if (!amount) continue;
      const segment = document.createElement("i");
      segment.className = "seg-" + key;
      segment.style.width = max ? (amount / max) * 100 + "%" : "0%";
      bar.append(segment);
    }
  }
  row.title = `${label} · ${count} her · ${sub}`;
  return row;
}

function renderOpenings() {
  const box = $("opening-list");
  box.textContent = "";
  // Long-term view comes from SQLite and survives session resets / the 200-row
  // storage cap. Fetch independently of the session rows (also when none).
  loadDbOpenings();
  const rows = LAST_ROWS.filter(
    (row) => row.side && row.result && (row.eco || row.opening)
  );
  if (!rows.length) {
    box.textContent = "Zatím žádná hra se známou stranou, výsledkem a zahájením.";
    $("opening-note").textContent = "";
    return;
  }
  const total = LAST_ROWS.length;
  const comparable = Boolean(LAST_ACPL?.comparable);
  $("opening-note").textContent = comparable
    ? `všechna zahájení · frekvence z ${total} her · bilance z mé perspektivy`
    : `všechna zahájení · frekvence z ${total} her · jen bilance`;
  const viewpoints = [
    {
      title: "Já (bílý) — zahájení určuji já",
      note: "moje hry, kdy jsem měl bílého",
      rows: rows.filter((row) => row.side === "white"),
    },
    {
      title: "Soupeř (bílý) — zahájení určuje soupeř",
      note: "moje hry, kdy jsem měl černého",
      rows: rows.filter((row) => row.side === "black"),
    },
  ];
  const prepared = viewpoints.map((view) => {
    const list = openingList(view.rows);
    const max = list.reduce((top, group) => Math.max(top, group.rows.length), 0);
    return { view, list, max };
  });
  const wrap = document.createElement("div");
  wrap.className = "opening-groups";
  for (const { view, list, max } of prepared) {
    const group = document.createElement("section");
    group.className = "opening-group";
    const head = document.createElement("div");
    head.className = "opening-group-head";
    const title = document.createElement("h3");
    title.className = "opening-group-title";
    title.textContent = view.title;
    const note = document.createElement("span");
    note.className = "opening-group-note";
    note.textContent = view.rows.length
      ? `${gameCount(view.rows.length)} · ${view.note}`
      : `žádná hra (${view.note})`;
    head.append(title, note);
    group.append(head);
    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "opening-group-note";
      empty.textContent = "V této perspektivě zatím žádné hry.";
      group.append(empty);
    }
    for (const item of list) {
      const count = item.rows.length;
      const share = view.rows.length
        ? Math.round((count / view.rows.length) * 100)
        : 0;
      const overall = total ? Math.round((count / total) * 100) : 0;
      const t = tally(item.rows);
      const bits = [`bilance V–P–R ${t.known ? record(t) : "–"}`];
      if (overall !== share) bits.push(`${overall} % všech her`);
      if (comparable) {
        const values = item.rows
          .filter((game) => !(Number(game.mate_flags) > 0))
          .map((game) => Number(game.acpl))
          .filter((value) => Number.isFinite(value));
        if (values.length) bits.push(`medián ACPL ${num(median(values))}`);
      }
      const sub = bits.join(" · ");
      const value = `${count}× · ${share} %`;
      const row = ecoRow(`${item.eco} ${item.name}`.trim(), value, sub, t, count, max);
      group.append(row);
    }
    wrap.append(group);
  }
  box.append(wrap);
}

let dbOpeningsSeq = 0;
async function loadDbOpenings() {
  const seq = ++dbOpeningsSeq;
  let response;
  try {
    response = await chrome.runtime.sendMessage({
      type: "analyticsOpenings",
      speed: speedFilter !== "all" ? speedFilter : undefined,
      limit: 80,
    });
  } catch (error) {
    return; // bridge offline: session view stays usable
  }
  if (seq !== dbOpeningsSeq || !response?.ok) return;
  const rows = response.data?.openings || [];
  if (!rows.length) return;
  const box = $("opening-list");
  if (!box) return;

  const note = document.createElement("p");
  note.className = "opening-db-note";
  note.textContent =
    "Dlouhodobě z analytics.db · přetrvává po resetu session · bilance z analyzované strany";
  box.append(note);

  const wrap = document.createElement("div");
  wrap.className = "opening-groups opening-groups--db";
  for (const color of ["white", "black"]) {
    const items = rows.filter((row) => row.color === color);
    if (!items.length) continue;
    const group = document.createElement("section");
    group.className = "opening-group";
    const head = document.createElement("div");
    head.className = "opening-group-head";
    const title = document.createElement("h3");
    title.className = "opening-group-title";
    title.textContent = `DB · ${color === "white" ? "bílý" : "černý"}`;
    const meta = document.createElement("span");
    meta.className = "opening-group-note";
    meta.textContent = `${gameCount(items.reduce((sum, row) => sum + row.games, 0))} · ${items.length} zahájení`;
    head.append(title, meta);
    group.append(head);
    const max = items.reduce((top, row) => Math.max(top, row.games), 0);
    for (const item of items) {
      const sub =
        `bilance V–P–R ${item.win}–${item.loss}–${item.draw}` +
        (item.unknown ? ` · ${item.unknown} bez výsledku` : "") +
        (item.median_acpl !== null && item.median_acpl !== undefined
          ? ` · medián ACPL ${num(item.median_acpl)}`
          : " · ACPL jen s maty");
      group.append(
        ecoRow(
          `${item.eco} ${item.name}`.trim(),
          `${item.games}×`,
          sub,
          { win: item.win, draw: item.draw, loss: item.loss, unknown: item.unknown },
          item.games,
          max
        )
      );
    }
    wrap.append(group);
  }
  box.append(wrap);
}

function renderDifferential() {
  const box = $("diff-list");
  box.textContent = "";
  const all = LAST_ROWS.filter(
    (game) => game.side && game.flags_by_color && Object.keys(game.flags_by_color).length
  );
  const rows = all.filter(
    (game) => Object.keys(game.flags_by_color).length >= 2
  );
  if (!all.length) {
    box.textContent = "Historie neobsahuje počty chyb podle barev.";
    $("diff-note").textContent = "";
    return;
  }
  const both = rows.length > 0;
  $("diff-note").textContent = both
    ? rows.length < 5
      ? `N=${rows.length} — pod prahem 5 her, orientační`
      : `${rows.length} her s oběma barvami`
    : "soupeř neanalyzován — jen vlastní chyby";
  const totals = { blunder: [0, 0], mistake: [0, 0], inaccuracy: [0, 0] };
  for (const game of both ? rows : all) {
    const mine = game.flags_by_color[game.side]?.flags || {};
    const otherSide = game.side === "white" ? "black" : "white";
    const theirs = game.flags_by_color[otherSide]?.flags || {};
    for (const key of Object.keys(totals)) {
      totals[key][0] += Number(mine[key]) || 0;
      totals[key][1] += Number(theirs[key]) || 0;
    }
  }
  const labels = {
    blunder: "hrubé chyby",
    mistake: "chyby",
    inaccuracy: "nepřesnosti",
  };
  for (const [key, label] of Object.entries(labels)) {
    const [mine, theirs] = totals[key];
    const diff = mine - theirs;
    const value = both
      ? `${diff >= 0 ? "+" : "−"}${Math.abs(diff)}`
      : String(mine);
    const sub = both
      ? `moje ${mine} · soupeř ${theirs}`
      : `moje ${mine} · soupeř neanalyzován`;
    box.append(aggRow(label, value, sub, NaN));
  }
}

function renderAggregates() {
  renderPhases();
  renderOpenings();
  renderDifferential();
}

function renderSwings(data) {
  const box = $("swing-list");
  box.textContent = "";
  const miniBox = $("swing-boards");
  miniBox.textContent = "";
  const matePlies = new Set();
  const record = LAST_ROWS.find((game) => game.id === (data.game?.id || gameId));
  for (const ply of record?.mate_plies || []) matePlies.add(Number(ply));
  const plies = data.plies || [];
  const swings = plies
    .filter((ply) => !isBookPly(ply))
    .map((ply) => {
      const before = Number(ply.win_prob_white_before);
      const after = Number(ply.win_prob_white_after);
      if (!Number.isFinite(before) || !Number.isFinite(after)) return null;
      const delta = after - before;
      // 0.1 on this pipeline's win_prob scale (10 p.b.), not lila's 0.1 on chances.
      if (Math.abs(delta) <= 0.1) return null;
      return {
        ply,
        magnitude: Math.abs(delta),
        mine: ply.mover_color === POV,
        gain: POV === "black" ? -delta : delta,
      };
    })
    .filter(Boolean)
    .sort((a, b) => b.magnitude - a.magnitude)
    .slice(0, 5);
  $("swing-note").textContent =
    `D43 hypotéza · práh 10 p.b. · n=${swings.length}`;
  if (!swings.length) {
    box.textContent = "Žádné výrazné zlomy (nad 10 procentních bodů).";
    return;
  }
  for (const swing of swings) {
    const ply = swing.ply;
    const label = `${moveLabel(ply.ply, ply.mover_color)} ${ply.san || ply.uci || "?"}`;
    const value = `${Math.round(swing.magnitude * 100)} p.b.`;
    const good = swing.gain >= 0;
    const actor = swing.mine
      ? good
        ? "tvůj dobrý tah"
        : "tvá chyba"
      : good
        ? "soupeřova chyba"
        : "soupeřův dobrý tah";
    const sub =
      `${actor}${matePlies.has(Number(ply.ply)) ? " · matová situace" : ""} · ` +
      `${CLASS_LABEL[ply.class] || "tah"}`;
    box.append(aggRow(label, value, sub, NaN));
  }
  for (const swing of swings) {
    const ply = swing.ply;
    const color = ply.mover_color || "";
    const card = document.createElement("div");
    card.className = "swing-card";
    card.dataset.mover = color;
    card.dataset.class = ply.class || "";
    card.setAttribute("role", "group");
    const label = document.createElement("span");
    label.className = "swing-card-label";
    label.textContent = `${moveLabel(ply.ply, color)} ${ply.san || ply.uci || "?"}`;
    const side = document.createElement("span");
    side.className = "swing-side";
    side.textContent =
      `${swing.mine ? "moje" : "soupeř"} · ${color === "white" ? "bílý" : "černý"}` +
      (CLASS_LABEL[ply.class] ? ` · ${CLASS_LABEL[ply.class]}` : "");
    const value = document.createElement("span");
    value.className = "swing-card-value";
    value.textContent = `${Math.round(swing.magnitude * 100)} p.b.`;
    const mini = document.createElement("div");
    mini.className = "mini-board";
    mini.setAttribute("role", "img");
    mini.setAttribute(
      "aria-label",
      `Pozice před tahem ${label.textContent}, zahrál ${color === "white" ? "bílý" : "černý"}`
    );
    const pvMoves = Array.isArray(ply.best_pv) ? ply.best_pv : [];
    const pvPreview = document.createElement("span");
    pvPreview.className = "swing-pv";
    if (pvMoves.length) {
      pvPreview.textContent = pvMoves.join(" ");
      pvPreview.title = `Nejlepší linie enginu: ${pvMoves.join(" ")}`;
    } else {
      pvPreview.textContent = "PV není v datech";
    }
    const actions = document.createElement("div");
    actions.className = "swing-actions";
    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "swing-act";
    openBtn.textContent = "Zobrazit";
    openBtn.title = `Zobrazit tah ${label.textContent} na hlavní desce`;
    openBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      select(ply, { reveal: true });
    });
    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "swing-act swing-play";
    playBtn.textContent = "Přehrát linii";
    playBtn.disabled = pvMoves.length === 0;
    playBtn.title = pvMoves.length
      ? `Přehrát nejlepší linii enginu: ${pvMoves.join(" ")}`
      : "PV linie není v datech timeline (engine_lines chybí)";
    playBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!pvMoves.length) return;
      select(ply, { reveal: true });
      startPvPlayback();
    });
    actions.append(openBtn, playBtn);
    card.append(label, side, value, mini, pvPreview, actions);
    card.setAttribute(
      "aria-label",
      `${label.textContent}, zlom ${value.textContent}, ${side.textContent}`
    );
    card.addEventListener("click", () => select(ply, { reveal: true }));
    miniBox.append(card);
    renderBoard(ply.fen_before, ply, mini);
  }

  const note = $("note");
  note.textContent +=
    " Matové situace jsou označeny z karty; `game_full` 1.0 neobsahuje `mate_missed`, proto nerozlišujeme nevyužitý mat.";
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
    .map(([ply, probability]) => ({
      ply,
      probability: POV === "black" ? 1 - probability : probability,
    }));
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

  // The SVG viewBox matches the rendered pixel width, so 12.5px axis labels
  // stay 12.5px on narrow phones as well as next to a 520px board.
  const hostW = Math.round(svg.clientWidth || svg.parentElement?.clientWidth || 780);
  const W = Math.max(320, Math.min(1200, hostW));
  const H = 360;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const L = 52;
  const R = 16;
  const T = 34;
  const B = 44;
  const plotW = W - L - R;
  const plotH = H - T - B;
  const maxPly = Math.max(
    Number(data.plies_total) || 0,
    plies.length ? plies[plies.length - 1].ply : 0,
    1
  );
  const x = (ply) => L + (ply / maxPly) * plotW;
  const y = (probability) => T + (1 - probability) * plotH;
  CHART_X.clear();

  const defs = el("defs");
  const gradient = el("linearGradient", {
    id: "flow-area",
    x1: "0",
    y1: "0",
    x2: "0",
    y2: "1",
  });
  gradient.append(
    el("stop", { offset: "0%", "stop-color": "#8fd39a", "stop-opacity": 0.25 }),
    el("stop", { offset: "100%", "stop-color": "#8fd39a", "stop-opacity": 0.02 })
  );
  defs.append(gradient);
  svg.append(defs);

  const axis = el("text", {
    x: L,
    y: 18,
    fill: "#8b959d",
    "font-size": 12,
    "letter-spacing": "0.08em",
  });
  axis.textContent = "PRAVDĚPODOBNOST VÝHRY [%]";
  svg.append(axis);

  for (const value of [0, 0.25, 0.5, 0.75, 1]) {
    svg.append(
      el("line", {
        x1: L,
        x2: W - R,
        y1: y(value),
        y2: y(value),
        stroke: value === 0.5 ? "#3f4a53" : value === 0 ? "#2c343b" : "#20272d",
        "stroke-width": 1,
        "stroke-dasharray": value === 0.5 ? "4 5" : "",
      })
    );
    const label = el("text", {
      x: L - 8,
      y: y(value) + 4,
      fill: "#8b959d",
      "text-anchor": "end",
      "font-size": 12.5,
    });
    label.textContent = Math.round(value * 100) + " %";
    svg.append(label);
  }

  const line = pts
    .map(
      (p, index) =>
        `${index ? "L" : "M"}${x(p.ply).toFixed(1)},${y(p.probability).toFixed(1)}`
    )
    .join(" ");
  const baseline = y(0).toFixed(1);
  const lastX = x(pts[pts.length - 1].ply).toFixed(1);
  const firstX = x(pts[0].ply).toFixed(1);
  svg.append(
    el("path", {
      d: `${line} L${lastX},${baseline} L${firstX},${baseline} Z`,
      fill: "url(#flow-area)",
    })
  );
  svg.append(
    el("path", {
      d: line,
      fill: "none",
      stroke: "#dbe7dd",
      "stroke-width": 2.4,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    })
  );

  const moveStep = maxPly <= 40 ? 5 : maxPly <= 80 ? 10 : maxPly <= 160 ? 20 : 40;
  for (let move = moveStep; move * 2 <= maxPly; move += moveStep) {
    const tickX = x(move * 2);
    svg.append(
      el("line", {
        x1: tickX,
        x2: tickX,
        y1: H - B,
        y2: H - B + 4,
        stroke: "#333d45",
        "stroke-width": 1,
      })
    );
    const tick = el("text", {
      x: tickX,
      y: H - B + 20,
      fill: "#8b959d",
      "text-anchor": "middle",
      "font-size": 12.5,
    });
    tick.textContent = String(move);
    svg.append(tick);
  }
  const xAxis = el("text", {
    x: W - R,
    y: H - 10,
    fill: "#8b959d",
    "text-anchor": "end",
    "font-size": 12,
  });
  xAxis.textContent = "tah";
  svg.append(xAxis);

  svg.append(
    el("line", {
      class: "chart-guide",
      x1: 0,
      x2: 0,
      y1: T,
      y2: H - B,
      visibility: "hidden",
    })
  );
  CHART_GUIDE = svg.querySelector(".chart-guide");

  const byPly = new Map(plies.map((ply) => [ply.ply, ply]));
  const spacing = plotW / maxPly;
  // No glyphs inside the markers: at chart scale they are unreadable. Colour
  // carries severity; radius follows the chart scale so dots stay proportionate.
  const r = Math.max(6, Math.min(12, spacing * 0.62));
  for (const p of pts) {
    const ply = byPly.get(p.ply);
    const book = isBookPly(ply);
    const color = book ? BOOK_ARROW_COLOR : CLASS_COLOR[ply?.class];
    if (!color || !ply) continue;
    const whiteMover = ply.mover_color === "white";
    const cx = x(p.ply);
    const cy = Math.max(T + r + 2, Math.min(H - B - r - 2, y(p.probability)));
    CHART_X.set(Number(p.ply), cx);
    const dot = el("g", {
      "data-ply": p.ply,
      "data-mover": ply.mover_color || "",
      "data-class": book ? "book" : ply.class || "",
      tabindex: 0,
      role: "button",
      "aria-pressed": "false",
    });
    dot.append(
      el("circle", {
        class: "marker-halo",
        cx,
        cy,
        r: r + 5.5,
        "aria-hidden": "true",
      })
    );
    if (whiteMover) {
      dot.append(
        el("circle", {
          class: "marker-shape",
          cx,
          cy,
          r,
          fill: color,
          "fill-opacity": 0.95,
          stroke: "#12171b",
          "stroke-width": 1.2,
        })
      );
    } else {
      dot.append(
        el("circle", {
          class: "marker-shape",
          cx,
          cy,
          r,
          fill: "#12171b",
          "fill-opacity": 0.95,
          stroke: color,
          "stroke-width": 2.4,
        })
      );
    }
    const summary =
      `${moveLabel(p.ply, ply.mover_color)} ${ply.san || ply.uci || "?"} · ` +
      `${book ? "gambit (kniha)" : CLASS_LABEL[ply.class]} · zahrál ${whiteMover ? "bílý" : "černý"} · ` +
      `po tahu ${evalText(ply.eval_after_white_cp)} · ztráta ${lossValueText(ply.cp_loss)}`;
    dot.setAttribute("aria-label", summary);
    const title = el("title");
    title.textContent = summary;
    dot.append(title);
    dot.addEventListener("click", () => select(ply, { reveal: true }));
    dot.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select(ply, { reveal: true });
      }
    });
    svg.append(dot);
  }
  applySideFilter();
  if (CURRENT_PLY) syncChartSelection(CURRENT_PLY.ply);
}

function syncChartSelection(plyNumber) {
  const active = Number(plyNumber);
  for (const dot of $("chart").querySelectorAll("g[data-ply]")) {
    const on = Number(dot.getAttribute("data-ply")) === active;
    dot.classList.toggle("active", on);
    dot.setAttribute("aria-pressed", String(on));
  }
  const guide = CHART_GUIDE;
  if (!guide) return;
  const gx = CHART_X.get(active);
  if (typeof gx === "number") {
    guide.setAttribute("x1", gx.toFixed(1));
    guide.setAttribute("x2", gx.toFixed(1));
    guide.setAttribute("visibility", "visible");
  } else {
    guide.setAttribute("visibility", "hidden");
  }
}

function revealDetail() {
  const stage = $("game-flow");
  const detail = $("detail");
  const board = $("board");
  if (!stage || !detail || !board) return;
  requestAnimationFrame(() => {
    const nav = $("quick-nav");
    const navH =
      nav && nav.getClientRects().length
        ? nav.getBoundingClientRect().height + 12
        : 12;
    const vh = window.innerHeight;
    const dRect = detail.getBoundingClientRect();
    const bRect = board.getBoundingClientRect();
    // Board and flag card share one horizontal row from 820px up. When both
    // are fully visible, never touch the scroll position: a manual framing of
    // the board must survive every arrow-key replay step.
    const visible = (rect) => rect.top >= 0 && rect.bottom <= vh - 8;
    if (visible(bRect) && visible(dRect)) return;
    // Otherwise bring the whole stage (chart | board | card) to the top under
    // the sticky quick nav — never scroll to the short card alone.
    const top = stage.getBoundingClientRect().top + window.scrollY - navH;
    const reduceMotion = Boolean(
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
    window.scrollTo({ top: Math.max(0, top), behavior: reduceMotion ? "auto" : "smooth" });
  });
}

// ---------------------------------------------------------------------------
// Engine line replay (best_pv / played_pv, additive game_full 1.0 fields) and
// per-move narrative from the LLM report. SAN moves of a PV are applied one by
// one from fen_before (a PV is a sequential variation, GT-075/P59); when a move
// cannot be resolved the replay stops instead of inventing a position.
// ---------------------------------------------------------------------------

function normSan(san) {
  return String(san || "")
    .replace(/[!?+#]+$/g, "")
    .trim();
}

function applyUciToFen(fen, uci) {
  const parsed = parseFen(fen);
  if (!parsed || typeof uci !== "string" || uci.length < 4) return null;
  const fields = String(fen).trim().split(/\s+/);
  let rights = fields[2] && fields[2] !== "-" ? fields[2] : "";
  const halfmove = Number.isFinite(Number(fields[4])) ? Number(fields[4]) : 0;
  const fullmove = Number.isFinite(Number(fields[5])) ? Number(fields[5]) : 1;
  const cells = parsed.cells.slice();
  const idx = (file, rank) => (8 - rank) * 8 + file;
  const from = uci.slice(0, 2);
  const to = uci.slice(2, 4);
  const promo = uci.length > 4 ? uci[4] : "";
  const fromFile = from.charCodeAt(0) - 97;
  const fromRank = Number(from[1]);
  const toFile = to.charCodeAt(0) - 97;
  const toRank = Number(to[1]);
  const squaresOk =
    fromFile >= 0 && fromFile <= 7 && toFile >= 0 && toFile <= 7 && fromRank >= 1 && fromRank <= 8 && toRank >= 1 && toRank <= 8;
  if (!squaresOk) return null;
  const fromIdx = idx(fromFile, fromRank);
  const toIdx = idx(toFile, toRank);
  const piece = cells[fromIdx];
  if (!piece) return null;
  const isWhite = piece === piece.toUpperCase();
  if ((parsed.side === "white") !== isWhite) return null;
  const kind = piece.toUpperCase();
  const target = cells[toIdx];
  cells[fromIdx] = null;
  if (kind === "P" && fromFile !== toFile && target === null) {
    // En passant: the captured pawn stands on the destination file, source rank.
    const victimIdx = idx(toFile, fromRank);
    if (cells[victimIdx] === (isWhite ? "p" : "P")) cells[victimIdx] = null;
  }
  if (kind === "K" && Math.abs(toFile - fromFile) === 2) {
    if (toFile === 6) {
      cells[idx(5, fromRank)] = cells[idx(7, fromRank)];
      cells[idx(7, fromRank)] = null;
    } else if (toFile === 2) {
      cells[idx(3, fromRank)] = cells[idx(0, fromRank)];
      cells[idx(0, fromRank)] = null;
    }
  }
  let placed = piece;
  if (kind === "P" && (toRank === 8 || toRank === 1)) {
    if (!promo) return null;
    placed = isWhite ? promo.toUpperCase() : promo.toLowerCase();
  } else if (promo) {
    return null;
  }
  cells[toIdx] = placed;
  const dropRight = (flag) => {
    rights = rights.split(flag).join("");
  };
  if (from === "e1" || to === "h1") dropRight("K");
  if (from === "e1" || to === "a1") dropRight("Q");
  if (from === "e8" || to === "h8") dropRight("k");
  if (from === "e8" || to === "a8") dropRight("q");
  let ep = "-";
  if (kind === "P" && Math.abs(toRank - fromRank) === 2) {
    ep = String.fromCharCode(97 + fromFile) + String((toRank + fromRank) / 2);
  }
  const capture = target !== null || (kind === "P" && fromFile !== toFile);
  const nextHalfmove = kind === "P" || capture ? 0 : halfmove + 1;
  const nextFullmove = parsed.side === "black" ? fullmove + 1 : fullmove;
  let placement = "";
  for (let row = 0; row < 8; row += 1) {
    let empty = 0;
    for (let col = 0; col < 8; col += 1) {
      const cell = cells[row * 8 + col];
      if (cell) {
        if (empty) {
          placement += String(empty);
          empty = 0;
        }
        placement += cell;
      } else {
        empty += 1;
      }
    }
    if (empty) placement += String(empty);
    if (row < 7) placement += "/";
  }
  const nextSide = parsed.side === "white" ? "b" : "w";
  return [placement, nextSide, rights || "-", ep, String(nextHalfmove), String(nextFullmove)].join(" ");
}

function buildPvSteps(ply, moves) {
  const steps = [];
  if (!ply?.fen_before || !Array.isArray(moves)) return steps;
  const startPly = Number(ply.ply);
  let fen = ply.fen_before;
  for (let i = 0; i < moves.length; i += 1) {
    const absPly = startPly + i;
    const mover = absPly % 2 === 1 ? "white" : "black";
    const san = String(moves[i] || "").trim();
    if (!san) break;
    const uci = sanToUci(fen, san, mover);
    if (!uci) break;
    const fenAfter = applyUciToFen(fen, uci);
    if (!fenAfter) break;
    steps.push({
      san,
      uci,
      fenAfter,
      absPly,
      mover,
      label: `${moveLabel(absPly, mover)} ${san}`,
    });
    fen = fenAfter;
  }
  return steps;
}

function pvLinesFor(ply) {
  const clean = (value) =>
    Array.isArray(value)
      ? value.filter((move) => typeof move === "string" && move.trim()).map((move) => move.trim())
      : [];
  const best = clean(ply?.best_pv);
  const played = clean(ply?.played_pv);
  const bestOk = best.length > 0 && (!ply?.best || normSan(best[0]) === normSan(ply.best));
  const playedOk = played.length > 0 && (!ply?.san || normSan(played[0]) === normSan(ply.san));
  return { best: bestOk ? best : [], played: playedOk ? played : [] };
}

function buildPvPlayer(ply) {
  const lines = pvLinesFor(ply);
  const keys = [];
  if (lines.best.length) keys.push("best");
  if (lines.played.length && (!lines.best.length || lines.played.join(" ") !== lines.best.join(" "))) {
    keys.push("played");
  }
  for (const key of keys) {
    const steps = buildPvSteps(ply, lines[key]);
    if (!steps.length) continue;
    return {
      ply,
      keys,
      lines,
      lineKey: key,
      steps,
      total: lines[key].length,
      // Position after the played move: the flag view (index -1). null when the
      // played uci cannot be applied, then the player only has "před tahem" (0).
      flagFen: flagFenAfter(ply),
      index: 0,
      playing: false,
      timer: null,
    };
  }
  return null;
}

function initPvPlayer(ply) {
  if (PV_PLAYER?.timer) clearTimeout(PV_PLAYER.timer);
  PV_PLAYER = buildPvPlayer(ply);
}

function clearPvTimer() {
  if (PV_PLAYER?.timer) {
    clearTimeout(PV_PLAYER.timer);
    PV_PLAYER.timer = null;
  }
}

function stopPvPlayback() {
  if (!PV_PLAYER) return;
  clearPvTimer();
  PV_PLAYER.playing = false;
}

function schedulePvTick() {
  const player = PV_PLAYER;
  if (!player || !player.playing) return;
  player.timer = setTimeout(() => {
    if (PV_PLAYER !== player || !player.playing) return;
    player.timer = null;
    if (player.index < player.steps.length) showPvStep(player.index + 1);
    if (player.index >= player.steps.length) {
      player.playing = false;
      updatePvUi();
      return;
    }
    schedulePvTick();
  }, PV_STEP_MS);
}

function startPvPlayback() {
  const player = PV_PLAYER;
  if (!player || !player.steps.length) return;
  clearPvTimer();
  if (player.index >= player.steps.length) showPvStep(player.flagFen ? -1 : 0);
  player.playing = true;
  schedulePvTick();
  updatePvUi();
}

function togglePvPlayback() {
  if (!PV_PLAYER) return;
  if (PV_PLAYER.playing) {
    stopPvPlayback();
    updatePvUi();
  } else {
    startPvPlayback();
  }
}

function pvFenAt(player, index) {
  if (index < 0) return player.flagFen || player.ply.fen_before;
  if (index === 0) return player.ply.fen_before;
  return player.steps[index - 1].fenAfter;
}

// Flag view: position AFTER the played move, played arrow (severity colour) and
// best-move arrow over it, last-move squares ringed. Switching to it from
// fen_before is the same slide the engine line uses — the piece itself moves.
function renderFlagView(afterFen) {
  const ply = CURRENT_PLY;
  renderBoard(afterFen, ply, $("board"), {
    boardMode: "after",
    highlight: ply.uci,
    highlightColor: playedArrowColor(ply),
  });
  const status = $("board-status");
  if (status) status.textContent = BOARD_STATUS_DEFAULT;
}

// Steps the replay by delta (-1 / +1) while respecting its bounds. Index -1 is
// the flag view; 0 is "před tahem"; 1..n are the line moves.
function stepPv(delta) {
  const player = PV_PLAYER;
  if (!player) return;
  if (delta < 0 && player.index <= 0) return;
  if (delta > 0 && player.index >= player.steps.length) return;
  showPvStep(player.index + delta);
}

function showPvStep(index, opts = {}) {
  const player = PV_PLAYER;
  const ply = player?.ply || CURRENT_PLY;
  if (!ply) return;
  if (!player) {
    // No replayable line: the flag move itself still gets its slide.
    const after = flagFenAfter(ply);
    if (after) {
      renderFlagView(after);
      if (!opts.snap) animateBoardTransition(ply.fen_before, after);
    } else {
      renderBoard(ply.fen_before, ply);
      const status = $("board-status");
      if (status) status.textContent = BOARD_STATUS_DEFAULT;
    }
    return;
  }
  const count = player.steps.length;
  const oldIndex = player.index;
  const wanted = Number(index);
  const minIndex = player.flagFen ? -1 : 0;
  const next = Math.max(minIndex, Math.min(count, Number.isFinite(wanted) ? wanted : 0));
  const prevFen = pvFenAt(player, oldIndex);
  const nextFen = pvFenAt(player, next);
  player.index = next;
  const status = $("board-status");
  if (next < 0) {
    renderFlagView(player.flagFen);
  } else if (next === 0) {
    renderBoard(ply.fen_before, ply);
    if (status) status.textContent = BOARD_STATUS_DEFAULT;
  } else {
    const step = player.steps[next - 1];
    const color = player.lineKey === "best" ? BEST_ARROW_COLOR : playedArrowColor(ply);
    renderBoard(step.fenAfter, null, $("board"), {
      boardMode: "line",
      boardMoveText: `${next}/${count} · ${step.label}`,
      lineMove: { uci: step.uci, san: step.san, color },
      highlight: step.uci,
      highlightColor: color,
    });
    if (status) {
      status.textContent = `krok ${next}/${count} · ${step.label} · 0 = zpět na pozici před tahem`;
    }
  }
  if (!opts.snap && prevFen !== nextFen) animateBoardTransition(prevFen, nextFen);
  updatePvUi();
}

function setPvLine(key) {
  if (!PV_PLAYER || !PV_PLAYER.keys.includes(key)) return;
  stopPvPlayback();
  const steps = buildPvSteps(PV_PLAYER.ply, PV_PLAYER.lines[key]);
  if (!steps.length) {
    updatePvUi();
    return;
  }
  PV_PLAYER.lineKey = key;
  PV_PLAYER.steps = steps;
  PV_PLAYER.total = PV_PLAYER.lines[key].length;
  PV_PLAYER.index = 0;
  renderMomentPanel();
  showPvStep(0, { snap: true });
}

function pvKeyHints() {
  const wrap = document.createElement("div");
  wrap.className = "pv-keys";
  const add = (key, label) => {
    const kbd = document.createElement("kbd");
    kbd.textContent = key;
    wrap.append(kbd, label + " ");
  };
  add(",", "krok zpět");
  add(".", "krok vpřed");
  add("mezerník", "přehrát");
  add("0", "na začátek");
  return wrap;
}

function updatePvUi() {
  const box = $("moment");
  if (!box || !PV_PLAYER) return;
  const player = PV_PLAYER;
  const count = player.steps.length;
  const prevBtn = box.querySelector('[data-act="prev"]');
  const nextBtn = box.querySelector('[data-act="next"]');
  const resetBtn = box.querySelector('[data-act="reset"]');
  const playBtn = box.querySelector(".pv-play");
  if (prevBtn) prevBtn.disabled = player.index <= 0;
  if (nextBtn) nextBtn.disabled = player.index >= count;
  if (resetBtn) resetBtn.disabled = player.index === 0;
  if (playBtn) {
    playBtn.textContent = player.playing ? "Pauza" : "Přehrát";
    playBtn.setAttribute(
      "aria-label",
      player.playing ? "Pozastavit přehrání linie" : "Přehrát linii"
    );
    playBtn.disabled = count === 0;
  }
  for (const token of box.querySelectorAll(".pv-token")) {
    const step = Number(token.dataset.step);
    const active = step === player.index;
    token.classList.toggle("active", active);
    token.setAttribute("aria-pressed", String(active));
  }
  for (const tab of box.querySelectorAll(".pv-tab")) {
    const active = tab.dataset.line === player.lineKey;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  }
  // Screen-reader status only: the active token already shows the step, and
  // the panel avoids repeating it as visible metatext.
  const status = box.querySelector(".pv-status");
  if (status) {
    if (player.index < 0) {
      status.textContent = `Po tahu ${player.ply.san || player.ply.uci || ""}.`;
    } else if (player.index === 0) {
      status.textContent =
        player.total > count
          ? `Sestaveno ${count} z ${player.total} tahů linie.`
          : "Pozice před tahem.";
    } else {
      status.textContent = `Krok ${player.index} z ${count}: ${player.steps[player.index - 1].label}.`;
    }
  }
}

function momentNarrationFor(ply) {
  if (!MOMENT_NARRATION || !ply) return null;
  const key = Number(ply.ply);
  const primary = MOMENT_NARRATION.primary.get(key);
  if (primary) return primary;
  const secondary = MOMENT_NARRATION.secondary.get(key);
  return secondary && secondary.length ? secondary[0] : null;
}

function momentHead(title, note) {
  const head = document.createElement("div");
  head.className = "moment-head";
  const heading = document.createElement("h3");
  heading.className = "moment-title";
  heading.textContent = title;
  head.append(heading);
  if (note) {
    const span = document.createElement("span");
    span.className = "moment-src";
    span.textContent = note;
    head.append(span);
  }
  return head;
}

function captureMomentFocus(box) {
  const active = document.activeElement;
  if (!active || !box.contains(active)) return null;
  if (active.classList.contains("pv-mode-toggle")) return { kind: "mode" };
  const gameToken = active.closest(".game-token");
  if (gameToken) return { kind: "game-token", step: gameToken.dataset.step };
  const pvToken = active.closest(".pv-token");
  if (pvToken) return { kind: "pv-token", step: pvToken.dataset.step };
  const pvTab = active.closest(".pv-tab");
  if (pvTab) return { kind: "pv-tab", line: pvTab.dataset.line };
  const gameAct = active.closest("[data-game-act]");
  if (gameAct) return { kind: "game-act", act: gameAct.dataset.gameAct };
  const pvAct = active.closest("[data-act]");
  if (pvAct) return { kind: "pv-act", act: pvAct.dataset.act };
  return null;
}

function restoreMomentFocus(box, focus) {
  if (!focus) return;
  let target = null;
  if (focus.kind === "mode") {
    target = box.querySelector(".pv-mode-toggle");
  } else if (focus.kind === "game-token") {
    target = Array.from(box.querySelectorAll(".game-token")).find(
      (node) => node.dataset.step === focus.step
    );
  } else if (focus.kind === "pv-token") {
    target = Array.from(box.querySelectorAll(".pv-token")).find(
      (node) => node.dataset.step === focus.step
    );
  } else if (focus.kind === "pv-tab") {
    target = Array.from(box.querySelectorAll(".pv-tab")).find(
      (node) => node.dataset.line === focus.line
    );
  } else if (focus.kind === "game-act") {
    target = box.querySelector(`[data-game-act="${focus.act}"]`);
  } else if (focus.kind === "pv-act") {
    target = box.querySelector(`[data-act="${focus.act}"]`);
  }
  if (target) target.focus({ preventScroll: true });
}

function renderMomentPanel() {
  const box = $("moment");
  if (!box) return;
  const focus = captureMomentFocus(box);
  box.textContent = "";
  const ply = CURRENT_PLY;
  if (!ply) return;
  const narrative = momentNarrationFor(ply);
  if (narrative) {
    const card = document.createElement("section");
    card.className = "moment-card moment-narration";
    card.setAttribute("aria-label", "Komentář k tomuto tahu");
    card.append(momentHead("Komentář tahu", narrative.title || "LLM rozbor"));
    const p = document.createElement("p");
    p.className = "moment-text";
    appendWithMoves(p, narrative.text);
    card.append(p);
    box.append(card);
  }

  if (GAME_REPLAY_MODE) {
    renderGameReplayPanel(box, ply);
    restoreMomentFocus(box, focus);
    return;
  }

  const card = document.createElement("section");
  card.className = "moment-card pv-player";
  card.setAttribute("aria-label", "Přehrávač linie enginu");
  const player = PV_PLAYER;
  const head = momentHead("Linie enginu");
  if (GAME_REPLAY_STEPS.length) head.append(gameReplayToggle());
  card.append(head);
  if (!player) {
    const note = document.createElement("p");
    note.className = "moment-note";
    note.textContent = "PV není v datech timeline (engine_lines se pro tento tah neukládají).";
    card.append(note);
    box.append(card);
    restoreMomentFocus(box, focus);
    return;
  }
  if (player.keys.length > 1) {
    const tabs = document.createElement("div");
    tabs.className = "pv-tabs";
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Vyber linii");
    for (const key of player.keys) {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.className = "pv-tab" + (key === player.lineKey ? " active" : "");
      tab.dataset.line = key;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(key === player.lineKey));
      tab.textContent = key === "best" ? "Nejlepší linie" : "Odehraná linie";
      tab.title = (player.lines[key] || []).join(" ");
      tab.addEventListener("click", () => setPvLine(key));
      tabs.append(tab);
    }
    card.append(tabs);
  }
  const tokens = document.createElement("div");
  tokens.className = "pv-tokens";
  tokens.setAttribute("role", "group");
  tokens.setAttribute("aria-label", "Tahy linie");
  const start = document.createElement("button");
  start.type = "button";
  start.className = "pv-token pv-token-start";
  start.dataset.step = "0";
  start.textContent = "před tahem";
  start.title = "Pozice před hodnoceným tahem";
  start.addEventListener("click", () => {
    stopPvPlayback();
    showPvStep(0);
  });
  tokens.append(start);
  player.steps.forEach((step, i) => {
    const token = document.createElement("button");
    token.type = "button";
    token.className = "pv-token";
    token.dataset.step = String(i + 1);
    token.textContent = step.label;
    token.title = `Zobrazit pozici po ${step.label}`;
    token.addEventListener("click", () => {
      stopPvPlayback();
      showPvStep(i + 1);
    });
    tokens.append(token);
  });
  card.append(tokens);
  if (player.total > player.steps.length) {
    const note = document.createElement("p");
    note.className = "moment-note";
    note.textContent = `Sestaveno ${player.steps.length} z ${player.total} tahů linie.`;
    card.append(note);
  }

  const controls = document.createElement("div");
  controls.className = "pv-controls";
  const addButton = (act, label, title, onClick) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn pv-btn" + (act === "play" ? " pv-play" : "");
    b.dataset.act = act;
    b.textContent = label;
    b.title = title;
    b.addEventListener("click", onClick);
    controls.append(b);
  };
  addButton("reset", "Na začátek", "Zpět na pozici před tahem (klávesa 0)", () => {
    stopPvPlayback();
    showPvStep(0);
  });
  addButton("prev", "Předchozí", "Předchozí krok linie (klávesa ,)", () => {
    stopPvPlayback();
    stepPv(-1);
  });
  addButton("play", "Přehrát", "Přehrát nebo pozastavit linii (mezerník)", () => togglePvPlayback());
  addButton("next", "Další", "Další krok linie (klávesa .)", () => {
    stopPvPlayback();
    stepPv(1);
  });
  card.append(controls);

  const status = document.createElement("div");
  status.className = "pv-status sr-only";
  status.setAttribute("aria-live", "polite");
  card.append(status);
  card.append(pvKeyHints());
  box.append(card);
  updatePvUi();
  restoreMomentFocus(box, focus);
}

function refreshMomentPanel() {
  if (!CURRENT_PLY) return;
  renderMomentPanel();
}

// ---------------------------------------------------------------------------
// Exact game flow replay. A subtle toggle next to "Linie enginu" switches the
// moment panel from the selected ply's engine line (default) to the complete
// played game: arrows step through every ply, flagged plies also show the
// engine best arrow and PV text. Book/gambit plies stay neutral (not errors).
// ---------------------------------------------------------------------------

function buildGameReplaySteps(data) {
  const steps = [];
  for (const ply of data?.plies || []) {
    if (!ply || typeof ply.fen_before !== "string" || typeof ply.uci !== "string") continue;
    const fenAfter = applyUciToFen(ply.fen_before, ply.uci);
    if (!fenAfter) continue;
    steps.push({ ply, fenBefore: ply.fen_before, fenAfter, uci: ply.uci });
  }
  return steps;
}

function clampGameReplayIndex(value) {
  const total = GAME_REPLAY_STEPS.length;
  const number = Number(value);
  if (!Number.isFinite(number)) return 0;
  return Math.max(0, Math.min(total, Math.round(number)));
}

function gameReplayFenAt(index) {
  const steps = GAME_REPLAY_STEPS;
  if (!steps.length) return null;
  const k = clampGameReplayIndex(index);
  if (k <= 0) return steps[0].fenBefore;
  return steps[k - 1].fenAfter;
}

function gameReplayToggle() {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "pv-mode-toggle";
  button.textContent = GAME_REPLAY_MODE ? "Linie enginu" : "Průběh hry";
  button.title = GAME_REPLAY_MODE
    ? "Přepnout zpět na linii enginu vybraného tahu"
    : "Přepnout na přesný průběh hry; šipky vlevo/vpravo krokují odehrané tahy";
  button.setAttribute("aria-pressed", String(GAME_REPLAY_MODE));
  button.addEventListener("click", () => setGameReplayMode(!GAME_REPLAY_MODE));
  return button;
}

function stopGameReplay() {
  const state = GAME_REPLAY;
  if (!state) return;
  if (state.timer) {
    clearTimeout(state.timer);
    state.timer = null;
  }
  state.playing = false;
}

function jumpGameReplay(index, opts = {}) {
  if (!GAME_REPLAY_MODE || !GAME_REPLAY_STEPS.length) return;
  const k = clampGameReplayIndex(index);
  const target = k === 0 ? GAME_REPLAY_STEPS[0].ply : GAME_REPLAY_STEPS[k - 1].ply;
  select(target, { fromGameReplay: true, animate: false, gameReplayIndex: k });
}

function showGameReplayStep(index, opts = {}) {
  const steps = GAME_REPLAY_STEPS;
  const state = GAME_REPLAY;
  if (!steps.length || !state) return;
  const oldIndex = state.index;
  const k = clampGameReplayIndex(index);
  const prevFen = gameReplayFenAt(oldIndex);
  const nextFen = gameReplayFenAt(k);
  state.index = k;
  const status = $("board-status");
  if (k === 0) {
    renderBoard(steps[0].fenBefore, null, $("board"), {
      boardMode: "start",
      boardMoveText: "začátek partie",
      showBest: false,
    });
    if (status) {
      status.textContent = `0/${steps.length} · začátek partie · šipky vlevo/vpravo krokují odehrané tahy`;
    }
  } else {
    const step = steps[k - 1];
    const ply = step.ply;
    const book = isBookPly(ply);
    const flagged = Boolean(CLASS_COLOR[ply.class]) && !book;
    renderBoard(step.fenAfter, ply, $("board"), {
      boardMode: "after",
      boardMoveText: `${moveLabel(ply.ply, ply.mover_color)} ${ply.san || ply.uci || "?"}`,
      highlight: step.uci,
      highlightColor: playedArrowColor(ply),
      showBest: flagged,
    });
    const label = `${moveLabel(ply.ply, ply.mover_color)} ${ply.san || ply.uci || "?"}`;
    let text = `krok ${k}/${steps.length} · ${label}`;
    if (book) {
      const match = repertoireMatchForPly(ply);
      text += ` · gambit (kniha)${match ? `: ${match.name_cs}` : ""}`;
    } else if (flagged) {
      text += ` · ${CLASS_LABEL[ply.class]}`;
      const pv = Array.isArray(ply.best_pv) ? ply.best_pv : [];
      if (pv.length) text += ` · linie enginu: ${pv.join(" ")}`;
      else if (ply.best) text += ` · nejlepší: ${ply.best}`;
    }
    if (status) status.textContent = text;
  }
  if (!opts.snap && prevFen && nextFen && prevFen !== nextFen) {
    animateBoardTransition(prevFen, nextFen);
  }
  updateGameReplayUi();
}

function updateGameReplayUi() {
  const box = $("moment");
  const state = GAME_REPLAY;
  if (!box || !state) return;
  const total = GAME_REPLAY_STEPS.length;
  for (const button of box.querySelectorAll("[data-game-act]")) {
    const act = button.dataset.gameAct;
    if (act === "reset" || act === "prev") button.disabled = state.index <= 0;
    if (act === "next") button.disabled = state.index >= total;
    if (act === "play") {
      button.textContent = state.playing ? "Pauza" : "Přehrát";
      button.setAttribute(
        "aria-label",
        state.playing ? "Pozastavit průběh hry" : "Přehrát průběh hry"
      );
      button.disabled = total === 0;
    }
  }
  for (const token of box.querySelectorAll(".game-token")) {
    const active = Number(token.dataset.step) === state.index;
    token.classList.toggle("active", active);
    token.setAttribute("aria-pressed", String(active));
  }
}

function scheduleGameReplayTick() {
  const state = GAME_REPLAY;
  if (!state || !state.playing) return;
  state.timer = setTimeout(() => {
    if (GAME_REPLAY !== state || !state.playing) return;
    state.timer = null;
    if (state.index >= GAME_REPLAY_STEPS.length) {
      state.playing = false;
      updateGameReplayUi();
      return;
    }
    jumpGameReplay(state.index + 1);
    if (state.index >= GAME_REPLAY_STEPS.length) {
      state.playing = false;
      updateGameReplayUi();
      return;
    }
    scheduleGameReplayTick();
  }, PV_STEP_MS);
}

function startGameReplayPlayback() {
  const state = GAME_REPLAY;
  if (!state || !GAME_REPLAY_STEPS.length) return;
  if (state.timer) clearTimeout(state.timer);
  if (state.index >= GAME_REPLAY_STEPS.length) jumpGameReplay(0);
  state.playing = true;
  scheduleGameReplayTick();
  updateGameReplayUi();
}

function toggleGameReplayPlayback() {
  const state = GAME_REPLAY;
  if (!state) return;
  if (state.playing) {
    stopGameReplay();
    updateGameReplayUi();
  } else {
    startGameReplayPlayback();
  }
}

function setGameReplayMode(enabled) {
  if (!GAME_REPLAY_STEPS.length) return;
  stopPvPlayback();
  stopGameReplay();
  GAME_REPLAY_MODE = Boolean(enabled);
  if (GAME_REPLAY_MODE) {
    if (!GAME_REPLAY) GAME_REPLAY = { index: 0, playing: false, timer: null };
    let index = 0;
    const hit = GAME_REPLAY_STEPS.findIndex(
      (step) => Number(step.ply.ply) === Number(CURRENT_PLY?.ply)
    );
    if (hit >= 0) index = hit + 1;
    const target = index === 0 ? GAME_REPLAY_STEPS[0].ply : GAME_REPLAY_STEPS[index - 1].ply;
    GAME_REPLAY.index = index;
    select(target, { fromGameReplay: true, animate: false, gameReplayIndex: index });
  } else if (CURRENT_PLY) {
    select(CURRENT_PLY, { animate: false });
  } else {
    renderMomentPanel();
  }
}

function gameReplayKeyHints() {
  const wrap = document.createElement("div");
  wrap.className = "pv-keys";
  const add = (key, label) => {
    const kbd = document.createElement("kbd");
    kbd.textContent = key;
    wrap.append(kbd, label + " ");
  };
  add("vlevo", "krok zpět");
  add("vpravo", "krok vpřed");
  add("mezerník", "přehrát");
  add("Home/End", "začátek/konec");
  return wrap;
}

function renderGameReplayPanel(box, ply) {
  const card = document.createElement("section");
  card.className = "moment-card pv-player game-replay";
  card.setAttribute("aria-label", "Přehrání průběhu hry");
  const head = momentHead("Průběh hry");
  head.append(gameReplayToggle());
  card.append(head);
  const steps = GAME_REPLAY_STEPS;
  if (!steps.length) {
    const note = document.createElement("p");
    note.className = "moment-note";
    note.textContent = "Timeline neobsahuje přehratelný průběh hry (chybí FEN nebo UCI).";
    card.append(note);
    box.append(card);
    return;
  }
  const state = GAME_REPLAY || { index: 0, playing: false, timer: null };
  const total = steps.length;
  const bookMatch = repertoireMatchForPly(ply);
  const book = Boolean(bookMatch);
  const flagged = Boolean(CLASS_COLOR[ply?.class]) && !book;
  const pv = Array.isArray(ply?.best_pv) ? ply.best_pv : [];
  const note = document.createElement("p");
  note.className = "moment-note";
  if (book) {
    note.textContent =
      `Gambitová linie ${bookMatch.name_cs}: ${moveLabel(ply.ply, ply.mover_color)} je ` +
      "kniha, ne chyba." +
      (bookMatch.strategic_idea_cs ? ` ${bookMatch.strategic_idea_cs}` : "");
  } else if (flagged) {
    note.textContent = pv.length
      ? `Linie enginu: ${pv.join(" ")}`
      : ply?.best
        ? `Nejlepší tah enginu: ${ply.best}`
        : "Flagovaný tah bez uložené linie enginu.";
  } else {
    note.textContent =
      "Odehraný průběh partie; na flagovaných tazích se zobrazí i linie enginu.";
  }
  card.append(note);

  const tokens = document.createElement("div");
  tokens.className = "pv-tokens game-tokens";
  tokens.setAttribute("role", "group");
  tokens.setAttribute("aria-label", "Tahy průběhu hry");
  const addToken = (step, text, title, extraClass) => {
    const token = document.createElement("button");
    token.type = "button";
    token.className = "pv-token game-token" + (extraClass ? " " + extraClass : "");
    token.dataset.step = String(step);
    token.textContent = text;
    token.title = title;
    token.addEventListener("click", () => {
      stopGameReplay();
      jumpGameReplay(step);
    });
    tokens.append(token);
  };
  addToken(0, "začátek", "Počáteční pozice před 1. tahem", "pv-token-start");
  steps.forEach((step, index) => {
    const item = step.ply;
    const match = repertoireMatchForPly(item);
    const isFlag = Boolean(CLASS_COLOR[item.class]) && !match;
    addToken(
      index + 1,
      `${moveLabel(item.ply, item.mover_color)} ${item.san || item.uci || "?"}`,
      match
        ? `Gambit (kniha): ${match.name_cs}`
        : isFlag
          ? `${CLASS_LABEL[item.class]} · ${item.san || item.uci || "?"}`
          : `Odehraný tah ${item.san || item.uci || "?"}`,
      match ? "is-book" : isFlag ? "is-flagged" : ""
    );
  });
  card.append(tokens);

  const controls = document.createElement("div");
  controls.className = "pv-controls";
  const addButton = (act, label, title, onClick, extraClass) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn pv-btn" + (extraClass ? " " + extraClass : "");
    button.dataset.gameAct = act;
    button.textContent = label;
    button.title = title;
    button.addEventListener("click", onClick);
    controls.append(button);
  };
  addButton("reset", "Na začátek", "Zpět na začátek partie (Home)", () => {
    stopGameReplay();
    jumpGameReplay(0);
  });
  addButton("prev", "Předchozí", "Předchozí odehraný tah (šipka vlevo)", () => {
    stopGameReplay();
    jumpGameReplay((GAME_REPLAY?.index || 0) - 1);
  });
  addButton(
    "play",
    "Přehrát",
    "Přehrát nebo pozastavit průběh hry (mezerník)",
    () => toggleGameReplayPlayback(),
    "pv-play"
  );
  addButton("next", "Další", "Další odehraný tah (šipka vpravo)", () => {
    stopGameReplay();
    jumpGameReplay((GAME_REPLAY?.index || 0) + 1);
  });
  if (flagged && (pv.length || ply?.best)) {
    addButton("line", "Přehrát linii", "Přepnout na linii enginu tohoto tahu a přehrát ji", () => {
      stopGameReplay();
      setGameReplayMode(false);
      startPvPlayback();
    });
  }
  card.append(controls);

  const status = document.createElement("div");
  status.className = "pv-status sr-only";
  status.setAttribute("aria-live", "polite");
  card.append(status);
  card.append(gameReplayKeyHints());
  box.append(card);
  updateGameReplayUi();
  const live = $("moment")?.querySelector(".game-replay .pv-status");
  if (live) {
    if (state.index === 0) live.textContent = "Začátek partie.";
    else {
      const step = steps[state.index - 1];
      const item = step.ply;
      live.textContent =
        `Krok ${state.index} z ${total}: ${moveLabel(item.ply, item.mover_color)} ` +
        `${item.san || item.uci || ""}`;
    }
  }
}

// ---------------------------------------------------------------------------
// Human feedback notes (S-layer capture): per-move and per-game notes saved
// through the bridge (`human_notes_v1`). Self-report only: it never feeds
// deterministic detection or the narrative contract. The bridge attaches the
// engine snapshot from the report, so the pairing survives reanalysis.
// ---------------------------------------------------------------------------

// UX Tier 1A helpers: local persistent drafts, coverage/gap queue, export.
async function loadGameClocks() {
  const id = reportGameId();
  if (!id) return;
  try {
    const response = await chrome.runtime.sendMessage({ type: "clocksGet", gameId: id });
    if (!response?.ok) throw new Error(response?.error || "bridge neodpověděl");
    GAME_CLOCKS = response.data || null;
  } catch (error) {
    GAME_CLOCKS = null;
  }
}

async function loadPersistedNoteDrafts() {
  const id = reportGameId();
  if (!id || NOTE_DRAFTS_LOADED_FOR === id) return;
  NOTE_DRAFTS_LOADED_FOR = id;
  if (!chrome?.storage?.local?.get) return;
  try {
    const key = LcbNotesTier1.draftStorageKey(id);
    const stored = await chrome.storage.local.get(key);
    const parsed = LcbNotesTier1.parseDrafts(stored ? stored[key] : null);
    for (const [draftKey, entry] of Object.entries(parsed)) {
      if (!NOTE_DRAFTS.has(draftKey)) NOTE_DRAFTS.set(draftKey, entry.text);
    }
    NOTE_DRAFT_ERROR = "";
  } catch (error) {
    NOTE_DRAFT_ERROR = "Draft se nepodařilo lokálně načíst";
  }
}

function currentNoteDraftsPayload() {
  const payload = {};
  for (const [key, text] of NOTE_DRAFTS.entries()) {
    payload[key] = { text: String(text ?? ""), updatedAt: new Date().toISOString() };
  }
  return payload;
}

async function persistNoteDraftsNow() {
  const id = reportGameId();
  if (!id || !chrome?.storage?.local?.set) return;
  try {
    const key = LcbNotesTier1.draftStorageKey(id);
    await chrome.storage.local.set({ [key]: currentNoteDraftsPayload() });
    NOTE_DRAFT_ERROR = "";
  } catch (error) {
    NOTE_DRAFT_ERROR = "Draft se nepodařilo lokálně uložit";
  }
}

function scheduleNoteDraftPersist() {
  if (NOTE_DRAFT_TIMER) clearTimeout(NOTE_DRAFT_TIMER);
  NOTE_DRAFT_TIMER = setTimeout(() => {
    NOTE_DRAFT_TIMER = null;
    persistNoteDraftsNow();
  }, NOTE_DRAFT_SAVE_MS);
}

function setNoteDraft(key, text) {
  NOTE_DRAFTS.set(key, String(text ?? ""));
  scheduleNoteDraftPersist();
}

function clearNoteDraftIfSaved(key, submittedText) {
  if (!NOTE_DRAFTS.has(key)) return;
  if (NOTE_DRAFTS.get(key).trim() === String(submittedText ?? "").trim()) {
    NOTE_DRAFTS.delete(key);
    scheduleNoteDraftPersist();
  }
}

function noteGapQueue() {
  return LcbNotesTier1.buildGapQueue(LAST_TIMELINE?.plies || [], HUMAN_NOTES, POV || "");
}

function findTimelinePly(plyNumber) {
  return (LAST_TIMELINE?.plies || []).find((item) => Number(item.ply) === Number(plyNumber));
}

function goToNotePly(plyNumber) {
  const ply = findTimelinePly(plyNumber);
  if (!ply) return;
  select(ply, { reveal: true });
  requestAnimationFrame(() => {
    const input = $("note-text");
    if (input) input.focus();
  });
}

function updateNextGapButton() {
  const button = $("note-next-gap");
  if (!button) return;
  const queue = noteGapQueue();
  button.hidden = queue.length === 0;
  button.disabled = queue.length === 0;
  button.textContent = queue.length ? `Další neanotovaný (${queue.length}) →` : "Další neanotovaný →";
}

function goToNextNoteGap() {
  const queue = noteGapQueue();
  if (!queue.length) return;
  const next = LcbNotesTier1.nextGapAfter(queue, CURRENT_PLY?.ply);
  if (next) goToNotePly(next.ply);
}

function renderNoteCoverage() {
  const coverageNode = $("note-coverage");
  if (!coverageNode) return;
  if (!HUMAN_NOTES) {
    coverageNode.textContent = "Poznámky: načítám…";
    updateNextGapButton();
    return;
  }
  const coverage = LcbNotesTier1.buildCoverage({
    plies: LAST_TIMELINE?.plies || [],
    notes: HUMAN_NOTES,
    pov: POV || "",
  });
  coverageNode.textContent = coverage.summary;
  coverageNode.title =
    coverage.noteOnly.length > 0
      ? `Poznámky mimo flagované tahy: ${coverage.noteOnly.length} (do coverage se nepočítají).`
      : "Coverage = komentované flagy / všechny flagy hráče.";
  const details = $("note-gaps");
  const summary = $("note-gaps-summary");
  const list = $("note-gap-list");
  if (details && summary && list) {
    const gaps = coverage.gaps || [];
    details.hidden = gaps.length === 0;
    summary.textContent = gaps.length
      ? `Chybějící poznámky (${gaps.length})`
      : "Chybějící poznámky";
    list.textContent = "";
    const shown = gaps.slice(0, 6);
    for (const gap of shown) {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "note-gap";
      row.dataset.ply = String(gap.ply);
      const move = document.createElement("span");
      move.className = "note-gap-move";
      move.textContent = gap.label;
      const meta = document.createElement("span");
      meta.className = "note-gap-meta";
      const classText = CLASS_LABEL[gap.class] || gap.class || "";
      meta.textContent = [classText, (gap.patterns || []).join("/")].filter(Boolean).join(" · ");
      row.title = `${gap.label}${meta.textContent ? " · " + meta.textContent : ""}`;
      row.setAttribute("aria-label", `${row.title}; otevřít a napsat poznámku`);
      row.append(move, meta);
      row.addEventListener("click", () => goToNotePly(gap.ply));
      list.append(row);
    }
    if (gaps.length > shown.length) {
      const more = document.createElement("span");
      more.className = "note-gap-more";
      more.textContent = `+${gaps.length - shown.length} dalších`;
      list.append(more);
    }
  }
  const timeDetails = $("note-time-budget");
  const timeSummary = $("note-time-summary");
  const timeList = $("note-time-list");
  if (timeDetails && timeSummary && timeList) {
    const timeRows = LcbNotesTier1.buildTimeBudget(
      LAST_TIMELINE?.plies || [],
      GAME_CLOCKS,
      HUMAN_NOTES,
      POV || "",
      3
    );
    timeDetails.hidden = timeRows.length === 0;
    timeSummary.textContent = timeRows.length
      ? `Top časové investice (${timeRows.length})`
      : "Top časové investice";
    timeList.textContent = "";
    for (const row of timeRows) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "note-gap";
      button.dataset.ply = String(row.ply);
      const move = document.createElement("span");
      move.className = "note-gap-move";
      move.textContent = row.label;
      const meta = document.createElement("span");
      meta.className = "note-gap-meta";
      const bits = [
        `${row.time_spent_s} s`,
        row.is_flag ? CLASS_LABEL[row.class] || row.class : "unflagged",
        row.has_note ? "poznámka" : "bez poznámky",
      ];
      meta.textContent = bits.filter(Boolean).join(" · ");
      button.title =
        `${row.label} · ${row.time_spent_s} s` +
        (row.clock_remaining_s !== null ? ` · zbývá ${row.clock_remaining_s} s` : "");
      button.setAttribute("aria-label", `${button.title}; otevřít a napsat poznámku`);
      button.append(move, meta);
      button.addEventListener("click", () => goToNotePly(row.ply));
      timeList.append(button);
    }
  }
  updateNextGapButton();
}

function paintNoteExportStatus(text, state) {
  const node = $("note-export-status");
  if (!node) return;
  node.textContent = text;
  node.dataset.state = state || "";
}

async function downloadNotesTextFile(dirKey, filename, text, mime) {
  if (!chrome.downloads?.download) {
    throw new Error("API chrome.downloads není dostupné");
  }
  const stored = await chrome.storage.local.get({ [dirKey]: LcbDownloads.DEFAULT_DIR });
  const dir = LcbDownloads.normalizeDir(stored ? stored[dirKey] : "");
  const path = `${dir}/${filename}`;
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  try {
    await chrome.downloads.download({
      url,
      filename: path,
      conflictAction: "overwrite",
      saveAs: false,
    });
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
  return path;
}

async function exportNotesJson() {
  try {
    const doc = LcbNotesTier1.normalizeNotesDoc(HUMAN_NOTES);
    const path = await downloadNotesTextFile(
      "jsonDir",
      `notes_${reportGameId()}.json`,
      LcbNotesTier1.exportJsonText(doc),
      "application/json;charset=utf-8"
    );
    paintNoteExportStatus(`Exportováno: ${path}`, "saved");
  } catch (error) {
    paintNoteExportStatus(`Export selhal: ${error?.message || error}`, "error");
  }
}

async function exportNotesMd() {
  try {
    const md = LcbNotesTier1.buildNotesMarkdown(HUMAN_NOTES, {
      gameId: reportGameId(),
      game: LAST_TIMELINE?.game || {},
      color: POV || "",
    });
    const path = await downloadNotesTextFile(
      "mdDir",
      `notes_${reportGameId()}.md`,
      md,
      "text/markdown;charset=utf-8"
    );
    paintNoteExportStatus(`Exportováno: ${path}`, "saved");
  } catch (error) {
    paintNoteExportStatus(`Export selhal: ${error?.message || error}`, "error");
  }
}

function normalizeHumanNotes(doc, fallbackId) {
  const base = {
    schema: "human_notes_v1",
    game_id: fallbackId || "",
    updated: "",
    game_notes: [],
    move_notes: [],
  };
  if (!doc || typeof doc !== "object") return base;
  return {
    schema: doc.schema || "human_notes_v1",
    game_id: doc.game_id || base.game_id,
    updated: typeof doc.updated === "string" ? doc.updated : "",
    game_notes: Array.isArray(doc.game_notes) ? doc.game_notes : [],
    move_notes: Array.isArray(doc.move_notes) ? doc.move_notes : [],
  };
}

function reportGameId() {
  return LAST_TIMELINE?.game?.id || gameId || "";
}

function noteKey(kind, id) {
  return (kind === "game" ? "g:" : "m:") + String(id);
}

function moveNoteKey(ply) {
  return "m:" + String(Number(ply?.ply ?? 0));
}

function savedMoveNote(ply) {
  const rows = HUMAN_NOTES?.move_notes || [];
  return rows.find((item) => Number(item.ply) === Number(ply?.ply)) || null;
}

function savedGameNote(id = "game") {
  const rows = HUMAN_NOTES?.game_notes || [];
  return rows.find((item) => item.id === id) || null;
}

function formatNoteTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("cs-CZ", {
    day: "numeric",
    month: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function noteStateText(saved, key, opts = {}) {
  if (opts.error) return { text: opts.error, state: "error" };
  if (NOTE_SAVING.has(key)) return { text: "Ukládám...", state: "saving" };
  const draft = NOTE_DRAFTS.has(key) ? NOTE_DRAFTS.get(key) : null;
  const savedText = saved?.text || "";
  if (draft !== null && draft.trim() !== savedText.trim()) {
    return {
      text: opts.draftError ? opts.draftError : "Neuloženo",
      state: opts.draftError ? "error" : "dirty",
    };
  }
  if (opts.draftError) return { text: opts.draftError, state: "error" };
  if (saved && saved.text) {
    return { text: `Uloženo ${formatNoteTime(saved.updated)}`, state: "saved" };
  }
  return { text: "Zatím bez komentáře", state: "empty" };
}

function paintNoteStatus(node, saved, key, opts = {}) {
  if (!node) return;
  const info = noteStateText(saved, key, opts);
  if (node.textContent !== info.text) node.textContent = info.text;
  if (node.dataset.state !== info.state) node.dataset.state = info.state;
}

async function loadHumanNotes() {
  const id = reportGameId();
  if (!id) return;
  HUMAN_NOTES_ERROR = "";
  await loadPersistedNoteDrafts();
  try {
    const response = await chrome.runtime.sendMessage({ type: "notesGet", gameId: id });
    if (!response?.ok) throw new Error(response?.error || "bridge neodpověděl");
    HUMAN_NOTES = normalizeHumanNotes(response.data, id);
  } catch (error) {
    HUMAN_NOTES = normalizeHumanNotes(null, id);
    HUMAN_NOTES_ERROR = `Poznámky se nepodařilo načíst: ${error?.message || error}`;
  }
  syncGameNoteInput();
  paintGameNoteBox();
  refreshNoteEditor(CURRENT_PLY);
  await loadGameClocks();
  renderNoteCoverage();
}

async function saveNoteRequest(note) {
  const id = reportGameId();
  const response = await chrome.runtime.sendMessage({
    type: "notesSave",
    gameId: id,
    note,
    color: POV,
    depth: GAME_DEPTH || undefined,
  });
  if (!response?.ok) throw new Error(response?.error || "bridge neodpověděl");
  HUMAN_NOTES = normalizeHumanNotes(response.data, id);
  return HUMAN_NOTES;
}

function syncGameNoteInput() {
  const input = $("game-note-text");
  if (!input) return;
  const key = noteKey("game", "game");
  input.value = NOTE_DRAFTS.has(key) ? NOTE_DRAFTS.get(key) : savedGameNote("game")?.text || "";
}

function paintGameNoteBox() {
  const status = $("game-note-status");
  if (!status) return;
  const key = noteKey("game", "game");
  paintNoteStatus(status, savedGameNote("game"), key, {
    error: GAME_NOTE_ERROR || HUMAN_NOTES_ERROR,
    draftError: NOTE_DRAFT_ERROR,
  });
}

async function saveGameNote() {
  const input = $("game-note-text");
  if (!input) return;
  const key = noteKey("game", "game");
  if (NOTE_SAVING.has(key)) return;
  NOTE_SAVING.add(key);
  GAME_NOTE_ERROR = "";
  const button = $("game-note-save");
  if (button) button.disabled = true;
  paintGameNoteBox();
  const submittedText = input.value.trim();
  try {
    await saveNoteRequest({
      kind: "game",
      id: "game",
      text: submittedText,
      written_after_analysis: true,
    });
    clearNoteDraftIfSaved(key, submittedText);
    syncGameNoteInput();
    NOTE_SAVING.delete(key);
    paintGameNoteBox();
    renderNoteCoverage();
  } catch (error) {
    GAME_NOTE_ERROR = `Uložení selhalo: ${error?.message || error}`;
    NOTE_SAVING.delete(key);
    paintGameNoteBox();
  } finally {
    NOTE_SAVING.delete(key);
    if (button) button.disabled = false;
  }
}

function buildMoveNoteEditor(ply) {
  const key = moveNoteKey(ply);
  const saved = savedMoveNote(ply);
  const wrap = document.createElement("div");
  wrap.id = "note-editor";
  wrap.className = "note-editor";
  const label = document.createElement("label");
  label.className = "note-label";
  label.htmlFor = "note-text";
  label.textContent = "Můj komentář k tahu";
  const input = document.createElement("textarea");
  input.id = "note-text";
  input.className = "note-input";
  input.rows = 2;
  input.maxLength = 4000;
  input.dataset.ply = String(Number(ply.ply));
  input.placeholder = "Proč jsem to zahrál? Co jsem přehlédl? (1-2 věty stačí)";
  input.value = NOTE_DRAFTS.has(key) ? NOTE_DRAFTS.get(key) : saved?.text || "";
  const actions = document.createElement("div");
  actions.className = "note-actions";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn note-save";
  button.textContent = "Uložit komentář";
  button.title = "Uložit komentář (Ctrl+Enter)";
  const status = document.createElement("span");
  status.id = "note-status";
  status.className = "note-status";
  status.setAttribute("aria-live", "polite");
  actions.append(button, status);
  wrap.append(label, input, actions);
  paintNoteStatus(status, saved, key, {
    error: MOVE_NOTE_ERRORS.get(key) || "",
    draftError: NOTE_DRAFT_ERROR,
  });
  input.addEventListener("input", () => {
    setNoteDraft(key, input.value);
    MOVE_NOTE_ERRORS.delete(key);
    paintNoteStatus(status, savedMoveNote(ply), key, { draftError: NOTE_DRAFT_ERROR });
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      saveMoveNote(ply, input, status, button);
    }
  });
  button.addEventListener("click", () => saveMoveNote(ply, input, status, button));
  return wrap;
}

async function saveMoveNote(ply, input, status, button) {
  const key = moveNoteKey(ply);
  if (NOTE_SAVING.has(key)) return;
  NOTE_SAVING.add(key);
  MOVE_NOTE_ERRORS.delete(key);
  if (button) button.disabled = true;
  paintNoteStatus(status, savedMoveNote(ply), key);
  const submittedText = input ? input.value.trim() : "";
  try {
    await saveNoteRequest({
      kind: "move",
      ply: Number(ply.ply),
      san: ply.san || "",
      uci: String(ply.uci || "").toLowerCase(),
      text: submittedText,
      written_after_analysis: true,
    });
    clearNoteDraftIfSaved(key, submittedText);
    if (input && input.value.trim() === submittedText) {
      input.value = savedMoveNote(ply)?.text || "";
    }
    NOTE_SAVING.delete(key);
    paintNoteStatus(status, savedMoveNote(ply), key);
    renderNoteCoverage();
  } catch (error) {
    MOVE_NOTE_ERRORS.set(key, `Uložení selhalo: ${error?.message || error}`);
    NOTE_SAVING.delete(key);
    paintNoteStatus(status, savedMoveNote(ply), key, { error: MOVE_NOTE_ERRORS.get(key) });
  } finally {
    NOTE_SAVING.delete(key);
    if (button) button.disabled = false;
  }
}

// Replace the editor in place (used when notes finish loading after select).
function refreshNoteEditor(ply) {
  const old = $("note-editor");
  if (!old || !ply || String(Number(ply.ply)) !== old.querySelector("textarea")?.dataset.ply) return;
  if (document.activeElement === old.querySelector("textarea")) return;
  old.replaceWith(buildMoveNoteEditor(ply));
}

function select(ply, opts = {}) {
  if (!ply) return;
  stopPvPlayback();
  if (!opts.fromGameReplay) stopGameReplay();
  CURRENT_PLY = ply;
  if (GAME_REPLAY_MODE && GAME_REPLAY_STEPS.length) {
    if (!GAME_REPLAY) GAME_REPLAY = { index: 0, playing: false, timer: null };
    let replayIndex = opts.gameReplayIndex;
    if (replayIndex === undefined || replayIndex === null) {
      const hit = GAME_REPLAY_STEPS.findIndex(
        (step) => Number(step.ply.ply) === Number(ply.ply)
      );
      replayIndex = hit >= 0 ? hit + 1 : 0;
    }
    GAME_REPLAY.index = clampGameReplayIndex(replayIndex);
  }
  const stalePositionResult = $("position-result");
  if (stalePositionResult) {
    stalePositionResult.hidden = true;
    stalePositionResult.textContent = "";
  }
  const stalePositionStatus = $("position-status");
  if (stalePositionStatus) {
    stalePositionStatus.textContent =
      "vybraný tah / pozice před ním; výsledek je derived anotace, nemění ACPL ani klasifikaci partie";
  }
  updateEvalBar(ply);
  const root = $("detail");
  root.textContent = "";
  const bookMatch = repertoireMatchForPly(ply);
  root.dataset.class = bookMatch ? "book" : ply.class || "";

  const head = document.createElement("div");
  head.className = "hud-head";
  const move = document.createElement("span");
  move.className = "hud-move";
  move.textContent = `${moveLabel(ply.ply, ply.mover_color)} ${ply.san || ply.uci || "?"}`;
  const sev = document.createElement("span");
  sev.className = "hud-sev " + (bookMatch ? "book" : ply.class || "");
  sev.textContent = bookMatch
    ? "gambit (kniha)"
    : CLASS_LABEL[ply.class] || ply.class || "tah";
  const who = document.createElement("span");
  who.className = "hud-who";
  const mover = ply.mover_color === "white" ? "bílý" : "černý";
  who.textContent = `zahrál ${mover}${ply.mover_color === POV ? " (ty)" : ""}`;
  head.append(move, sev, who);
  root.append(head);

  const metrics = document.createElement("div");
  metrics.className = "hud-metrics";
  const addMetric = (label, value, title) => {
    const tile = document.createElement("div");
    tile.className = "hud-metric";
    const name = document.createElement("span");
    name.textContent = label;
    const val = document.createElement("b");
    val.textContent = value;
    tile.append(name, val);
    if (title) tile.title = title;
    metrics.append(tile);
  };
  addMetric(
    "po tahu",
    evalText(ply.eval_after_white_cp),
    "Hodnocení pozice po tomto tahu (White POV: + = bílý, − = černý)."
  );
  addMetric(
    "ztráta",
    lossValueText(ply.cp_loss),
    "Ztráta hodnocení tímto tahem přepočtená na pěšce."
  );
  if (ply.eval_before_white_cp !== null && ply.eval_before_white_cp !== undefined) {
    addMetric(
      "před tahem",
      evalText(ply.eval_before_white_cp),
      "Hodnocení pozice před tímto tahem (White POV: + = bílý, − = černý)."
    );
  }
  root.append(metrics);

  const best = document.createElement("div");
  best.className = "hud-best";
  if (ply.best && !bookMatch) {
    const label = document.createElement("span");
    label.textContent = "místo toho:";
    const choice = document.createElement("b");
    choice.textContent = ply.best;
    best.append(label, choice);
    root.append(best);
  }
  if (bookMatch) {
    const note = document.createElement("div");
    note.className = "hud-book";
    note.textContent =
      `Gambitová linie ${bookMatch.name_cs}: tah ${moveLabel(ply.ply, ply.mover_color)} je ` +
      "teoretická kniha, ne chyba." +
      (bookMatch.strategic_idea_cs ? ` ${bookMatch.strategic_idea_cs}` : "");
    note.title = bookMatch.common_pitfall_cs
      ? `Pozor: ${bookMatch.common_pitfall_cs}`
      : bookMatch.name_cs || "";
    root.append(note);
  }

  // Qualitative PV board signal: forcing move the engine actually published.
  const reads = Array.isArray(ply.piece_reads) ? ply.piece_reads : [];
  if (reads.length) {
    const strip = document.createElement("div");
    strip.className = "hud-piece";
    for (const read of reads.slice(0, 2)) {
      const kind = read.semantic === "recapture" ? "odpověď" : read.semantic === "check" ? "šach" : "hrozba";
      const chip = document.createElement("span");
      chip.className = "hud-piece-chip " + (read.semantic || "threat");
      chip.textContent = `${kind} ${read.th} · ${read.sq}→${read.target} (PV)`;
      chip.title =
        `Tah z větve motorové varianty: ${read.th} z pole ${read.sq} na ${read.target}` +
        (read.victim ? `, bere ${read.victim}` : "") +
        ". Souřadnice platí ve větvi PV, ne na zobrazené desce před tahem.";
      strip.append(chip);
    }
    root.append(strip);
  }

  // Walk flagged moves in game order without going back to the list.
  const index = FLAGGED.findIndex((item) => Number(item.ply) === Number(ply.ply));
  if (index >= 0) {
    const nav = document.createElement("div");
    nav.className = "detail-nav";
    const prev = document.createElement("button");
    prev.type = "button";
    prev.className = "btn";
    prev.textContent = "← předchozí";
    prev.disabled = index === 0;
    if (index > 0) prev.addEventListener("click", () => select(FLAGGED[index - 1], { reveal: true }));
    const next = document.createElement("button");
    next.type = "button";
    next.className = "btn";
    next.textContent = "další →";
    next.disabled = index === FLAGGED.length - 1;
    next.addEventListener("click", () => select(FLAGGED[index + 1], { reveal: true }));
    const counter = document.createElement("span");
    counter.className = "detail-count";
    counter.textContent = `tah ${index + 1} z ${FLAGGED.length}`;
    nav.append(prev, next, counter);
    root.append(nav);
  }
  root.append(buildMoveNoteEditor(ply));
  initPvPlayer(ply);
  renderMomentPanel();
  updateNextGapButton();
  if (GAME_REPLAY_MODE && GAME_REPLAY_STEPS.length) {
    showGameReplayStep(GAME_REPLAY.index, {
      snap: opts.fromGameReplay || opts.animate === false,
    });
  } else {
    // The flag opens on the position after the played move (index -1 = flag
    // view); the piece slides there from fen_before like a line step.
    showPvStep(PV_PLAYER ? (PV_PLAYER.flagFen ? -1 : 0) : -1, { snap: opts.animate === false });
  }
  syncChartSelection(ply.ply);
  if (opts.reveal) revealDetail();
}

function applySideFilter() {
  for (const dot of $("chart").querySelectorAll("g[data-mover]")) {
    const mover = dot.getAttribute("data-mover");
    dot.style.opacity =
      sideFilter === "all" || mover === sideFilter ? "1" : "0.2";
  }
}

function renderSideFilter() {
  const box = $("side-filter");
  box.textContent = "";
  box.hidden = !ALL_FLAGGED.length;
  if (!ALL_FLAGGED.length) return;

  const opponent = POV === "white" ? "black" : "white";
  const reliable = povReliable();
  const mineLabel = reliable ? "moje" : POV === "white" ? "bílý" : "černý";
  const otherLabel = reliable ? "soupeř" : opponent === "white" ? "bílý" : "černý";
  const count = (color) =>
    color === "all"
      ? ALL_FLAGGED.length
      : ALL_FLAGGED.filter((ply) => ply.mover_color === color).length;

  const options = [
    ["all", `vše (${count("all")})`],
    [POV, `${mineLabel} (${count(POV)})`],
    [opponent, `${otherLabel} (${count(opponent)})`],
  ];
  for (const [value, label] of options) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "seg-btn" + (sideFilter === value ? " active" : "");
    button.textContent = label;
    button.setAttribute("aria-pressed", String(sideFilter === value));
    button.addEventListener("click", () => {
      sideFilter = value;
      renderSideFilter();
      renderErrorList();
    });
    box.append(button);
  }
}

function renderErrorList() {
  const box = $("errors");
  box.textContent = "";
  const flagged =
    sideFilter === "all"
      ? ALL_FLAGGED
      : ALL_FLAGGED.filter((ply) => ply.mover_color === sideFilter);
  FLAGGED = flagged;
  $("error-count").textContent = !ALL_FLAGGED.length
    ? ""
    : sideFilter === "all"
      ? `${ALL_FLAGGED.length} flagů · chronologicky`
      : `${flagged.length} z ${ALL_FLAGGED.length} · chronologicky`;
  applySideFilter();

  if (!flagged.length) {
    const empty = document.createElement("li");
    empty.textContent = ALL_FLAGGED.length
      ? "Na této straně žádná flagovaná chyba."
      : "Žádná flagovaná chyba.";
    box.append(empty);
    return;
  }

  for (const ply of flagged) {
    const item = document.createElement("li");
    const row = document.createElement("button");
    row.type = "button";
    row.dataset.mover = ply.mover_color || "";

    const number = document.createElement("span");
    number.className = "ply";
    number.textContent = moveLabel(ply.ply, ply.mover_color);

    const move = document.createElement("span");
    move.className = "move";
    move.textContent = ply.san || ply.uci || "?";

    const cls = document.createElement("span");
    cls.className = "cls " + ply.class;
    cls.textContent = CLASS_LABEL[ply.class] || ply.class;

    const loss = document.createElement("span");
    loss.className = "loss";
    const lossLabel = document.createElement("span");
    lossLabel.className = "loss-label";
    lossLabel.textContent = "ztráta ";
    const lossVal = document.createElement("b");
    lossVal.textContent = lossValueText(ply.cp_loss);
    loss.append(lossLabel, lossVal);

    const who = ply.mover_color === "white" ? "bílý" : "černý";
    const sub = document.createElement("span");
    sub.className = "sub";
    sub.append(`táhl ${who}`);
    if (ply.best) {
      sub.append(" · místo toho ");
      const best = document.createElement("b");
      best.textContent = ply.best;
      sub.append(best);
    }

    row.title =
      `${number.textContent} ${move.textContent} · ${cls.textContent} · ` +
      `táhl ${who} · ztráta ${lossValueText(ply.cp_loss)}` +
      (ply.best ? ` · místo toho ${ply.best}` : "");
    row.setAttribute("aria-label", row.title);
    row.append(number, move, cls, loss, sub);
    row.addEventListener("click", () => select(ply, { reveal: true }));
    item.append(row);
    box.append(item);
  }
}

function renderErrors(data) {
  const plies = data.plies || [];
  // Chronological: the user walks through the game, not through a severity sort.
  ALL_FLAGGED = plies
    .filter((ply) => CLASS_COLOR[ply.class] && !isBookPly(ply))
    .sort((a, b) => Number(a.ply) - Number(b.ply));
  renderSideFilter();
  renderErrorList();
}

function renderNote(data) {
  const bits = [];
  const missing = (data.missing_plies || []).length;
  const unanalyzed = (data.unanalyzed_plies || []).length;
  if (missing) bits.push(`${missing} půltahů nemá měření (chybí druhá perspektiva).`);
  if (unanalyzed) bits.push(`${unanalyzed} půltahů engine nedoběhl.`);
  if (data.status !== "complete") {
    bits.push("Timeline je částečný; chybějící body se spojují interpolací.");
  }
  const hasMate = (data.plies || []).some(
    (ply) =>
      Math.abs(Number(ply.eval_after_white_cp) || 0) >= MATE_CP ||
      Math.abs(Number(ply.eval_before_white_cp) || 0) >= MATE_CP
  );
  if (hasMate) {
    bits.push(
      "V partii se vyskytl mat: hodnocení M je mat v N tazích a ACPL " +
        "zahrnuje mate sentinely, proto je orientační."
    );
  }
  if (povSource === "default") {
    bits.push(
      "Perspektivu hráče nešlo určit (orientace desky nebyla známá) — křivka je z pohledu bílého."
    );
  } else if (povSource === "source") {
    bits.push(
      "Perspektivu hráče nešlo určit; k dispozici je jen analýza " +
        (POV === "white" ? "bílého." : "černého.")
    );
  }
  bits.push(
    "Číselné hodnocení je vždy White POV: + = bílý, − = černý; křivka je " +
      "pravděpodobnost výhry hráče."
  );
  bits.push(
    "ACPL karta porovnává jen hry se stejnou engine politikou a detektorem; " +
      "při rozdílu ukáže „ne porovnatelné“. Hry s matem jsou zvlášť."
  );
  bits.push(
    "Šachovnice ověřuje legálnost tahů: po výběru flagu ukáže pozici po " +
      "odehraném tahu s jeho šipkou (barva = závažnost), zelená = nejlepší tah enginu; " +
      "linie enginu i přesný průběh hry se přehrávají po krocích. " +
      "Gambitové tahy z knihy jsou označené jako kniha, ne chyba. Figury: Cburnett (CC BY-SA 3.0)."
  );
  $("note").textContent = bits.join(" ");
}

async function render(data) {
  if (!POV) {
    // A report opened later (or from history) has no `pov` query parameter; the
    // service worker recorded the board side at analysis time.
    try {
      const stored = await chrome.storage.local.get({ games: [] });
      const id = data.game?.id || gameId;
      const hit = (stored.games || []).find((game) => game.id === id);
      if (hit && ["white", "black"].includes(hit.side)) {
        POV = hit.side;
        povSource = "storage";
      }
    } catch (error) {
      // Storage unavailable: fall through to the payload-based default.
    }
  }
  POV = resolvePov(data);
  if (!povSource) povSource = "default";
  $("state").hidden = true;
  $("content").hidden = false;
  stopGameReplay();
  LAST_TIMELINE = data;
  GAME_REPLAY_MODE = false;
  GAME_REPLAY_STEPS = buildGameReplaySteps(data);
  GAME_REPLAY = { index: 0, playing: false, timer: null };
  try {
    const stored = await chrome.storage.local.get({ boardSize: 320, animSpeed: "normal" });
    applyAnimSpeed(stored.animSpeed);
    applyBoardSize(stored.boardSize);
  } catch (error) {
    applyAnimSpeed("normal");
    applyBoardSize(320);
  }
  await initRailResize();
  renderHero(data);
  renderGameInfo(data);
  renderGameStat(data);
  renderQualityForGame(data);
  renderFlowSummary(data);
  drawChart(data);
  renderErrors(data);
  await loadHumanNotes();
  const initial =
    FLAGGED[0] ||
    (data.plies || []).find((ply) => typeof ply.fen_before === "string");
  if (initial) select(initial, { animate: false });
  renderNote(data);
  await renderTally();
  renderSwings(data);
  renderAggregates();
  await loadNarrativeControls();
  await loadNarrative(data.game?.id || gameId);
  syncQuickNavLinks();
  queueQuickNav();
  const hashTarget = location.hash ? document.getElementById(location.hash.slice(1)) : null;
  if (hashTarget && !hashTarget.hidden) {
    requestAnimationFrame(() => hashTarget.scrollIntoView({ block: "start" }));
  }
}

// Sticky quick nav: hide anchors whose section is absent (e.g. narrative
// without an LLM report) and keep aria-current on the section being read.
function syncQuickNavLinks() {
  const nav = $("quick-nav");
  if (!nav) return;
  for (const link of nav.querySelectorAll('a[href^="#"]')) {
    const target = document.getElementById(link.getAttribute("href").slice(1));
    link.hidden = !target || target.hidden;
  }
}

let quickNavQueued = false;
function updateQuickNav() {
  quickNavQueued = false;
  const nav = $("quick-nav");
  if (!nav || $("content").hidden) return;
  const links = [...nav.querySelectorAll('a[href^="#"]')].filter((link) => !link.hidden);
  if (!links.length) return;
  const threshold = nav.getBoundingClientRect().bottom + 24;
  let currentId = links[0].getAttribute("href").slice(1);
  for (const link of links) {
    const target = document.getElementById(link.getAttribute("href").slice(1));
    if (!target) continue;
    if (target.getBoundingClientRect().top <= threshold) currentId = link.getAttribute("href").slice(1);
  }
  const atBottom =
    window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
  if (atBottom) currentId = links[links.length - 1].getAttribute("href").slice(1);
  let activeLink = null;
  for (const link of links) {
    if (link.getAttribute("href") === "#" + currentId) {
      link.setAttribute("aria-current", "true");
      activeLink = link;
    } else {
      link.removeAttribute("aria-current");
    }
  }
  // Keep the active pill visible when the sticky bar scrolls horizontally.
  if (activeLink && nav.scrollWidth > nav.clientWidth + 1) {
    const navRect = nav.getBoundingClientRect();
    const linkRect = activeLink.getBoundingClientRect();
    if (linkRect.left < navRect.left + 4 || linkRect.right > navRect.right - 4) {
      nav.scrollLeft += linkRect.left - navRect.left - 16;
    }
  }
}
function queueQuickNav() {
  if (quickNavQueued) return;
  quickNavQueued = true;
  requestAnimationFrame(updateQuickNav);
}
window.addEventListener("scroll", queueQuickNav, { passive: true });
window.addEventListener("resize", queueQuickNav);

async function load(refresh) {
  if (!gameId) {
    setState("Chybí ID hry v adrese. Otevři stránku z panelu na lichess.org.", "error");
    return;
  }
  $("gid").textContent = gameId;
  // Use the depth of the stored analysis so timeline and narrative share one
  // engine run; fall back to the bridge default (14) when history has none.
  let depth = null;
  try {
    const stored = await chrome.storage.local.get({ games: [] });
    const hit = (stored.games || []).find((item) => item.id === gameId);
    if (hit && [8, 10, 12, 14, 16, 18, 20].includes(Number(hit.depth))) {
      depth = Number(hit.depth);
    }
  } catch (error) {
    // Storage unavailable: timeline uses the bridge default depth.
  }
  GAME_DEPTH = depth;
  setupReanalysis();
  setState("Počítám timeline… studená cache znamená analýzu obou barev (až ~30 s).");
  const slow = setTimeout(() => {
    setState("Pořád počítám — bridge dopočítává druhou perspektivu…");
  }, 4000);

  let response;
  try {
    response = await chrome.runtime.sendMessage({
      type: "timeline",
      gameId,
      refresh: Boolean(refresh),
      depth: GAME_DEPTH || undefined,
    });
  } catch (error) {
    response = { ok: false, error: String(error.message || error) };
  }
  clearTimeout(slow);

  if (!response?.ok) {
    setState(
      "Timeline se nepodařilo načíst: " +
        (response?.error || "bez odpovědi") +
        ". Běží bridge na 127.0.0.1?",
      "error"
    );
    addStateAction("Zkusit znovu", () => load(true));
    return;
  }

  await render(response.data);
}

$("session-new").addEventListener("click", async () => {
  await chrome.storage.local.set({ sessionStart: Date.now() });
  await renderTally();
  renderAggregates();
});

$("session-end").addEventListener("click", async () => {
  await chrome.storage.local.set({ sessionStart: null });
  await renderTally();
  renderAggregates();
});

$("cum-reset").addEventListener("click", async () => {
  await chrome.storage.local.set({ cumulativeStart: Date.now() });
  await renderTally();
  renderAggregates();
});

$("speed").addEventListener("change", async (event) => {
  speedFilter = event.target.value;
  await renderTally();
  renderAggregates();
});

const NV_KEYS = {
  "Co se stalo": "story",
  "Klíčový moment": "moment",
  "Co se povedlo": "worked",
  "Do další hry": "next",
};
// Move tokens such as "12. Rg1", "12... Qxf2+", "12\u2026 Qxf2+" or "13. Kd1".
// The ellipsis escape covers the typographic ellipsis some LLM outputs use.
const NV_MOVE =
  /(\b\d{1,3}(?:\.{1,3}|\u2026)\s?(?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)[+#]?)/g;

function parseMoveToken(token) {
  const m = /^(\d{1,3})(\.{1,3}|\u2026)\s*(.+)$/.exec(String(token || "").trim());
  if (!m) return null;
  const number = Number(m[1]);
  const black = m[2].length > 1 || m[2] === "\u2026";
  return { ply: black ? number * 2 : number * 2 - 1, san: normSan(m[3]) };
}

// Resolve a narrative token such as "14... Rhe8" to a measured ply. Prefer a
// flagged move (the story talks about errors), fall back to any timeline ply.
function narrativeTarget(token) {
  const parsed = parseMoveToken(token);
  if (!parsed) return null;
  const plies = LAST_TIMELINE?.plies || [];
  const pool = [...ALL_FLAGGED, ...plies];
  // Also resolve "správně bylo 9... Be7": that is `best` of the same ply.
  return (
    pool.find((item) => Number(item.ply) === parsed.ply && normSan(item.san) === parsed.san) ||
    pool.find((item) => Number(item.ply) === parsed.ply && normSan(item.best) === parsed.san) ||
    null
  );
}

function parseNarrativeSections(text) {
  const sections = [];
  let current = null;
  for (const raw of String(text || "").split(/\r?\n/)) {
    const line = raw.trim();
    const head = /^##\s+(.+)$/.exec(line);
    if (head) {
      current = { title: head[1].trim(), paras: [""] };
      sections.push(current);
    } else if (!current) {
      if (line) {
        current = { title: "", paras: [line] };
        sections.push(current);
      }
    } else if (!line) {
      if (current.paras[current.paras.length - 1]) current.paras.push("");
    } else {
      const i = current.paras.length - 1;
      current.paras[i] = current.paras[i] ? current.paras[i] + " " + line : line;
    }
  }
  return sections;
}

// Narrative section priority for the per-move box: a move described in
// "Kriticke momenty" (deep) / "Klicovy moment" (compact) wins over a mention
// in another section.
function narrativeSectionRank(title) {
  const t = String(title || "");
  if (/kritick/i.test(t) && /moment|zlom/i.test(t)) return 0;
  if (/kl[ií][cč]ov/i.test(t)) return 1;
  return 2;
}

const MOMENT_PRIMARY_VERB =
  /(?:zahr[aá]l[aai]?|p[rř]i[šs](?:el[aai]?|lo)|odpov[ěe]d[ěe]l[aai]?|ud[ěe]lal[aai]?)(?:\s+jsi)?\s*$/i;
const MOMENT_ALT_MARKER =
  /(?:spr[aá]vn[ěe]|m[íi]sto|nejlep[šs][íi]|m[ěe]lo\s+b[ýy]t|b[ýy]valo|bylo|b[ýy]t|varianta|pokra[čc]uje|mohl[aai]?|sta[čc]ilo)\s*$/i;

// Index narrative paragraphs to flagged plies. Each paragraph has one primary
// ply (the move the sentence is about, e.g. after "zahral / prisel / odpovedel")
// and secondary mentions for other flagged moves it names.
function buildMomentNarration(sections) {
  const primary = new Map();
  const secondary = new Map();
  const plies = LAST_TIMELINE?.plies || [];
  const byPly = new Map(plies.map((item) => [Number(item.ply), item]));
  for (const section of sections || []) {
    const rank = narrativeSectionRank(section.title);
    for (const text of (section.paras || []).filter(Boolean)) {
      const refs = [];
      for (const match of text.matchAll(NV_MOVE)) {
        const parsed = parseMoveToken(match[1]);
        if (!parsed) continue;
        const row = byPly.get(parsed.ply);
        if (!row) continue;
        const playedHit = normSan(row.san) === parsed.san;
        const bestHit = normSan(row.best) === parsed.san;
        if (!playedHit && !bestHit) continue;
        refs.push({
          index: match.index,
          ply: parsed.ply,
          playedHit,
          bestHit,
          flagged: Boolean(CLASS_COLOR[row.class]),
        });
      }
      const flaggedRefs = refs.filter((ref) => ref.flagged);
      if (!flaggedRefs.length) continue;
      let chosen = null;
      for (const ref of flaggedRefs) {
        const before = text
          .slice(Math.max(0, ref.index - 40), ref.index)
          .replace(/\s+$/g, "");
        let score = 0;
        if (MOMENT_PRIMARY_VERB.test(before)) score += 3;
        if (MOMENT_ALT_MARKER.test(before)) score -= 3;
        if (!ref.playedHit && ref.bestHit) score -= 1;
        if (!chosen || score > chosen.score) chosen = { ref, score };
      }
      const target = chosen.ref.ply;
      const item = { text, title: section.title || "", rank };
      const existing = primary.get(target);
      if (!existing || rank < existing.rank) primary.set(target, item);
      const seen = new Set([target]);
      for (const ref of flaggedRefs) {
        if (seen.has(ref.ply)) continue;
        seen.add(ref.ply);
        const list = secondary.get(ref.ply) || [];
        if (!list.some((entry) => entry.text === text)) list.push(item);
        list.sort((a, b) => a.rank - b.rank);
        secondary.set(ref.ply, list);
      }
    }
  }
  return { primary, secondary };
}

function setMomentNarrative(text) {
  NARRATIVE_TEXT = String(text || "");
  NARRATIVE_STATE = NARRATIVE_TEXT ? "ready" : "empty";
  MOMENT_NARRATION = NARRATIVE_TEXT
    ? buildMomentNarration(parseNarrativeSections(NARRATIVE_TEXT))
    : null;
  refreshMomentPanel();
}

function clearMomentNarrative() {
  NARRATIVE_TEXT = "";
  MOMENT_NARRATION = null;
  NARRATIVE_STATE = "empty";
  refreshMomentPanel();
}

// Text -> DOM bez innerHTML: "## Nadpis" = sekce, prázdný řádek = odstavec,
// tahy typu "23. Nf3" se zvýrazní a flagované jsou klikací na board.
function appendWithMoves(parent, text) {
  let last = 0;
  for (const m of text.matchAll(NV_MOVE)) {
    if (m.index > last) parent.append(text.slice(last, m.index));
    const target = narrativeTarget(m[0]);
    const node = document.createElement(target ? "button" : "span");
    node.className = "nv-mv";
    node.textContent = m[0];
    if (target) {
      node.type = "button";
      node.title = "Zobrazit tah na šachovnici";
      node.setAttribute("aria-label", `Zobrazit tah ${m[0]} na šachovnici`);
      node.addEventListener("click", () => select(target, { reveal: true }));
    }
    parent.append(node);
    last = m.index + m[0].length;
  }
  if (last < text.length) parent.append(text.slice(last));
}

function renderNarrative(box, text) {
  box.textContent = "";
  for (const sec of parseNarrativeSections(text)) {
    // Untitled lead-in lines are plain blocks, not unnamed <section> landmarks.
    const node = document.createElement(sec.title ? "section" : "div");
    node.className = "nv-sec";
    node.dataset.key = NV_KEYS[sec.title] || "other";
    if (sec.title) {
      const h = document.createElement("h3");
      h.className = "nv-h";
      h.textContent = sec.title;
      node.append(h);
    }
    for (const para of sec.paras.filter(Boolean)) {
      const p = document.createElement("p");
      p.className = "nv-p";
      appendWithMoves(p, para);
      node.append(p);
    }
    box.append(node);
  }
}

function narrativeNote(box, className, text) {
  box.textContent = "";
  const note = document.createElement("div");
  note.className = className;
  note.textContent = text;
  box.append(note);
}

function narrativeFingerprint(text) {
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return `${(hash >>> 0).toString(16)}:${text.length}`;
}

// LLM narrative reports are saved only when the user clicks the export button;
// identical content already saved to the same path is not downloaded again
// unless the user forces a manual re-download.
async function saveNarrativeMd(id, data, force = false) {
  if (!chrome.downloads?.download) {
    throw new Error("API chrome.downloads není dostupné");
  }
  const stored = await chrome.storage.local.get({ mdDir: LcbDownloads.DEFAULT_DIR });
  const dir = LcbDownloads.normalizeDir(stored.mdDir);
  const color = data.color || POV || "white";
  const depth = Number(data.depth || GAME_DEPTH || 14);
  const path = `${dir}/analyza_${id}_${color}_d${depth}.md`;
  const fingerprint = narrativeFingerprint(data.report);
  const key = `narrativeMd:${id}:${color}:${depth}`;
  const previous = (await chrome.storage.local.get(key))[key];
  if (!force && previous && previous.path === path && previous.fingerprint === fingerprint) {
    return { saved: false, path };
  }
  const blob = new Blob([data.report], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  try {
    await chrome.downloads.download({
      url,
      filename: path,
      conflictAction: "overwrite",
      saveAs: false,
    });
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
  await chrome.storage.local.set({ [key]: { path, fingerprint, ts: Date.now() } });
  return { saved: true, path };
}

async function loadNarrativeControls() {
  const depthSel = $("narrative-depth");
  const profileSel = $("narrative-profile");
  const editorSel = $("narrative-editor-profile");
  const note = $("narrative-controls-note");
  let response;
  try {
    response = await chrome.runtime.sendMessage({ type: "llmStatus" });
  } catch (error) {
    response = { ok: false, error: String(error?.message || error) };
  }
  if (!response?.ok) {
    note.textContent = "LLM nastavení bridge není dostupné (použije se uložené nastavení).";
    return;
  }
  const data = response.data || {};
  const selected = data.selected || {};
  const profiles = (data.profiles || []).filter((item) => item.id !== "custom");
  const customSelected = selected.profile === "custom";

  profileSel.textContent = "";
  if (customSelected) {
    const item = document.createElement("option");
    item.value = "";
    item.textContent = "Vlastní podle nastavení (options)";
    profileSel.append(item);
  }
  for (const item of profiles) {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = `${item.label}${item.available ? "" : " (klíč není nastaven)"}`;
    profileSel.append(option);
  }
  profileSel.value = customSelected ? "" : selected.profile || "default";
  if (!profileSel.value && !customSelected) profileSel.value = "default";

  editorSel.textContent = "";
  const same = document.createElement("option");
  same.value = "";
  same.textContent = "stejný jako draft";
  editorSel.append(same);
  for (const item of profiles) {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = item.label;
    editorSel.append(option);
  }
  editorSel.value =
    selected.editor_profile &&
    selected.editor_profile !== "custom" &&
    profiles.some((item) => item.id === selected.editor_profile)
      ? selected.editor_profile
      : "";
  depthSel.value = selected.depth || "compact";
  syncNarrativeConfig();
  const activeProfile = profiles.find((item) => item.id === profileSel.value);
  note.textContent = activeProfile
    ? `Pro další generování: ${depthSel.value} · ${activeProfile.model || activeProfile.label}`
    : `Pro další generování: ${depthSel.value}`;
}

function syncNarrativeConfig() {
  NARRATIVE_CONFIG = {
    depth: $("narrative-depth").value || "compact",
    profile: $("narrative-profile").value || "",
    editorProfile:
      $("narrative-editor-profile").value !== undefined
        ? $("narrative-editor-profile").value
        : "",
    useHistory: $("narrative-history") ? $("narrative-history").checked : true,
  };
}

async function loadDeepRecommendation(id) {
  const box = $("narrative-recommendation");
  if (!box) return;
  if (!id) {
    box.textContent = "";
    return;
  }
  box.textContent = "Načítám doporučení hloubky…";
  try {
    const response = await chrome.runtime.sendMessage({
      type: "deepRecommendation",
      gameId: id,
      color: POV || undefined,
      depth: GAME_DEPTH || undefined,
      includeHistory: NARRATIVE_CONFIG.useHistory !== false,
    });
    if (!response?.ok) {
      throw new Error(response?.error || "doporučení není dostupné");
    }
    const data = response.data || {};
    const label =
      data.recommended === "deep"
        ? "Doporučeno: deep (více faktů + historie)"
        : "Doporučeno: compact (bez silného signálu pro deep)";
    const reasons = (data.reasons || [])
      .map((item) => item.text)
      .filter(Boolean);
    const history = data.history_signals || {};
    let historyNote = "historie vypnutá";
    if (history.used) {
      historyNote = history.available
        ? `historie: ${history.prior_games} předchozích her`
        : "historie: zatím žádná předchozí hra";
    }
    box.textContent = [label, historyNote, ...reasons].join(" · ");
    box.title = reasons.length
      ? reasons.join("\n")
      : "Žádný silný signál pro deep; hra je krátká a bez velkých zvratů.";
    box.dataset.recommended = data.recommended || "";
  } catch (error) {
    box.textContent = "Doporučení hloubky není dostupné";
    box.title = String(error?.message || error);
    box.dataset.recommended = "";
  }
}

async function loadNarrative(id, mode = "cached") {
  // mode: "cached"   -> show stored/report narrative only, never call an LLM;
  //       "generate" -> user opted in: generate when no cached narrative exists;
  //       "refresh"  -> user opted in: force regeneration.
  if (!id) return;
  const box = $("narrative-text");
  const retry = $("narrative-retry");
  const exportBtn = $("narrative-export");
  const optedIn = mode === "generate" || mode === "refresh";
  $("narrative").hidden = false;
  loadDeepRecommendation(id);
  $("narrative-meta").textContent = "";
  box.textContent = "";
  box.setAttribute("aria-busy", "true");
  for (let i = 0; i < 3; i += 1) {
    const skel = document.createElement("div");
    skel.className = "nv-skel";
    box.append(skel);
  }
  retry.disabled = true;
  retry.textContent = "Vygenerovat rozbor";
  retry.onclick = () => loadNarrative(id, "generate");
  exportBtn.hidden = true;
  NARRATIVE_STATE = "loading";
  refreshMomentPanel();
  try {
    const response = await chrome.runtime.sendMessage({
      type: "narrative",
      gameId: id,
      color: POV,
      depth: GAME_DEPTH || undefined,
      generate: optedIn || undefined,
      refresh: mode === "refresh" || undefined,
      narrativeDepth: NARRATIVE_CONFIG.depth || undefined,
      profile: NARRATIVE_CONFIG.profile || undefined,
      editorProfile:
        NARRATIVE_CONFIG.editorProfile !== undefined
          ? NARRATIVE_CONFIG.editorProfile
          : undefined,
      includeHistory: NARRATIVE_CONFIG.useHistory !== false,
    });
    const data = response?.data;
    if (response?.ok && data?.status === "not_generated" && !data.report) {
      // Cache miss: no LLM request was made. Generation needs another click.
      narrativeNote(
        box,
        "nv-empty",
        "Rozbor zatím není vygenerovaný ani uložený. Tlačítko „Vygenerovat rozbor“ odešle tahy a fakta hry externímu LLM providerovi."
      );
      retry.textContent = "Vygenerovat rozbor";
      retry.onclick = () => loadNarrative(id, "generate");
      clearMomentNarrative();
      return;
    }
    if (!response?.ok || !data?.report) {
      const reason = response?.ok
        ? "LLM provider nevrátil text rozboru"
        : response?.error || "bez odpovědi";
      narrativeNote(
        box,
        "nv-empty",
        `Rozbor se nepodařilo vygenerovat: ${reason}. Data a grafy níže zůstávají platné — zkus „Vygenerovat znovu“.`
      );
      if (optedIn) {
        retry.textContent = "Vygenerovat znovu";
        retry.onclick = () => loadNarrative(id, mode === "refresh" ? "refresh" : "generate");
      }
      clearMomentNarrative();
      return;
    }
    if (data.publishable === false) {
      // Shared publication gate: hard-invalid text is diagnostic only, never
      // shown as a finished narrative and never exportable.
      narrativeNote(
        box,
        "nv-empty",
        "Rozbor neprošel publikačním gate (zůstaly tvrdé chyby kontraktu), proto se nezobrazí jako hotový rozbor. Data a grafy níže zůstávají platné — zkus „Vygenerovat znovu“."
      );
      retry.textContent = "Vygenerovat znovu";
      retry.onclick = () => loadNarrative(id, mode === "refresh" ? "refresh" : "generate");
      clearMomentNarrative();
      return;
    }
    renderNarrative(box, data.report);
    setMomentNarrative(data.report);
    const costText =
      typeof data.cost_usd === "number" && Number.isFinite(data.cost_usd)
        ? ` · $${data.cost_usd.toFixed(6).replace(/0+$/, "").replace(/\.$/, "")}`
        : "";
    const assuranceText =
      data.validation_profile === "deep_claim_audited"
        ? " · ověření: claim audit (deep)"
        : data.validation_profile === "compact_textual"
          ? " · ověření: textové (compact)"
          : "";
    const metaText =
      `${data.provider || "neznámý provider"}` +
      (data.model ? ` · ${data.model}` : "") +
      (data.narrative_depth ? ` · ${data.narrative_depth}` : "") +
      assuranceText +
      ` · ${data.chars || 0} znaků` +
      costText +
      (data.status ? ` · ${data.status}` : "") +
      (data.source === "generated" ? " · nově vygenerováno" : "");
    $("narrative-meta").textContent = metaText;
    retry.textContent = "Vygenerovat znovu";
    retry.onclick = () => loadNarrative(id, "refresh");
    exportBtn.hidden = false;
    exportBtn.onclick = async () => {
      try {
        await saveNarrativeMd(id, data, true);
        $("narrative-meta").textContent = metaText + " · uloženo ručně";
      } catch (error) {
        $("narrative-meta").textContent = metaText + " · ruční uložení selhalo";
      }
    };
  } catch (error) {
    narrativeNote(box, "nv-empty", "Rozbor se nepodařilo načíst: " + (error?.message || "bez odpovědi"));
    clearMomentNarrative();
  } finally {
    box.removeAttribute("aria-busy");
    retry.disabled = false;
  }
}

function applyBoardSize(size) {
  REQUESTED_BOARD = Number(size) || 320;
  // On narrow screens the fixed-size board must not push past the viewport.
  const limit =
    window.innerWidth <= 560
      ? Math.max(200, Math.min(520, window.innerWidth - 96))
      : 520;
  const value = Math.max(200, Math.min(limit, REQUESTED_BOARD));
  const flow = $("game-flow");
  if (flow) flow.style.setProperty("--board-size", value + "px");
  $("board").style.width = value + "px";
  $("board").style.height = value + "px";
  $("eval-bar").style.width = "22px";
  $("eval-bar").style.height = value + "px";
  $("board-resize").style.height = value + "px";
  $("board-resize").setAttribute("aria-valuenow", String(Math.round(value)));
  syncFlowFit();
  if (RAIL_WIDTH > 0) applyRailWidth(RAIL_WIDTH);
  queueChartRedraw();
}

const RAIL_MIN = 280;
const RAIL_MAX = 680;
let RAIL_WIDTH = 0;

function railBounds() {
  const flow = $("game-flow");
  if (!flow) return null;
  const boardW =
    flow.querySelector(".board-col")?.getBoundingClientRect().width ||
    (parseFloat(getComputedStyle($("board")).width) || 320) + 72;
  const gap = parseFloat(getComputedStyle(flow).columnGap) || 16;
  const max = Math.max(
    RAIL_MIN,
    Math.min(RAIL_MAX, Math.floor(flow.clientWidth - boardW - 2 * gap - 260))
  );
  return { min: RAIL_MIN, max };
}

function railDefaultWidth() {
  const flow = $("game-flow");
  if (!flow) return 460;
  const boardW =
    flow.querySelector(".board-col")?.getBoundingClientRect().width ||
    (parseFloat(getComputedStyle($("board")).width) || 320) + 72;
  const gap = parseFloat(getComputedStyle(flow).columnGap) || 16;
  const balanced = (flow.clientWidth - boardW - 2 * gap) / 2;
  return Math.round(Math.max(RAIL_MIN, Math.min(RAIL_MAX, balanced)));
}

function applyRailWidth(value, opts = {}) {
  const bounds = railBounds();
  if (!bounds) return 0;
  const px = Math.round(
    Math.max(bounds.min, Math.min(bounds.max, Number(value) || railDefaultWidth()))
  );
  RAIL_WIDTH = px;
  const flow = $("game-flow");
  if (flow) flow.style.setProperty("--rail-w", `${px}px`);
  const handle = $("rail-resize");
  if (handle) {
    handle.setAttribute("aria-valuenow", String(px));
    handle.setAttribute("aria-valuemin", String(bounds.min));
    handle.setAttribute("aria-valuemax", String(bounds.max));
  }
  if (opts.persist) {
    try {
      chrome.storage.local.set({ railWidth: px });
    } catch (error) {
      // Storage unavailable: keep the in-memory width for this page.
    }
  }
  return px;
}

async function initRailResize() {
  let saved = 0;
  try {
    const stored = await chrome.storage.local.get({ railWidth: 0 });
    saved = Number(stored.railWidth) || 0;
  } catch (error) {
    saved = 0;
  }
  applyRailWidth(saved || railDefaultWidth());
}

// Pick the stage layout that fits the current width: three columns
// (chart | board | card) when both side columns get >= 300px, otherwise the
// paired board+card row with the chart below, or a single stacked column.
function syncFlowFit() {
  const flow = $("game-flow");
  if (!flow) return;
  const boardW = (parseFloat($("board").style.width) || 320) + 72;
  const inner = flow.clientWidth;
  if (!inner) return;
  const gap = parseFloat(getComputedStyle(flow).columnGap) || 16;
  const stacked = inner < boardW + 230 + gap;
  const threeCol = window.matchMedia("(min-width: 1160px)").matches;
  const cramped = !stacked && threeCol && inner < boardW + 600 + 2 * gap;
  flow.classList.toggle("flow-stack", stacked);
  flow.classList.toggle("flow-cramped", cramped);
}

let chartRedrawQueued = false;
function queueChartRedraw() {
  if (!LAST_TIMELINE || chartRedrawQueued) return;
  chartRedrawQueued = true;
  requestAnimationFrame(() => {
    chartRedrawQueued = false;
    if (LAST_TIMELINE && !$("content").hidden) drawChart(LAST_TIMELINE);
  });
}

let REQUESTED_BOARD = 320;
window.addEventListener("resize", () => applyBoardSize(REQUESTED_BOARD));

async function commitBoardSize() {
  const size = parseFloat(getComputedStyle($("board")).width) || 320;
  await chrome.storage.local.set({ boardSize: Math.round(size) });
}

$("board-resize").addEventListener("keydown", (event) => {
  const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
  if (!keys.includes(event.key)) return;
  event.preventDefault();
  event.stopPropagation();
  const current = parseFloat(getComputedStyle($("board")).width) || 320;
  const step = event.shiftKey ? 40 : 20;
  const next =
    event.key === "Home"
      ? 200
      : event.key === "End"
        ? 520
        : current + (event.key === "ArrowRight" ? step : -step);
  applyBoardSize(next);
  commitBoardSize();
});

$("board-resize").addEventListener("pointerdown", (event) => {
  event.preventDefault();
  const startX = event.clientX;
  const startSize = parseFloat(getComputedStyle($("board")).width) || 320;
  const move = (e) => applyBoardSize(startSize + (e.clientX - startX));
  const up = async (e) => {
    document.removeEventListener("pointermove", move);
    document.removeEventListener("pointerup", up);
    applyBoardSize(startSize + (e.clientX - startX));
    await commitBoardSize();
  };
  document.addEventListener("pointermove", move);
  document.addEventListener("pointerup", up);
});

const railResize = $("rail-resize");
if (railResize) {
  const railActive = () => {
    const flow = $("game-flow");
    return Boolean(
      flow &&
        window.matchMedia("(min-width: 1160px)").matches &&
        !flow.classList.contains("flow-stack") &&
        !flow.classList.contains("flow-cramped")
    );
  };
  railResize.addEventListener("dblclick", () => {
    if (!railActive()) return;
    applyRailWidth(railDefaultWidth(), { persist: true });
  });
  railResize.addEventListener("keydown", (event) => {
    if (!railActive()) return;
    const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
    if (!keys.includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    const bounds = railBounds();
    if (!bounds) return;
    const current = RAIL_WIDTH || railDefaultWidth();
    const step = event.shiftKey ? 40 : 20;
    const next =
      event.key === "Home"
        ? bounds.min
        : event.key === "End"
          ? bounds.max
          : event.key === "ArrowLeft"
            ? current + step
            : current - step;
    applyRailWidth(next, { persist: true });
  });
  railResize.addEventListener("pointerdown", (event) => {
    if (!railActive()) return;
    event.preventDefault();
    railResize.setPointerCapture?.(event.pointerId);
    railResize.classList.add("dragging");
    const startX = event.clientX;
    const startWidth = $("detail-col")?.getBoundingClientRect().width || RAIL_WIDTH || 460;
    const move = (e) => applyRailWidth(startWidth + (startX - e.clientX));
    const up = (e) => {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      document.removeEventListener("pointercancel", up);
      railResize.classList.remove("dragging");
      applyRailWidth(startWidth + (startX - e.clientX), { persist: true });
      try {
        railResize.releasePointerCapture?.(event.pointerId);
      } catch (error) {
        // Pointer capture may already be released by the browser.
      }
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
    document.addEventListener("pointercancel", up);
  });
}

document.addEventListener("keydown", (event) => {
  const target = event.target && event.target.nodeType === 1 ? event.target : null;
  if (
    target &&
    target.matches("input, select, textarea, #board-resize, #rail-resize, [contenteditable='true']")
  ) {
    return;
  }
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const key = event.key;
  const isSpace = key === " " || key === "Spacebar" || event.code === "Space";
  const onControl = Boolean(
    target && target.closest("button, a, summary, [role='button'], [role='tab']")
  );
  const chartMarker = Boolean(target && target.closest("#chart g[data-ply]"));
  if (GAME_REPLAY_MODE && GAME_REPLAY && GAME_REPLAY_STEPS.length) {
    if (isSpace && !onControl) {
      event.preventDefault();
      if (!event.repeat) toggleGameReplayPlayback();
      return;
    }
    if (
      ["ArrowLeft", "ArrowRight", "Home", "End"].includes(key) &&
      (!onControl || chartMarker)
    ) {
      event.preventDefault();
      stopGameReplay();
      if (key === "Home") jumpGameReplay(0);
      else if (key === "End") jumpGameReplay(GAME_REPLAY_STEPS.length);
      else if (key === "ArrowLeft") jumpGameReplay((GAME_REPLAY.index || 0) - 1);
      else jumpGameReplay((GAME_REPLAY.index || 0) + 1);
      return;
    }
  }
  if (!GAME_REPLAY_MODE && PV_PLAYER && ((key === "," || key === "." || key === "0") || (isSpace && !onControl))) {
    event.preventDefault();
    if (key === ",") {
      stopPvPlayback();
      stepPv(-1);
    } else if (key === ".") {
      stopPvPlayback();
      stepPv(1);
    } else if (key === "0") {
      stopPvPlayback();
      showPvStep(0);
    } else if (!event.repeat) {
      togglePvPlayback();
    }
    updatePvUi();
    return;
  }
  if (!event.shiftKey && !onControl && (key === "n" || key === "N")) {
    const queue = noteGapQueue();
    if (queue.length) {
      event.preventDefault();
      goToNextNoteGap();
      return;
    }
  }
  if (!FLAGGED.length) return;
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(key)) return;
  if (onControl && !chartMarker) return;
  let index = FLAGGED.findIndex(
    (ply) => Number(ply.ply) === Number(CURRENT_PLY?.ply)
  );
  const onFlagged = index >= 0;
  if (!onFlagged) {
    const current = Number(CURRENT_PLY?.ply) || 0;
    index = FLAGGED.findIndex((ply) => Number(ply.ply) >= current);
    if (index < 0) index = FLAGGED.length - 1;
  }
  const next =
    key === "Home"
      ? 0
      : key === "End"
        ? FLAGGED.length - 1
        : key === "ArrowRight"
          ? Math.min(FLAGGED.length - 1, index + (onFlagged ? 1 : 0))
          : Math.max(0, index - 1);
  event.preventDefault();
  select(FLAGGED[next], { reveal: true });
  if (chartMarker) {
    const marker = $("chart").querySelector(`g[data-ply="${FLAGGED[next].ply}"]`);
    if (marker) marker.focus({ preventScroll: true });
  }
});

async function runPositionDeepDive() {
  const ply = CURRENT_PLY;
  const button = $("position-run");
  const status = $("position-status");
  const result = $("position-result");
  if (!ply?.fen_before) {
    status.textContent = "Nejdřív vyber tah v grafu nebo seznamu chyb.";
    return;
  }
  const depth = Number($("position-depth").value) || 20;
  const label = moveLabel(ply.ply, ply.mover_color);
  button.disabled = true;
  result.hidden = true;
  result.textContent = "";
  status.textContent = `Počítám pozici před ${label} na hloubce ${depth} (MultiPV 3)…`;
  try {
    const response = await chrome.runtime.sendMessage({
      type: "positionDeepDive",
      fen: ply.fen_before,
      depth,
      multipv: 3,
    });
    if (!response?.ok) throw new Error(response?.error || "bridge neodpověděl");
    const data = response.data || {};
    result.textContent = "";
    const head = document.createElement("div");
    head.className = "axis-note";
    head.textContent =
      `Derived analýza pozice před ${label} na hloubce ${depth}; ` +
      `strana na tahu: ${data.side_to_move === "black" ? "černý" : "bílý"}, ` +
      "hodnocení z její perspektivy. Nemění ACPL ani klasifikaci partie.";
    result.append(head);
    const lines = Array.isArray(data.lines) ? data.lines : [];
    if (!lines.length) {
      const empty = document.createElement("div");
      empty.className = "position-line";
      empty.textContent = "Engine nevrátil žádné řádky (koncová pozice nebo timeout).";
      result.append(empty);
    }
    for (const line of lines) {
      const row = document.createElement("div");
      row.className = "position-line";
      let evalText = "?";
      if (line.mate !== null && line.mate !== undefined) {
        evalText = `${line.mate > 0 ? "+" : "-"}M${Math.abs(Number(line.mate))}`;
      } else if (typeof line.score_cp === "number") {
        const pawns = (line.score_cp / 100).toFixed(2);
        evalText = line.score_cp > 0 ? `+${pawns}` : pawns;
      }
      const pv = (line.pv_san || []).join(" ");
      row.textContent = `${line.rank || "?"}. ${evalText}${pv ? ` · ${pv}` : ""}`;
      result.append(row);
    }
    result.hidden = false;
    status.textContent = `Hotovo: ${label}, hloubka ${depth}.`;
  } catch (error) {
    status.textContent = `Analýza pozice selhala: ${error?.message || error}`;
  } finally {
    button.disabled = false;
  }
}

for (const id of ["narrative-depth", "narrative-profile", "narrative-editor-profile"]) {
  $(id).addEventListener("change", async () => {
    syncNarrativeConfig();
    $("narrative-controls-note").textContent =
      `Pro další generování: ${NARRATIVE_CONFIG.depth}`;
    if (gameId) await loadNarrative(gameId, "cached");
  });
}
if ($("narrative-history")) {
  $("narrative-history").addEventListener("change", async () => {
    syncNarrativeConfig();
    if (gameId) await loadDeepRecommendation(gameId);
  });
}
$("reanalysis-run").addEventListener("click", runReanalysis);
$("position-run").addEventListener("click", runPositionDeepDive);

// Human-feedback note listeners (game-level box; per-move editors are built in select()).
$("game-note-text").addEventListener("input", (event) => {
  setNoteDraft(noteKey("game", "game"), event.target.value);
  GAME_NOTE_ERROR = "";
  paintGameNoteBox();
});
$("game-note-text").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    saveGameNote();
  }
});
$("game-note-save").addEventListener("click", saveGameNote);
$("note-next-gap")?.addEventListener("click", goToNextNoteGap);
$("note-export-json")?.addEventListener("click", exportNotesJson);
$("note-export-md")?.addEventListener("click", exportNotesMd);
window.addEventListener("pagehide", () => {
  if (NOTE_DRAFT_TIMER) {
    clearTimeout(NOTE_DRAFT_TIMER);
    NOTE_DRAFT_TIMER = null;
  }
  persistNoteDraftsNow();
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") persistNoteDraftsNow();
});

load(false);
