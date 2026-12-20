// Shared renderer for the "what did that game say" card.
// Used by the in-page panel and by the popup; no dependencies, no innerHTML.

(() => {
  const CLASS_LABEL = { blunder: "hrubá chyba", mistake: "chyba", inaccuracy: "nepřesnost" };
  const CLASS_CHIP = {
    blunder: ["hrubka", "hrubky", "hrubek"],
    mistake: ["chyba", "chyby", "chyb"],
    inaccuracy: ["nepřesnost", "nepřesnosti", "nepřesností"],
  };
  const PHASE_LABEL = { opening: "zahájení", middlegame: "střední", endgame: "koncovka" };
  const SPEED_LABEL = {
    ultra_bullet: "ultra bullet",
    bullet: "bullet",
    blitz: "blitz",
    rapid: "rapid",
    classical: "klasická",
    correspondence: "korespondenční",
  };
  const WARNING = {
    contains_mate_level_outlier: "ACPL ovlivněn matem",
    contains_blunder: "ACPL obsahuje hrubku",
  };

  function num(value, digits = 1) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
    return Number(value).toFixed(digits).replace(".", ",");
  }

  function slow(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return "";
    return (n / 100).toFixed(2).replace(".", ",");
  }

  function plural(count, forms) {
    if (count === 1) return forms[0];
    if (count >= 2 && count <= 4) return forms[1];
    return forms[2];
  }

  function verdict(result, color) {
    if (result === "1/2-1/2" || result === "½-½") return ["remíza", "draw"];
    if (!result || !color) return ["–", ""];
    const won = (color === "white") === (result === "1-0");
    return won ? ["výhra", "win"] : ["prohra", "loss"];
  }

  function moveLabel(ply, mover) {
    const n = Number(ply);
    if (!Number.isFinite(n)) return "?";
    return Math.ceil(n / 2) + (mover === "black" ? "…" : ".");
  }

  function build(card) {
    const [label, kind] = verdict(card.result, card.color);
    const wrap = document.createElement("div");
    wrap.className = "lcb-card" + (kind ? " lcb-card--" + kind : "");

    // Snapshot first: result, ACPL and accuracy. Method and engine details live
    // in tooltips instead of cluttering the quick post-game card.
    const top = document.createElement("div");
    top.className = "lcb-card-top";

    const verdictEl = document.createElement("span");
    verdictEl.className = "lcb-verdict";
    verdictEl.textContent = label;
    if (card.result) verdictEl.title = `Výsledek ${card.result}`;

    const acpl = document.createElement("span");
    acpl.className = "lcb-metric";
    acpl.title = "Průměrná centipěšcová ztráta na tah (ACPL).";
    const acplKey = document.createElement("span");
    acplKey.className = "lcb-k";
    acplKey.textContent = "ACPL";
    const acplVal = document.createElement("b");
    acplVal.className = "lcb-v";
    acplVal.textContent = num(card.acpl);
    acpl.append(acplKey, acplVal);

    const acc = document.createElement("span");
    acc.className = "lcb-metric";
    acc.title =
      "Interní lineární skóre z centipěšcových ztrát. Není to Lichess accuracy a nelze je srovnávat.";
    const accKey = document.createElement("span");
    accKey.className = "lcb-k";
    accKey.textContent = "přesnost";
    const accVal = document.createElement("b");
    accVal.className = "lcb-v";
    accVal.textContent = num(card.accuracy) + " %";
    acc.append(accKey, accVal);

    top.append(verdictEl, acpl, acc);
    wrap.append(top);

    if (card.opening) {
      const meta = document.createElement("div");
      meta.className = "lcb-card-meta";
      meta.textContent = card.opening;
      meta.title = [card.opening, card.tc, SPEED_LABEL[card.speed] || null]
        .filter(Boolean)
        .join(" · ");
      wrap.append(meta);
    }

    const phases = Object.entries(card.phases || {}).filter(
      ([, value]) => Array.isArray(value) && value[0] !== null
    );
    if (phases.length) {
      // An ACPL of 1 280 (mate sentinels) must not flatten every other bar.
      const capped = phases.map(([, value]) => Math.min(Number(value[0]) || 0, 200));
      const max = Math.max(60, ...capped);
      const box = document.createElement("div");
      box.className = "lcb-phases";
      for (const [key, value] of phases) {
        const row = document.createElement("div");
        row.className = "lcb-phase";
        const name = document.createElement("span");
        name.className = "lcb-phase-name";
        name.textContent = PHASE_LABEL[key] || key;
        const bar = document.createElement("div");
        bar.className = "lcb-bar";
        const fill = document.createElement("i");
        const shown = Math.min(Number(value[0]) || 0, 200);
        fill.style.width = Math.max(2, Math.min(100, (shown / max) * 100)) + "%";
        bar.append(fill);
        const val = document.createElement("b");
        val.textContent = num(value[0]);
        row.append(name, bar, val);
        box.append(row);
      }
      wrap.append(box);
    }

    if (card.warning) {
      const line = document.createElement("div");
      line.className = "lcb-warn";
      const count = Number(card.mate_flags) || 0;
      line.textContent =
        "⚠ " +
        (WARNING[card.warning] || card.warning) +
        (count ? ` (${count} matových tahů)` : "");
      if (card.engine_policy) {
        line.title = `Engine: ${card.engine_policy}, depth ${card.depth ?? "?"}`;
      }
      wrap.append(line);
    }

    const flags = card.flags || {};
    const chips = [];
    for (const key of ["blunder", "mistake", "inaccuracy"]) {
      const count = Number(flags[key]) || 0;
      if (count > 0) {
        chips.push(count + "× " + plural(count, CLASS_CHIP[key]));
      }
    }
    if (chips.length) {
      const line = document.createElement("div");
      line.className = "lcb-chips";
      line.textContent = chips.join(" · ");
      wrap.append(line);
    }

    const worst = card.top_error;
    if (worst && worst.move) {
      const line = document.createElement("div");
      line.className = "lcb-worst";
      const bits = [`⚠ ${moveLabel(worst.ply, card.color)} ${worst.move}`];
      const cls = CLASS_LABEL[worst.class] || worst.class || "";
      if (cls) bits.push(cls);
      if (worst.cp_loss !== null && worst.cp_loss !== undefined) {
        bits.push(`ztráta ${slow(worst.cp_loss)} p.`);
      }
      if (worst.best) bits.push(`místo toho ${worst.best}`);
      line.textContent = bits.join(" · ");
      wrap.append(line);
    }

    return wrap;
  }

  function render(container, card) {
    container.textContent = "";
    if (card) container.append(build(card));
  }

  function renderList(container, cards, preferred) {
    container.textContent = "";
    if (!cards) return;
    if (preferred && cards[preferred]) {
      container.append(build(cards[preferred]));
      return;
    }
    for (const key of Object.keys(cards)) container.append(build(cards[key]));
  }

  function line(cards, side) {
    const source = cards || {};
    const keys =
      side && source[side]
        ? [side]
        : Object.keys(source).filter((key) => source[key]);
    const parts = keys.map((key) => {
      const card = source[key];
      const label = key === "white" ? "Bílý" : "Černý";
      return `${label} ACPL ${num(card.acpl)} · přesnost ${num(card.accuracy)} %`;
    });
    return parts.join(" · ");
  }

  window.LcbCard = { render, renderList, line };
})();
