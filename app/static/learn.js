(() => {
  const PREFERENCE_MULTIPLIER = { love_it: 0.7, happy_to_do_it: 0.85, its_fine: 1.0, rather_skip_it: 1.15, too_tough: 1.3 };
  const ICON_FOR_PREF = {
    love_it: "enjoy",
    happy_to_do_it: "like",
    its_fine: "neutral",
    rather_skip_it: "rather_skip",
    too_tough: "dislike",
  };
  const PREFERENCES = [
    ["love_it", "Love it"],
    ["happy_to_do_it", "Happy to do it"],
    ["its_fine", "It's fine"],
    ["rather_skip_it", "Rather skip it"],
    ["too_tough", "Too tough"],
  ];
  const PREF_LABEL = Object.fromEntries(PREFERENCES);
  const DEFAULT_CHORES = [
    { id: 1, name: "Cooking", minutes: 30, prefA: "too_tough", prefB: "rather_skip_it", lastOwner: "B" },
    { id: 2, name: "Laundry", minutes: 20, prefA: "happy_to_do_it", prefB: "its_fine", lastOwner: "A" },
    { id: 3, name: "Dishes", minutes: 20, prefA: "its_fine", prefB: "happy_to_do_it", lastOwner: "B" },
    { id: 4, name: "Vacuuming", minutes: 25, prefA: "too_tough", prefB: "love_it", lastOwner: "B" },
    { id: 5, name: "Scrub bathroom", minutes: 25, prefA: "its_fine", prefB: "too_tough", lastOwner: "A" },
  ];

  const SLIDER_PREFS = [...PREFERENCES].reverse();
  const state = {
    prefMinutes: 20,
    prefKey: "too_tough",
    emaTrail: [20],
    emaActual: 60,
    selectedChoreId: 1,
    guideStep: 1,
    prevOwners: null,
    chores: DEFAULT_CHORES.map((c) => ({ ...c })),
    mode: { effort: "math", split: "math", ema: "math" },
  };

  const fmt = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));
  const calculatePerceivedBurden = (durationMinutes, preference) => durationMinutes * PREFERENCE_MULTIPLIER[preference];
  const emaDuration = (oldM, actualM) => Math.max(5, Math.round(0.7 * oldM + 0.3 * actualM));

  /* ---------- Tabs & Math/Python Toggles ---------- */
  function openTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
    document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tabName}`));
  }
  document.querySelectorAll(".tab-btn").forEach((b) => { b.onclick = () => openTab(b.dataset.tab); });
  document.querySelectorAll("[data-goto]").forEach((b) => { b.onclick = () => openTab(b.dataset.goto); });

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.onclick = () => {
      const { panel, mode } = btn.dataset;
      state.mode[panel] = mode;
      document.querySelectorAll(`.seg-btn[data-panel="${panel}"]`).forEach((s) => s.classList.toggle("active", s.dataset.mode === mode));
      document.getElementById(`${panel}-math`).classList.toggle("hidden", mode !== "math");
      document.getElementById(`${panel}-python`).classList.toggle("hidden", mode !== "python");
      document.getElementById(`${panel}-db`).classList.toggle("hidden", mode !== "db");
    };
  });

  /* ---------- Tab 1: Perceived Burden (DOM-persistent slider & bars) ---------- */
  const prefRowsEl = document.getElementById("pref-rows");
  prefRowsEl.innerHTML = PREFERENCES.map(([k, label]) => `
    <button type="button" class="pref-row" data-pv="${k}">
      <img src="/static/vibes/${ICON_FOR_PREF[k]}.svg" alt="${label}" />
      <div><span class="pref-label">${label}</span><span class="pref-mult">${PREFERENCE_MULTIPLIER[k].toFixed(2)}&times;</span></div>
      <div class="pref-bar-track"><div class="pref-bar-fill" style="width:0%"></div></div>
      <span class="pref-score">0 pts</span>
    </button>`).join("");

  prefRowsEl.querySelectorAll(".pref-row").forEach((row) => {
    row.onclick = () => { state.prefKey = row.dataset.pv; updateEffort(); };
  });

  function updateEffort() {
    const mins = state.prefMinutes;
    const mult = PREFERENCE_MULTIPLIER[state.prefKey];
    const score = Number(calculatePerceivedBurden(mins, state.prefKey).toFixed(2));
    const maxScore = 60 * 1.3;

    document.getElementById("pref-min-val").textContent = `${mins} min`;
    document.getElementById("pref-selected-val").textContent = `${PREF_LABEL[state.prefKey]} · ${fmt(score)} pts`;

    prefRowsEl.querySelectorAll(".pref-row").forEach((row) => {
      const k = row.dataset.pv;
      const s = Number(calculatePerceivedBurden(mins, k).toFixed(2));
      row.classList.toggle("active", k === state.prefKey);
      row.querySelector(".pref-bar-fill").style.width = `${Math.min(100, Math.round((s / maxScore) * 100))}%`;
      row.querySelector(".pref-score").textContent = `${fmt(s)} pts`;
    });

    document.getElementById("effort-live-eq").innerHTML =
      `<var>B</var> = ${mins} &times; ${mult.toFixed(2)} = <strong>${fmt(score)} burden points</strong>`;
    document.getElementById("effort-live-py").textContent =
`PREFERENCE_MULTIPLIER = {
    "love_it": 0.70, "happy_to_do_it": 0.85, "its_fine": 1.00,
    "rather_skip_it": 1.15, "too_tough": 1.30
}

def calculate_perceived_burden(duration_minutes: float, preference: str) -> float:
    return duration_minutes * PREFERENCE_MULTIPLIER[preference]

calculate_perceived_burden(${mins}, "${state.prefKey}")  # -> ${fmt(score)} pts`;
  }

  const prefSlider = document.getElementById("pref-slider");
  prefSlider.oninput = (e) => { state.prefMinutes = Number(e.target.value); updateEffort(); };
  document.querySelectorAll("[data-pm]").forEach((b) => {
    b.onclick = () => {
      state.prefMinutes = Number(b.dataset.pm);
      prefSlider.value = state.prefMinutes;
      updateEffort();
    };
  });

  /* ---------- Tab 2: Kajibuntan + WEF1 Fair Split ---------- */
  function checkWEF1(bundleA, bundleB, effortA, effortB, wA, wB) {
    const sumAA = bundleA.reduce((s, i) => s + effortA[i], 0);
    const sumAB = bundleB.reduce((s, i) => s + effortA[i], 0);
    const sumBB = bundleB.reduce((s, i) => s + effortB[i], 0);
    const sumBA = bundleA.reduce((s, i) => s + effortB[i], 0);
    const dropA = bundleA.find((i) => (sumAA - effortA[i]) / wA <= sumAB / wB + 1e-9);
    const dropB = bundleB.find((i) => (sumBB - effortB[i]) / wB <= sumBA / wA + 1e-9);
    return {
      ok: (bundleA.length === 0 || dropA !== undefined) && (bundleB.length === 0 || dropB !== undefined),
      okA: bundleA.length === 0 || dropA !== undefined,
      okB: bundleB.length === 0 || dropB !== undefined,
      dropA,
      dropB,
    };
  }

  function solveModel(chores, wA, wB) {
    const burdenA = chores.map((c) => calculatePerceivedBurden(c.minutes, c.prefA));
    const burdenB = chores.map((c) => calculatePerceivedBurden(c.minutes, c.prefB));
    let locked = {};
    chores.forEach((c, idx) => {
      if (c.prefA === "too_tough" && c.prefB === "too_tough" && (c.lastOwner === "A" || c.lastOwner === "B")) {
        locked[idx] = c.lastOwner === "A" ? "B" : "A";
      }
    });

    const runCuts = (lockMap) => {
      const lockA = Object.entries(lockMap).filter(([, v]) => v === "A").map(([k]) => Number(k));
      const lockB = Object.entries(lockMap).filter(([, v]) => v === "B").map(([k]) => Number(k));
      const unlocked = chores
        .map((_, i) => i)
        .filter((i) => !(i in lockMap))
        .sort((i, j) => burdenA[i] / burdenB[i] - burdenA[j] / burdenB[j] || chores[j].minutes - chores[i].minutes || chores[i].id - chores[j].id);
      let best = null;
      for (let k = 0; k <= unlocked.length; k += 1) {
        const ba = [...lockA, ...unlocked.slice(0, k)].sort((x, y) => x - y);
        const bb = [...lockB, ...unlocked.slice(k)].sort((x, y) => x - y);
        if (!checkWEF1(ba, bb, burdenA, burdenB, wA, wB).ok) continue;
        const ea = ba.reduce((s, i) => s + burdenA[i], 0);
        const eb = bb.reduce((s, i) => s + burdenB[i], 0);
        const score = Math.abs(ea / wA - eb / wB) + 0.25 * (ea + eb);
        const key = [Math.round(score * 1e6), Math.abs(ba.length - bb.length)];
        if (!best || key[0] < best.key[0] || (key[0] === best.key[0] && key[1] < best.key[1])) best = { k, key, score };
      }
      return { lockA, lockB, unlocked, best };
    };

    let solved = runCuts(locked);
    if (!solved.best) { locked = {}; solved = runCuts(locked); }
    return { burdenA, burdenB, locked, ...solved };
  }

  const meSlider = document.getElementById("me-vibe-slider");
  const partnerSlider = document.getElementById("partner-vibe-slider");

  function updateSplit() {
    const wA = 0.5;
    const wB = 0.5;
    const { burdenA, burdenB, locked, lockA, lockB, unlocked, best } = solveModel(state.chores, wA, wB);
    const bestK = best ? best.k : Math.floor(unlocked.length / 2);

    const bundleA = [...lockA, ...unlocked.slice(0, bestK)].sort((x, y) => x - y);
    const bundleB = [...lockB, ...unlocked.slice(bestK)].sort((x, y) => x - y);
    const wef1 = checkWEF1(bundleA, bundleB, burdenA, burdenB, wA, wB);
    const ea = bundleA.reduce((s, i) => s + burdenA[i], 0);
    const eb = bundleB.reduce((s, i) => s + burdenB[i], 0);
    const score = Math.abs(ea / wA - eb / wB) + 0.25 * (ea + eb);
    const maxLoad = Math.max(ea, eb, 100);
    const step = state.guideStep;
    const move1Done = state.chores[0].prefA === "love_it";
    const move2Done = state.chores[4].prefA === "too_tough" && state.chores[4].prefB === "too_tough";

    let coachBadge = "Move 1 of 2 · Imagine your week";
    let coachPrompt = "Imagine you and your partner have 5 chores this week. Right now Partner gets Cooking (34.5 pts) because it feels Too tough to you (39 pts). Drag <strong>Me's slider</strong> right to <strong>Love it</strong> to watch Cooking drop to 21 pts and move into Me's column.";
    if (step === 1 && move1Done) {
      coachBadge = "Move 1 Complete · Cooking moved to Me!";
      coachPrompt = "Nice! Cooking dropped to <strong>21 pts</strong> and jumped into <strong>Me's column</strong>. Now click <strong>Scrub bathroom</strong> on the right (or press <strong>Next &rarr;</strong>) to see what happens when both partners rate a chore Too tough.";
    } else if (step === 2 && !move2Done) {
      coachBadge = "Move 2 of 2 · Both rate it Too tough";
      coachPrompt = "Partner already finds <strong>Scrub bathroom</strong> Too tough, and you did it last week. Drag <strong>Me's slider</strong> left to <strong>Too tough</strong> to watch FairShare lock it to <strong>Partner's turn</strong> and rebalance both columns.";
    } else if (step === 2 && move2Done) {
      coachBadge = "All Done · Balanced Week Ready";
      coachPrompt = "Both find Scrub bathroom Too tough, so FairShare automatically moved it to <strong>Partner's turn</strong> and rebalanced both columns with <strong>WEF1 verified</strong>. Click any chore or drag any slider to keep exploring!";
    } else if (step >= 3) {
      coachBadge = "Free Explore";
      coachPrompt = "Tap any chore in <strong>Me</strong> or <strong>Partner</strong> and drag either slider. FairShare automatically finds the WEF1 fair split every time.";
    }

    const activeDot = step === 1 ? 1 : step === 2 ? 2 : 3;
    const dotsHtml = [1, 2]
      .map((n) => `<span class="coach-dot ${activeDot <= 2 && n === activeDot ? "active" : activeDot > n || (step === 2 && move2Done) || (step === 1 && n === 1 && move1Done) ? "done" : ""}"></span>`)
      .join("");

    const showNext = step === 1 || (step === 2 && !move2Done);
    const coachEl = document.getElementById("coach-bar");
    coachEl.innerHTML = `
      <div class="coach-copy">
        <div class="coach-meta">
          <span class="coach-step">${coachBadge}</span>
          <span class="coach-dots" aria-hidden="true">${dotsHtml}</span>
        </div>
        <p class="coach-msg">${coachPrompt}</p>
      </div>
      <div class="coach-nav">
        <button type="button" class="btn btn-sm" id="guide-back" ${step === 1 ? "disabled" : ""}>&larr; Back</button>
        ${showNext ? `<button type="button" class="btn btn-sm btn-primary ${(step === 1 && move1Done) ? "btn-pulse" : ""}" id="guide-next">Next &rarr;</button>` : ""}
        <button type="button" class="snap-link" id="guide-jump">${step <= 2 && !(step === 2 && move2Done) ? "Explore freely" : "Replay"}</button>
        <button type="button" class="btn btn-sm" id="coach-reset">Reset</button>
      </div>`;

    coachEl.querySelector("#guide-back").onclick = () => {
      state.guideStep = 1;
      state.chores = DEFAULT_CHORES.map((c) => ({ ...c }));
      state.selectedChoreId = 1;
      state.prevOwners = null;
      updateSplit();
    };

    const nextBtn = coachEl.querySelector("#guide-next");
    if (nextBtn) {
      nextBtn.onclick = () => {
        if (step === 1) {
          state.chores[0].prefA = "love_it";
          state.selectedChoreId = 5;
          state.guideStep = 2;
        } else if (step === 2) {
          state.chores[4].prefA = "too_tough";
        }
        updateSplit();
      };
    }

    coachEl.querySelector("#guide-jump").onclick = () => {
      if (step <= 2 && !(step === 2 && move2Done)) {
        state.guideStep = 3;
      } else {
        state.chores = DEFAULT_CHORES.map((c) => ({ ...c }));
        state.selectedChoreId = 1;
        state.guideStep = 1;
        state.prevOwners = null;
      }
      updateSplit();
    };

    coachEl.querySelector("#coach-reset").onclick = () => {
      state.chores = DEFAULT_CHORES.map((c) => ({ ...c }));
      state.selectedChoreId = 1;
      state.guideStep = 1;
      state.prevOwners = null;
      updateSplit();
    };

    const needTapId =
      step === 1 && !move1Done && state.selectedChoreId !== 1
        ? 1
        : step === 1 && move1Done
          ? 5
          : step === 2 && !move2Done && state.selectedChoreId !== 5
            ? 5
            : null;

    const nextOwners = {};
    bundleA.forEach((i) => { nextOwners[state.chores[i].id] = "A"; });
    bundleB.forEach((i) => { nextOwners[state.chores[i].id] = "B"; });

    const choreCardHtml = (idx, owner) => {
      const c = state.chores[idx];
      const isLocked = idx in locked;
      const isSelected = c.id === state.selectedChoreId;
      const isTapTarget = needTapId === c.id;
      const justMoved = state.prevOwners && state.prevOwners[c.id] !== owner;
      const ownerName = owner === "A" ? "My" : "Partner's";
      const prevName = c.lastOwner === "A" ? "Me" : "Partner";
      const pts = owner === "A" ? burdenA[idx] : burdenB[idx];
      return `
        <button type="button" class="week-chore ${isLocked ? "turn-lock" : ""} ${isSelected ? "selected" : ""} ${isTapTarget ? "guide-target" : ""} ${justMoved ? "moved-flash" : ""}" data-select="${c.id}">
          <div class="week-chore-top">
            <span class="week-chore-name">${c.name}</span>
            <span class="week-chore-pts">${fmt(pts)} pts</span>
          </div>
          ${isLocked ? `<span class="turn-pill">${ownerName} turn (both too tough)</span>` : ""}
          ${isTapTarget ? `<span class="tap-badge">Tap here</span>` : ""}
          <div class="week-chore-foot">
            <span class="week-chore-faces">
              <img src="/static/vibes/${ICON_FOR_PREF[c.prefA]}.svg" alt="Me: ${PREF_LABEL[c.prefA]}" />
              <img src="/static/vibes/${ICON_FOR_PREF[c.prefB]}.svg" alt="Partner: ${PREF_LABEL[c.prefB]}" />
            </span>
            <span>Last wk: ${prevName}</span>
          </div>
        </button>`;
    };

    document.getElementById("me-chores").innerHTML = bundleA.length
      ? bundleA.map((i) => choreCardHtml(i, "A")).join("")
      : `<span class="meta">No chores assigned</span>`;
    document.getElementById("partner-chores").innerHTML = bundleB.length
      ? bundleB.map((i) => choreCardHtml(i, "B")).join("")
      : `<span class="meta">No chores assigned</span>`;

    state.prevOwners = nextOwners;

    document.querySelectorAll("#me-chores [data-select], #partner-chores [data-select]").forEach((btn) => {
      btn.onclick = () => {
        const clickedId = Number(btn.dataset.select);
        state.selectedChoreId = clickedId;
        if (state.guideStep === 1 && state.chores[0].prefA === "love_it" && clickedId === 5) {
          state.guideStep = 2;
        }
        updateSplit();
      };
    });

    const selIdx = Math.max(0, state.chores.findIndex((c) => c.id === state.selectedChoreId));
    const sel = state.chores[selIdx];
    const meIdx = SLIDER_PREFS.findIndex(([v]) => v === sel.prefA);
    const partnerIdx = SLIDER_PREFS.findIndex(([v]) => v === sel.prefB);

    document.getElementById("edit-chore-name").textContent = sel.name;
    document.getElementById("edit-chore-meta").textContent = `(${sel.minutes} min)`;
    document.getElementById("edit-chore-status").textContent =
      sel.prefA === "too_tough" && sel.prefB === "too_tough"
        ? `Both rate Too tough: ${sel.lastOwner === "A" ? "Partner" : "Me"}'s turn`
        : `Last week: ${sel.lastOwner === "A" ? "Me" : "Partner"}`;

    document.getElementById("me-vibe-pts").textContent = `${fmt(calculatePerceivedBurden(sel.minutes, sel.prefA))} pts`;
    document.getElementById("me-vibe-label").textContent = PREF_LABEL[sel.prefA];
    document.getElementById("me-vibe-face").src = `/static/vibes/${ICON_FOR_PREF[sel.prefA]}.svg`;
    document.getElementById("me-vibe-face").alt = PREF_LABEL[sel.prefA];
    meSlider.value = String(meIdx);

    document.getElementById("partner-vibe-pts").textContent = `${fmt(calculatePerceivedBurden(sel.minutes, sel.prefB))} pts`;
    document.getElementById("partner-vibe-label").textContent = PREF_LABEL[sel.prefB];
    document.getElementById("partner-vibe-face").src = `/static/vibes/${ICON_FOR_PREF[sel.prefB]}.svg`;
    document.getElementById("partner-vibe-face").alt = PREF_LABEL[sel.prefB];
    partnerSlider.value = String(partnerIdx);

    document.querySelectorAll(".stop-btn[data-who='prefA']").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.idx) === meIdx);
    });
    document.querySelectorAll(".stop-btn[data-who='prefB']").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.idx) === partnerIdx);
    });

    const arrowEl = document.getElementById("me-vibe-arrow");
    const meCardEl = document.getElementById("me-vibe-card");
    if (step === 1 && !move1Done && sel.id === 1) {
      arrowEl.textContent = "↓ Drag right or click Love it";
      arrowEl.classList.remove("stage-hidden");
      meCardEl.classList.add("guide-target");
    } else if (step === 2 && !move2Done && sel.id === 5) {
      arrowEl.textContent = "↓ Drag left or click Too tough";
      arrowEl.classList.remove("stage-hidden");
      meCardEl.classList.add("guide-target");
    } else {
      arrowEl.classList.add("stage-hidden");
      meCardEl.classList.remove("guide-target");
    }

    document.getElementById("result-panel").classList.toggle("highlight", (step === 2 && move2Done) || step >= 3);

    document.getElementById("me-count").textContent = `${bundleA.length} ${bundleA.length === 1 ? "chore" : "chores"}`;
    document.getElementById("me-val").textContent = `${fmt(ea)} pts`;
    document.getElementById("me-bar").style.width = `${Math.min(100, Math.round((ea / maxLoad) * 100))}%`;

    document.getElementById("partner-count").textContent = `${bundleB.length} ${bundleB.length === 1 ? "chore" : "chores"}`;
    document.getElementById("partner-val").textContent = `${fmt(eb)} pts`;
    document.getElementById("partner-bar").style.width = `${Math.min(100, Math.round((eb / maxLoad) * 100))}%`;

    const statusPillEl = document.getElementById("result-status-pill");
    if (wef1.ok) {
      statusPillEl.className = "result-pill";
      statusPillEl.innerHTML = "Fair Split Verified &#10003;";
    } else {
      statusPillEl.className = "result-pill fail";
      statusPillEl.innerHTML = "Unfair Split &#10005;";
    }

    const proofEl = document.getElementById("wef1-proof");
    proofEl.className = `proof-box ${wef1.ok ? "" : "fail"}`;
    if (wef1.ok) {
      const gap = Math.abs(ea - eb);
      const total = ea + eb;
      let dropSummary = "neither partner wants to swap";
      if (ea >= eb && wef1.dropA !== undefined) {
        dropSummary = `mentally ignoring 1 chore (${state.chores[wef1.dropA].name}) removes any envy`;
      } else if (wef1.dropB !== undefined) {
        dropSummary = `mentally ignoring 1 chore (${state.chores[wef1.dropB].name}) removes any envy`;
      }
      proofEl.innerHTML = `
        <div class="proof-title">Fair Split Verified &#10003; (WEF1)</div>
        <div class="proof-desc">Gap is <strong>${fmt(gap)} pts</strong>. Even so, ${dropSummary}. Lowest total burden: <strong>${fmt(total)} pts</strong>.</div>`;
    } else {
      const heavierWho = !wef1.okA ? "Me's" : "Partner's";
      proofEl.innerHTML = `
        <div class="proof-title">WEF1 Unfair &#10005;</div>
        <div class="proof-desc">Even when mentally ignoring 1 chore from <strong>${heavierWho}</strong> list, it stays heavier than the other partner's list.</div>`;
    }

    document.getElementById("split-live-eq").innerHTML =
      `Score = &#124;${fmt(ea)}/${wA.toFixed(2)} &minus; ${fmt(eb)}/${wB.toFixed(2)}&#124; + 0.25(${fmt(ea)}+${fmt(eb)}) = <strong>${score.toFixed(1)}</strong>`;
    document.getElementById("split-live-py").textContent =
`w_a, w_b = ${wA.toFixed(2)}, ${wB.toFixed(2)}
burden_a, burden_b = ${fmt(ea)}, ${fmt(eb)}
is_wef1 = ${wef1.ok ? "True" : "False"}
score = abs((burden_a / w_a) - (burden_b / w_b)) + 0.25 * (burden_a + burden_b)
# -> ${score.toFixed(1)}`;
  }

  const handlePrefSlide = (whoKey, idxVal) => {
    const sel = state.chores.find((c) => c.id === state.selectedChoreId) || state.chores[0];
    const [newPref] = SLIDER_PREFS[idxVal];
    sel[whoKey] = newPref;
    updateSplit();
  };

  meSlider.oninput = (e) => handlePrefSlide("prefA", Number(e.target.value));
  partnerSlider.oninput = (e) => handlePrefSlide("prefB", Number(e.target.value));
  document.querySelectorAll(".stop-btn").forEach((btn) => {
    btn.onclick = () => handlePrefSlide(btn.dataset.who, Number(btn.dataset.idx));
  });

  /* ---------- Tab 3: EMA Smart Memory + SVG Chart ---------- */
  const emaSlider = document.getElementById("ema-slider");

  function updateEma() {
    const tOld = state.emaTrail[state.emaTrail.length - 1];
    const tAct = state.emaActual;
    const tNew = emaDuration(tOld, tAct);

    document.getElementById("ema-actual-val").textContent = `${tAct} min`;
    document.getElementById("ema-preview-val").textContent = `Next: ${tNew}m`;
    document.getElementById("ema-trail-text").innerHTML =
      `History: ${state.emaTrail.map((m) => `${m}m`).join(" &rarr; ")} &rarr; <em>preview ${tNew}m</em>`;
    document.getElementById("ema-live-eq").innerHTML =
      `<var>T</var><sub>new</sub> = max(5, round(0.7&times;${tOld} + 0.3&times;${tAct})) = <strong>${tNew} min</strong>`;
    document.getElementById("ema-live-py").textContent =
`def ema_duration(old_minutes: int, actual_minutes: int) -> int:
    return max(5, round(0.7 * old_minutes + 0.3 * actual_minutes))

ema_duration(${tOld}, ${tAct})  # -> ${tNew}`;

    const pts = [...state.emaTrail, tNew];
    const padL = 36, padR = 20, padT = 18, padB = 26, w = 420, h = 165;
    const xPos = (i) => padL + (i * (w - padL - padR)) / Math.max(1, pts.length - 1);
    const yPos = (val) => h - padB - ((val / 65) * (h - padT - padB));

    const grid = [15, 30, 45, 60].map((v) =>
      `<line x1="${padL}" y1="${yPos(v)}" x2="${w - padR}" y2="${yPos(v)}" stroke="#E5E5E0" stroke-dasharray="3 3" />` +
      `<text x="6" y="${yPos(v) + 3}" font-size="10" fill="#777777" font-family="monospace">${v}m</text>`
    ).join("");
    const histLine = state.emaTrail.map((v, i) => `${xPos(i)},${yPos(v)}`).join(" ");
    const lastIdx = state.emaTrail.length - 1;
    const prevLine = `${xPos(lastIdx)},${yPos(tOld)} ${xPos(pts.length - 1)},${yPos(tNew)}`;
    const dots = pts.map((v, i) => {
      const isPrev = i === pts.length - 1;
      return `<circle cx="${xPos(i)}" cy="${yPos(v)}" r="${isPrev ? 5 : 4}" fill="${isPrev ? "#FFFFFF" : "#111111"}" stroke="#111111" stroke-width="2" />` +
        `<text x="${xPos(i)}" y="${yPos(v) - 9}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#111111" font-family="monospace">${v}m</text>`;
    }).join("");

    document.getElementById("ema-svg").innerHTML =
      grid +
      `<polyline fill="none" stroke="#111111" stroke-width="2.5" points="${histLine}" />` +
      `<polyline fill="none" stroke="#111111" stroke-width="2" stroke-dasharray="4 4" points="${prevLine}" />` +
      dots;
  }

  emaSlider.oninput = (e) => { state.emaActual = Number(e.target.value); updateEma(); };
  document.getElementById("ema-log-btn").onclick = () => {
    const next = emaDuration(state.emaTrail[state.emaTrail.length - 1], state.emaActual);
    state.emaTrail = [...state.emaTrail.slice(-6), next];
    updateEma();
  };
  document.querySelectorAll("[data-ema]").forEach((b) => {
    b.onclick = () => { state.emaActual = Number(b.dataset.ema); emaSlider.value = state.emaActual; updateEma(); };
  });
  document.getElementById("ema-reset-btn").onclick = () => { state.emaTrail = [20]; updateEma(); };

  updateEffort();
  updateSplit();
  updateEma();
})();
