// UX Tier 1A pure helpers for human-feedback notes (drafts, coverage, export).
// No DOM, no network, no LLM. Usable from the extension page and from Node tests.
(function (root) {
  const DRAFT_PREFIX = "lcb.noteDraft.v1:";
  const FLAG_CLASSES = { blunder: 0, mistake: 1, inaccuracy: 2 };

  function draftStorageKey(gameId) {
    return DRAFT_PREFIX + String(gameId || "");
  }

  function noteKey(kind, id) {
    return (kind === "game" ? "g:" : "m:") + String(id);
  }

  function parseDrafts(raw) {
    let obj = raw;
    if (typeof raw === "string") {
      try {
        obj = JSON.parse(raw);
      } catch (error) {
        return {};
      }
    }
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) return {};
    const out = {};
    for (const [key, entry] of Object.entries(obj)) {
      if (!key || !entry || typeof entry !== "object" || Array.isArray(entry)) continue;
      if (typeof entry.text !== "string") continue;
      out[key] = {
        text: entry.text,
        updatedAt: typeof entry.updatedAt === "string" ? entry.updatedAt : "",
      };
    }
    return out;
  }

  function serializeDrafts(drafts) {
    const out = {};
    if (!drafts) return out;
    const entries = drafts instanceof Map ? drafts.entries() : Object.entries(drafts);
    for (const [key, value] of entries) {
      if (!key) continue;
      if (typeof value === "string") {
        out[key] = { text: value, updatedAt: "" };
      } else if (value && typeof value === "object" && typeof value.text === "string") {
        out[key] = {
          text: value.text,
          updatedAt: typeof value.updatedAt === "string" ? value.updatedAt : "",
        };
      }
    }
    return out;
  }

  function isDraftDirty(draftText, savedText) {
    return typeof draftText === "string" && draftText.trim() !== String(savedText ?? "").trim();
  }

  function normalizeNotesDoc(doc) {
    const src = doc && typeof doc === "object" ? doc : {};
    const gameNotes = Array.isArray(src.game_notes) ? src.game_notes.slice() : [];
    const moveNotes = Array.isArray(src.move_notes)
      ? src.move_notes.slice().sort((a, b) => Number(a?.ply || 0) - Number(b?.ply || 0))
      : [];
    return {
      schema: typeof src.schema === "string" ? src.schema : "human_notes_v1",
      game_id: typeof src.game_id === "string" ? src.game_id : "",
      updated: typeof src.updated === "string" ? src.updated : "",
      game_notes: gameNotes,
      move_notes: moveNotes,
    };
  }

  function moveNotesOf(notes) {
    if (Array.isArray(notes)) return notes;
    if (notes && typeof notes === "object" && Array.isArray(notes.move_notes)) {
      return notes.move_notes;
    }
    return [];
  }

  function gameNotesOf(notes) {
    if (notes && typeof notes === "object" && Array.isArray(notes.game_notes)) {
      return notes.game_notes;
    }
    return [];
  }

  function moverColorOf(ply) {
    if (ply && (ply.mover_color === "white" || ply.mover_color === "black")) {
      return ply.mover_color;
    }
    const n = Number(ply?.ply);
    if (!Number.isFinite(n)) return "";
    return n % 2 === 1 ? "white" : "black";
  }

  function patternsOf(ply) {
    let raw = ply?.patterns;
    if (!Array.isArray(raw)) raw = ply?.pattern_matches;
    if (!Array.isArray(raw)) raw = ply?.pattern_ids;
    if (!Array.isArray(raw)) return [];
    const out = [];
    for (const item of raw) {
      const id = typeof item === "string" ? item : item && (item.id || item.pattern_id);
      if (typeof id === "string" && id.trim()) out.push(id.trim());
    }
    return out;
  }

  function isFlaggedPly(ply) {
    return Boolean(ply && Object.prototype.hasOwnProperty.call(FLAG_CLASSES, ply.class));
  }

  function flaggedPlies(plies, pov) {
    const rows = Array.isArray(plies) ? plies : [];
    const out = [];
    const seen = new Set();
    for (const ply of rows) {
      if (!isFlaggedPly(ply)) continue;
      const n = Number(ply.ply);
      if (!Number.isFinite(n) || seen.has(n)) continue;
      if (pov && moverColorOf(ply) !== pov) continue;
      seen.add(n);
      out.push(ply);
    }
    out.sort((a, b) => Number(a.ply) - Number(b.ply));
    return out;
  }

  function priorityGroup(ply) {
    if (ply.class === "mistake" || ply.class === "blunder") return 0;
    const pats = patternsOf(ply);
    if (pats.includes("B") || pats.includes("T")) return 1;
    return 2;
  }

  function gapItem(ply) {
    return {
      ply: Number(ply.ply),
      san: String(ply.san || ""),
      class: String(ply.class || ""),
      mover_color: moverColorOf(ply),
      patterns: patternsOf(ply),
      priority: priorityGroup(ply),
      label:
        `${Math.ceil(Number(ply.ply) / 2)}${Number(ply.ply) % 2 === 0 ? "…" : "."} ` +
        `${ply.san || "?"}`,
    };
  }

  function buildGapQueue(plies, notes, pov) {
    const notePlies = new Set(
      moveNotesOf(notes)
        .map((note) => Number(note?.ply))
        .filter((n) => Number.isFinite(n))
    );
    const gaps = flaggedPlies(plies, pov)
      .filter((ply) => !notePlies.has(Number(ply.ply)))
      .map(gapItem);
    gaps.sort((a, b) => {
      if (a.priority !== b.priority) return a.priority - b.priority;
      const sevA = FLAG_CLASSES[a.class] ?? 9;
      const sevB = FLAG_CLASSES[b.class] ?? 9;
      if (sevA !== sevB) return sevA - sevB;
      return a.ply - b.ply;
    });
    return gaps;
  }

  function formatCoverageSummary(flaggedTotal, commentedCount, gameNotePresent) {
    const gameBit = `herní ${gameNotePresent ? "✓" : "–"}`;
    if (!flaggedTotal) return `Poznámky: 0/0 flagů · bez flagů · ${gameBit}`;
    const pct = Math.round((Number(commentedCount || 0) / flaggedTotal) * 100);
    return `Poznámky: ${commentedCount}/${flaggedTotal} flagů (${pct} %) · ${gameBit}`;
  }

  function buildCoverage(input) {
    const opts = input || {};
    const plies = Array.isArray(opts.plies) ? opts.plies : [];
    const notes = opts.notes || { move_notes: [], game_notes: [] };
    const pov = opts.pov || "";
    const flags = flaggedPlies(plies, pov);
    const flagNumbers = new Set(flags.map((ply) => Number(ply.ply)));
    const moveNotes = moveNotesOf(notes);
    const notePlies = new Set(
      moveNotes.map((note) => Number(note?.ply)).filter((n) => Number.isFinite(n))
    );
    const commented = flags.filter((ply) => notePlies.has(Number(ply.ply)));
    const missing = flags.filter((ply) => !notePlies.has(Number(ply.ply)));
    const noteOnly = moveNotes
      .filter((note) => Number.isFinite(Number(note?.ply)) && !flagNumbers.has(Number(note.ply)))
      .map((note) => Number(note.ply));
    const gameNotePresent = gameNotesOf(notes).some((note) =>
      Boolean(note && String(note.text || "").trim())
    );
    const gaps = buildGapQueue(plies, notes, pov);
    return {
      flaggedTotal: flags.length,
      commentedCount: commented.length,
      missingCount: missing.length,
      coverage: flags.length ? commented.length / flags.length : null,
      gameNotePresent,
      noteOnly,
      gaps,
      summary: formatCoverageSummary(flags.length, commented.length, gameNotePresent),
    };
  }

  function buildTimeBudget(plies, clocks, notes, pov, limit) {
    const clockRows = Array.isArray(clocks)
      ? clocks
      : clocks && Array.isArray(clocks.plies)
        ? clocks.plies
        : [];
    const plyByNumber = new Map();
    for (const ply of Array.isArray(plies) ? plies : []) {
      if (ply && Number.isFinite(Number(ply.ply))) plyByNumber.set(Number(ply.ply), ply);
    }
    const notePlies = new Set(
      moveNotesOf(notes)
        .map((note) => Number(note?.ply))
        .filter((n) => Number.isFinite(n))
    );
    const rows = [];
    for (const row of clockRows) {
      if (!row || typeof row.time_spent_s !== "number" || !Number.isFinite(row.time_spent_s)) {
        continue;
      }
      if (pov && row.mover_color && row.mover_color !== pov) continue;
      const ply = Number(row.ply);
      const plyRow = plyByNumber.get(ply) || {};
      const san = String(row.san || plyRow.san || "");
      const cls = plyRow.class || null;
      const isFlag = Boolean(cls && Object.prototype.hasOwnProperty.call(FLAG_CLASSES, cls));
      rows.push({
        ply,
        san,
        label: `${Math.ceil(ply / 2)}${ply % 2 === 0 ? "…" : "."} ${san || "?"}`,
        mover_color: row.mover_color || moverColorOf(plyRow),
        time_spent_s: row.time_spent_s,
        clock_remaining_s:
          typeof row.clock_remaining_s === "number" ? row.clock_remaining_s : null,
        class: cls,
        is_flag: isFlag,
        has_note: notePlies.has(ply),
      });
    }
    rows.sort((a, b) => b.time_spent_s - a.time_spent_s || a.ply - b.ply);
    const cap = Number.isFinite(Number(limit)) ? Math.max(0, Number(limit)) : 3;
    return rows.slice(0, cap);
  }

  function nextGapAfter(gaps, currentPly) {
    const rows = Array.isArray(gaps) ? gaps : [];
    if (!rows.length) return null;
    const index = rows.findIndex((gap) => Number(gap.ply) === Number(currentPly));
    if (index < 0) return rows[0];
    return rows[(index + 1) % rows.length];
  }

  function exportJsonText(notesDoc) {
    return JSON.stringify(normalizeNotesDoc(notesDoc), null, 2) + "\n";
  }

  function snapshotNumber(value) {
    return typeof value === "number" && Number.isFinite(value) ? String(value) : "–";
  }

  function buildNotesMarkdown(notesDoc, context) {
    const doc = normalizeNotesDoc(notesDoc);
    const ctx = context && typeof context === "object" ? context : {};
    const gameId = String(ctx.gameId || doc.game_id || "");
    const game = ctx.game && typeof ctx.game === "object" ? ctx.game : {};
    const lines = [];
    lines.push(`# Poznámky ke hře${gameId ? " " + gameId : ""}`);
    const meta = [];
    if (game.opening) meta.push(`Zahájení: ${game.opening}`);
    if (game.result) meta.push(`Výsledek: ${game.result}`);
    if (game.termination) meta.push(`Zakončení: ${game.termination}`);
    if (game.date) meta.push(`Datum: ${game.date}`);
    if (game.color) meta.push(`Barva: ${game.color}`);
    if (ctx.color && !game.color) meta.push(`Barva: ${ctx.color}`);
    if (meta.length) {
      lines.push("");
      for (const item of meta) lines.push(`- ${item}`);
    }
    lines.push("");
    lines.push("> Self-report hráče uložený v reportu; engine údaje jsou snapshot z doby uložení.");
    lines.push("");
    lines.push("## Herní poznámka");
    const gameNotes = doc.game_notes;
    if (!gameNotes.length) {
      lines.push("");
      lines.push("_(žádná)_");
    } else {
      for (const note of gameNotes) {
        lines.push("");
        lines.push(`- written_after_analysis: ${Boolean(note.written_after_analysis)}`);
        lines.push("");
        for (const paragraph of String(note.text || "").split(/\r?\n/)) {
          lines.push(`> ${paragraph}`);
        }
      }
    }
    lines.push("");
    lines.push("## Poznámky k tahům");
    if (!doc.move_notes.length) {
      lines.push("");
      lines.push("_(žádné)_");
    } else {
      for (const note of doc.move_notes) {
        const ply = Number(note.ply);
        const san = String(note.san || "");
        const number = Number.isFinite(ply) ? Math.ceil(ply / 2) : "?";
        const dots = Number.isFinite(ply) && ply % 2 === 0 ? "…" : ".";
        lines.push("");
        lines.push(`### ${number}${dots} ${san || "?"} (ply ${ply})`);
        const snap = note.engine_snapshot && typeof note.engine_snapshot === "object"
          ? note.engine_snapshot
          : null;
        if (snap) {
          const bits = [
            `class: ${snap.classification ?? "–"}`,
            `cp_loss: ${snapshotNumber(snap.cp_loss)}`,
            `best: ${snap.best_move_san ?? "–"}`,
            `eval_before: ${snapshotNumber(snap.eval_before_mover_cp)}`,
            `eval_after: ${snapshotNumber(snap.eval_after_mover_cp)}`,
          ];
          if (snap.depth !== undefined && snap.depth !== null) bits.push(`depth: ${snap.depth}`);
          lines.push(`- Engine snapshot: ${bits.join(" · ")}`);
        }
        lines.push(`- written_after_analysis: ${Boolean(note.written_after_analysis)}`);
        lines.push("");
        for (const paragraph of String(note.text || "").split(/\r?\n/)) {
          lines.push(`> ${paragraph}`);
        }
      }
    }
    lines.push("");
    return lines.join("\n");
  }

  const api = {
    DRAFT_PREFIX,
    draftStorageKey,
    noteKey,
    parseDrafts,
    serializeDrafts,
    isDraftDirty,
    normalizeNotesDoc,
    moveNotesOf,
    gameNotesOf,
    flaggedPlies,
    patternsOf,
    buildGapQueue,
    buildCoverage,
    buildTimeBudget,
    formatCoverageSummary,
    nextGapAfter,
    exportJsonText,
    buildNotesMarkdown,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.LcbNotesTier1 = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
