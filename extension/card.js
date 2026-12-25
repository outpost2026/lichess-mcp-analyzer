// Shared renderer for the "what did that game say" card.
// Used by the in-page panel and by the popup; no dependencies, no innerHTML.

(() => {
  const CLASS_LABEL = { blunder: "hrubá chyba", mistake: "chyba", inaccuracy: "nepřesnost" };
  const CLASS_GLYPH = { blunder: "??", mistake: "?", inaccuracy: "?!" };
  const CLASS_CHIP = {
    blunder: ["hrubka", "hrubky", "hrubek"],
    mistake: ["chyba", "chyby", "chyb"],
    inaccuracy: ["nepřesnost", "nepřesnosti", "nepřesností"],
  };
  const PHASE_LABEL = { opening: "zahájení", middlegame: "střední", endgame: "koncovka" };
  const SIDE_LABEL = { white: "Bílý", black: "Černý" };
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
    contains_blunder: "ACPL ovlivněn hrubkou",
  };
  const MATE_SENTINEL = 9000;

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

  function mateExcluded(count) {
    if (count === 1) return "1 matový tah vyloučen";
    if (count >= 2 && count <= 4) return `${count} matové tahy vyloučeny`;
    return `${count} matových tahů vyloučeno`;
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

  function acplDisplay(card) {
    const excluded = Number(card.acpl_clean_excluded) || 0;
    const clean = card.acpl_clean;
    const usable =
      excluded > 0 &&
      clean !== null &&
      clean !== undefined &&
      Number.isFinite(Number(clean));
    return { value: usable ? clean : card.acpl, clean: usable, excluded: usable ? excluded : 0 };
  }

  function phaseEntries(card, raw) {
    const list = Object.entries(raw || {}).filter(
      ([, value]) => Array.isArray(value) && value[0] !== null && value[0] !== undefined
    );
    return list.filter(([, value]) => Number.isFinite(Number(value[0])));
  }

  function accuracyTitle(card) {
    if (card.acc_method === "lichess_winprob_exp") {
      return (
        "Kalibrovaná přesnost podle Lichess win-probability formule " +
        "(clamp ±1000 cp, exp křivka, vážený + harmonický průměr). " +
        "Není to hodnocení celkové hry; to shrnují kvalita tahů a chyby."
      );
    }
    return "Staré interní lineární skóre z centipěšcových ztrát; nesrovnatelné s Lichess accuracy.";
  }

  function qualityValue(card) {
    const raw = card.quality_share;
    if (raw === null || raw === undefined) return null;
    const value = Number(raw);
    return Number.isFinite(value) ? value : null;
  }

  function build(card) {
    const [label, kind] = verdict(card.result, card.color);
    const sideLabel = SIDE_LABEL[card.color] || "";
    const acpl = acplDisplay(card);
    const wrap = document.createElement("div");
    wrap.className = "lcb-card" + (kind ? " lcb-card--" + kind : "");
    if (SIDE_LABEL[card.color]) wrap.dataset.side = card.color;

    // Snapshot first: result, ACPL and move quality (share of best/good moves).
    // Calibrated accuracy sits in the meta row so no single per-move score
    // dominates the card; method and engine details live in tooltips.
    const top = document.createElement("div");
    top.className = "lcb-card-top";

    const verdictEl = document.createElement("span");
    verdictEl.className = "lcb-verdict";
    verdictEl.textContent = label;
    if (card.result) verdictEl.title = `Výsledek ${card.result}`;

    const acplTile = document.createElement("span");
    acplTile.className = "lcb-metric";
    acplTile.title = acpl.clean
      ? `Průměrná ztráta na tah bez ${acpl.excluded} matových tahů` +
        (card.acpl_clean_moves ? ` (${card.acpl_clean_moves} tahů)` : "") +
        `; hrubý ACPL včetně matu ${num(card.acpl)}.`
      : "Průměrná centipěšcová ztráta na tah (ACPL).";
    const acplKey = document.createElement("span");
    acplKey.className = "lcb-k" + (acpl.clean ? " lcb-k--clean" : "");
    acplKey.textContent = acpl.clean ? "ACPL bez matu" : "ACPL";
    const acplVal = document.createElement("b");
    acplVal.className = "lcb-v";
    acplVal.textContent = num(acpl.value);
    acplTile.append(acplKey, acplVal);

    const acc = document.createElement("span");
    acc.className = "lcb-metric";
    acc.title = accuracyTitle(card);
    const accKey = document.createElement("span");
    accKey.className = "lcb-k";
    accKey.textContent = "přesnost";
    const accVal = document.createElement("b");
    accVal.className = "lcb-v";
    accVal.textContent = num(card.accuracy) + " %";
    acc.append(accKey, accVal);

    const qShare = qualityValue(card);
    let primaryMetric = acc;
    if (qShare !== null) {
      const qualityTile = document.createElement("span");
      qualityTile.className = "lcb-metric";
      qualityTile.title =
        "Podíl nejlepších a dobrých tahů z měřených tahů (best+good)/total.";
      const qualityKey = document.createElement("span");
      qualityKey.className = "lcb-k";
      qualityKey.textContent = "kvalita tahů";
      const qualityVal = document.createElement("b");
      qualityVal.className = "lcb-v";
      qualityVal.textContent = num(qShare * 100, 1) + " %";
      qualityTile.append(qualityKey, qualityVal);
      primaryMetric = qualityTile;
    }

    top.append(verdictEl, acplTile, primaryMetric);
    wrap.append(top);

    const meta = document.createElement("div");
    meta.className = "lcb-card-meta";
    if (sideLabel) {
      const side = document.createElement("span");
      side.className = "lcb-side";
      const dot = document.createElement("i");
      dot.className = "lcb-side-dot";
      dot.setAttribute("aria-hidden", "true");
      side.append(dot, sideLabel);
      meta.append(side);
    }
    if (card.opening) {
      if (meta.childNodes.length) {
        const sep = document.createElement("span");
        sep.className = "lcb-sep";
        sep.setAttribute("aria-hidden", "true");
        sep.textContent = "·";
        meta.append(sep);
      }
      const opening = document.createElement("span");
      opening.className = "lcb-opening";
      opening.textContent = card.opening;
      meta.append(opening);
    }
    if (qShare !== null) {
      if (meta.childNodes.length) {
        const sep = document.createElement("span");
        sep.className = "lcb-sep";
        sep.setAttribute("aria-hidden", "true");
        sep.textContent = "·";
        meta.append(sep);
      }
      const accNote = document.createElement("span");
      accNote.className = "lcb-acc";
      accNote.textContent = `přesnost ${num(card.accuracy)} %`;
      accNote.title = accuracyTitle(card);
      meta.append(accNote);
    }
    if (meta.childNodes.length) {
      meta.title = [
        sideLabel,
        card.opening,
        card.tc,
        SPEED_LABEL[card.speed] || null,
      ]
        .filter(Boolean)
        .join(" · ");
      wrap.append(meta);
    }

    const cleanPhases = phaseEntries(card, card.phases_clean);
    const rawPhases = phaseEntries(card, card.phases);
    const phases = acpl.excluded && cleanPhases.length ? cleanPhases : acpl.excluded ? [] : rawPhases;
    if (phases.length) {
      // An ACPL of 1 280 (mate sentinels) must not flatten every other bar.
      const capped = phases.map(([, value]) => Math.min(Number(value[0]) || 0, 200));
      const max = Math.max(60, ...capped);
      const box = document.createElement("div");
      box.className = "lcb-phases";
      box.title = acpl.excluded
        ? "Fázový ACPL bez matových tahů."
        : "Fázový ACPL (vážený počtem tahů).";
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
      let text = "⚠ " + (WARNING[card.warning] || card.warning);
      if (acpl.excluded && card.warning === "contains_mate_level_outlier") {
        text = `⚠ ${mateExcluded(acpl.excluded)} z ACPL · hrubý ${num(card.acpl)}`;
      } else if (card.warning === "contains_mate_level_outlier") {
        const count = Number(card.mate_flags) || 0;
        if (count) {
          text += ` (${count} ${plural(count, ["matový tah", "matové tahy", "matových tahů"])})`;
        }
      }
      line.textContent = text;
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
        const chip = document.createElement("span");
        chip.className = "lcb-chip lcb-chip--" + key;
        chip.textContent = count + "× " + plural(count, CLASS_CHIP[key]);
        chips.push(chip);
      }
    }
    if (chips.length) {
      const line = document.createElement("div");
      line.className = "lcb-chips";
      line.append(...chips);
      wrap.append(line);
    }

    const worst = card.top_error;
    if (worst && worst.move) {
      const box = document.createElement("div");
      box.className = "lcb-worst";
      const head = document.createElement("div");
      head.className = "lcb-worst-head";
      const badge = document.createElement("span");
      badge.className = "lcb-worst-badge" + (worst.class ? " " + worst.class : "");
      badge.textContent = CLASS_GLYPH[worst.class] || "?";
      badge.setAttribute("aria-hidden", "true");
      const move = document.createElement("span");
      move.className = "lcb-worst-move";
      move.textContent = `${moveLabel(worst.ply, card.color)} ${worst.move}`;
      head.append(badge, move);
      const cls = CLASS_LABEL[worst.class] || worst.class || "";
      if (cls) {
        const clsEl = document.createElement("span");
        clsEl.className = "lcb-worst-class";
        clsEl.textContent = cls;
        head.append(clsEl);
      }
      if (worst.cp_loss !== null && worst.cp_loss !== undefined) {
        const loss = document.createElement("span");
        loss.className = "lcb-worst-loss";
        const n = Number(worst.cp_loss);
        loss.textContent = Number.isFinite(n) && n >= MATE_SENTINEL ? "propad do matu" : `ztráta ${slow(n)} p.`;
        loss.title = "Ztráta hodnocení oproti nejlepšímu tahu.";
        head.append(loss);
      }
      box.append(head);
      if (worst.best) {
        const best = document.createElement("div");
        best.className = "lcb-worst-best";
        best.append("místo toho ");
        const strong = document.createElement("b");
        strong.textContent = worst.best;
        best.append(strong);
        box.append(best);
      }
      wrap.append(box);
    }

    wrap.setAttribute("role", "group");
    wrap.setAttribute(
      "aria-label",
      [
        sideLabel,
        label,
        acpl.clean ? `ACPL bez matu ${num(acpl.value)}` : `ACPL ${num(acpl.value)}`,
        ...(qShare !== null ? [`kvalita tahů ${num(qShare * 100, 1)} %`] : []),
        `přesnost ${num(card.accuracy)} %`,
      ]
        .filter(Boolean)
        .join(", ")
    );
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
      const acpl = acplDisplay(card);
      const label = key === "white" ? "Bílý" : "Černý";
      const qShare = qualityValue(card);
      return (
        `${label} ACPL ${num(acpl.value)}${acpl.clean ? " (bez matu)" : ""}` +
        (qShare !== null ? ` · kvalita ${num(qShare * 100, 1)} %` : "") +
        ` · přesnost ${num(card.accuracy)} %`
      );
    });
    return parts.join(" · ");
  }

  window.LcbCard = { render, renderList, line };
})();
