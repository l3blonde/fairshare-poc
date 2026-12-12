const STEPS = ["1. Rooms & Chores", "2. Week 1 Split", "3. Your Feedback", "4. Partner's Feedback", "5. Week 2 Plan"];
const PRIORITY_ROOMS = ["Whole Home", "Kitchen", "Bathroom", "Bedroom", "Laundry"];
const MULT = { enjoy: 0.7, like: 0.85, neutral: 1.0, rather_skip: 1.15, dislike: 1.3 };
const VIBES = [
  ["dislike", "Dislike it", "1.3×"],
  ["rather_skip", "Rather skip it", "1.15×"],
  ["neutral", "Neutral", "1.0×"],
  ["like", "Like it", "0.85×"],
  ["enjoy", "Enjoy it", "0.7×"],
];
const emaPreview = (oldM, actualM) => Math.max(5, Math.round(0.7 * oldM + 0.3 * actualM));

const state = {
  step: 1,
  catalog: null,
  perRoom: 2,
  selectedRooms: new Set(PRIORITY_ROOMS),
  selectedIds: new Set(),
  expandedRooms: new Set(["Kitchen"]),
  starterPlan: null,
  feedbackA: {},
  feedbackB: {},
  busyB: false,
  rebalance: null,
  snapshot: null,
};

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));

async function api(url, opts = {}) {
  const res = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

const send = (method, url, body) => api(url, { method, body: JSON.stringify(body) });

function showError(msg) {
  const box = $("error-box");
  box.style.display = msg ? "block" : "none";
  box.textContent = msg || "";
}

function orderedRooms() {
  const all = state.catalog.rooms || [];
  return [...PRIORITY_ROOMS.filter((r) => all.includes(r)), ...all.filter((r) => !PRIORITY_ROOMS.includes(r))];
}

function selectTopForRoom(room, perRoom) {
  return (state.catalog.by_room[room] || []).filter((c) => c.classification === "recurring").slice(0, perRoom).map((c) => c.id);
}

function applyRoomPreset(perRoom) {
  state.perRoom = perRoom;
  if (state.selectedRooms.size === 0) state.selectedRooms = new Set(PRIORITY_ROOMS);
  state.selectedIds.clear();
  for (const room of state.selectedRooms) {
    for (const id of selectTopForRoom(room, perRoom)) state.selectedIds.add(id);
  }
}

function toggleRoom(room, checked) {
  if (checked) {
    state.selectedRooms.add(room);
    for (const id of selectTopForRoom(room, state.perRoom)) state.selectedIds.add(id);
  } else {
    state.selectedRooms.delete(room);
    for (const c of state.catalog.by_room[room] || []) state.selectedIds.delete(c.id);
  }
}

function introHtml(title, desc, formula) {
  return `<div class="step-intro"><div class="step-title">${esc(title)}</div><div class="step-desc">${esc(desc)}</div><div class="formula-bar">${esc(formula)}</div></div>`;
}

function slicedPieSvg(pct, fill) {
  const n = 20, c = 60, r = 53, step = (2 * Math.PI) / n;
  const filled = pct <= 0 ? 0 : Math.max(1, Math.min(n, Math.round((pct / 100) * n)));
  let paths = "";
  for (let i = 0; i < n; i++) {
    const a0 = i * step, a1 = (i + 1) * step;
    const x0 = (c + r * Math.sin(a0)).toFixed(2), y0 = (c - r * Math.cos(a0)).toFixed(2);
    const x1 = (c + r * Math.sin(a1)).toFixed(2), y1 = (c - r * Math.cos(a1)).toFixed(2);
    paths += `<path d="M ${c} ${c} L ${x0} ${y0} A ${r} ${r} 0 0 1 ${x1} ${y1} Z" fill="${i < filled ? fill : "#F2F2EF"}" stroke="#FFFFFF" stroke-width="1.6"/>`;
  }
  return `<svg viewBox="0 0 120 120" class="pie">${paths}<circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="#E5E5E0"/><circle cx="${c}" cy="${c}" r="4" fill="#FFFFFF"/></svg>`;
}

function splitBarHtml(minA, minB) {
  const tot = Math.max(1, minA + minB);
  const pA = Math.round((minA / tot) * 100), pB = 100 - pA;
  return `
    <div class="row-between" style="margin-bottom:6px;font-size:12px;font-weight:600">
      <span>You · ${pA}% (${minA} min/wk)</span><span>Partner · ${pB}% (${minB} min/wk)</span>
    </div>
    <div class="split-bar"><div class="split-a" style="width:${pA}%"></div><div class="split-b" style="width:${pB}%"></div></div>`;
}

function compareColsHtml(left, right) {
  return `
    <div class="card compare-cols">
      <div class="compare-col"><div style="text-align:center;font-weight:700">${esc(left.title)}</div>${slicedPieSvg(left.pct, "#111111")}${left.pills}</div>
      <div class="compare-col"><div style="text-align:center;font-weight:700">${esc(right.title)}</div>${slicedPieSvg(right.pct, "#555555")}${right.pills}</div>
    </div>`;
}

function renderStepper() {
  const nav = $("stepper");
  nav.innerHTML = STEPS.map((label, i) => {
    const n = i + 1;
    const cls = n === state.step ? "active" : n < state.step ? "done" : "";
    const disabled = (n >= 2 && !state.starterPlan) || (n === 5 && !state.rebalance);
    return `<button class="step-tab ${cls}" data-step="${n}" ${disabled ? "disabled" : ""}>${label}</button>`;
  }).join("");
  nav.querySelectorAll("button").forEach((b) => (b.onclick = () => { state.step = Number(b.dataset.step); render(); }));
}

function renderStep1() {
  const cat = state.catalog;
  const totalMin = cat.catalogue
    .filter((c) => state.selectedIds.has(c.id))
    .reduce((acc, c) => acc + Math.round(c.estimated_minutes * c.weekly_occurrences), 0);

  const roomsHtml = orderedRooms().map((room) => {
    const items = cat.by_room[room] || [];
    const count = items.filter((i) => state.selectedIds.has(i.id)).length;
    const checked = state.selectedRooms.has(room) || count > 0;
    const open = state.expandedRooms.has(room);
    const listHtml = items.map((c) => {
      const wk = Math.round(c.estimated_minutes * c.weekly_occurrences);
      return `<label class="chore-check"><span><input type="checkbox" data-cid="${c.id}" data-croom="${esc(room)}" ${state.selectedIds.has(c.id) ? "checked" : ""} /> ${esc(c.name)}</span><span class="meta">${c.frequency} · ${c.estimated_minutes}m (${wk}m/wk) · ${c.hetus_code}</span></label>`;
    }).join("");
    return `
      <div class="room-box">
        <div class="room-head" data-room="${esc(room)}">
          <label class="room-check-wrap" data-stop="1"><input type="checkbox" data-room-toggle="${esc(room)}" ${checked ? "checked" : ""} /><span class="room-left">${esc(room)}</span></label>
          <span class="meta">${count}/${items.length} ${open ? "▲" : "▼"}</span>
        </div>
        <div class="room-body ${open ? "" : "hidden"}">${listHtml}</div>
      </div>`;
  }).join("");

  $("step-view").innerHTML = `
    ${introHtml("Step 1 · Pick your rooms & chores", "Choose your rooms and review the suggested chores. Homeance estimates the weekly workload based on time and frequency.", "Workload = estimated_minutes × weekly_occurrences (Eurostat HETUS BE 2010 priors)")}
    <div class="card">
      <div class="row-between" style="margin-bottom:10px">
        <div><strong>Rooms</strong> <span class="meta">(${state.selectedRooms.size} rooms · ${state.selectedIds.size} chores · ${totalMin} min/wk)</span></div>
        <div class="top-actions">
          <button type="button" class="btn btn-sm ${state.perRoom === 2 ? "active" : ""}" id="preset-2">Top 2 / room</button>
          <button type="button" class="btn btn-sm ${state.perRoom === 4 ? "active" : ""}" id="preset-4">Top 4 / room</button>
        </div>
      </div>
      ${roomsHtml}
    </div>`;

  $("preset-2").onclick = () => { applyRoomPreset(2); render(); };
  $("preset-4").onclick = () => { applyRoomPreset(4); render(); };
  document.querySelectorAll("[data-stop]").forEach((el) => (el.onclick = (e) => e.stopPropagation()));
  document.querySelectorAll("input[data-room-toggle]").forEach((cb) => { cb.onchange = () => { toggleRoom(cb.dataset.roomToggle, cb.checked); render(); }; });
  document.querySelectorAll(".room-head").forEach((el) => {
    el.onclick = () => {
      const r = el.dataset.room;
      state.expandedRooms.has(r) ? state.expandedRooms.delete(r) : state.expandedRooms.add(r);
      render();
    };
  });
  document.querySelectorAll("input[data-cid]").forEach((cb) => {
    cb.onchange = () => {
      const room = cb.dataset.croom;
      cb.checked ? state.selectedIds.add(cb.dataset.cid) : state.selectedIds.delete(cb.dataset.cid);
      const anyLeft = (cat.by_room[room] || []).some((c) => state.selectedIds.has(c.id));
      anyLeft ? state.selectedRooms.add(room) : state.selectedRooms.delete(room);
      render();
    };
  });
  $("next-btn").textContent = "Create Week 1 Plan";
}

function renderStep2() {
  const p = state.starterPlan, wp = p.weekly_plan;
  const tot = Math.max(1, wp.raw_minutes_a + wp.raw_minutes_b);
  const pctA = Math.round((wp.raw_minutes_a / tot) * 100);
  const pillList = (slot, cls) => p.chores.filter((c) => c.assigned_slot === slot).map((c) => {
    const wk = Math.round(c.estimated_minutes * c.weekly_occurrences);
    return `<div class="pill ${cls}"><span>${esc(c.name)}</span><span class="meta">${c.estimated_minutes}m×${c.weekly_occurrences}=${wk}m</span></div>`;
  }).join("");

  $("step-view").innerHTML = `
    ${introHtml("Step 2 · Split the chores", "Homeance creates your Week 1 plan, splitting the workload as evenly as possible (50/50), starting with the longest chores.", "50/50 split by weekly minutes")}
    <div class="card">${splitBarHtml(wp.raw_minutes_a, wp.raw_minutes_b)}</div>
    ${compareColsHtml(
      { title: `You · ${wp.raw_minutes_a} min`, pct: pctA, pills: pillList("A", "pill-a") },
      { title: `Partner · ${wp.raw_minutes_b} min`, pct: 100 - pctA, pills: pillList("B", "pill-b") }
    )}`;
  $("next-btn").textContent = "Next: Your Feedback";
}

function renderFeedbackStep(slot, storeMap) {
  const cards = state.starterPlan.chores.map((c) => {
    const fb = (storeMap[c.id] ||= { vibe: "neutral", minutes: c.estimated_minutes, skipped: false });
    const ema = emaPreview(c.estimated_minutes, fb.minutes);
    const minText = fb.minutes === c.estimated_minutes ? `${fb.minutes}m (prior)` : `${fb.minutes}m → EMA ${ema}m`;
    return `
      <div class="fb-card">
        <div class="row-between"><strong>${esc(c.name)} <span class="meta">(${esc(c.room_name)} · ${c.frequency})</span></strong><label class="meta"><input type="checkbox" data-skip="${c.id}" ${fb.skipped ? "checked" : ""} /> Skip (keep ${c.estimated_minutes}m)</label></div>
        <div class="vibe-group">${VIBES.map(([v, lbl, mult]) => `<button type="button" class="vibe-btn ${fb.vibe === v && !fb.skipped ? "active" : ""}" data-vibe="${c.id}:${v}" ${fb.skipped ? "disabled" : ""}><img class="vibe-face" src="/static/vibes/${v}.svg" alt="${lbl}" /><span>${lbl}</span><span class="meta">${mult}</span></button>`).join("")}</div>
        <div class="slider-row"><span class="meta">Actual time (Eurostat ${c.estimated_minutes}m):</span><input type="range" min="5" max="60" step="5" value="${fb.minutes}" data-min="${c.id}" data-old="${c.estimated_minutes}" ${fb.skipped ? "disabled" : ""} /><span class="meta" id="min-lbl-${c.id}">${minText}</span></div>
      </div>`;
  }).join("");

  const intro = slot === "A"
    ? introHtml("Step 3 · You share your feedback", "Log how long each chore took (EMA updates the prior) and tap how you felt. Ticking Skip keeps the prior time unchanged.", "Your Feedback · EMA = 0.7×old + 0.3×actual (skip keeps prior) · Disutility = weekly_min × vibe_mult")
    : introHtml("Step 4 · Your partner shares feedback", "They do the same, helping Homeance understand everyone's real time and preferences.", "Partner's Feedback · EMA = 0.7×old + 0.3×actual (skip keeps prior) · Disutility = weekly_min × vibe_mult");

  const busyHtml = slot === "B" ? `
    <div class="card row-between">
      <div><strong>Busy Week for Partner?</strong> <span class="meta">(105m vs 175m capacity → 62.5% / 37.5% weights)</span></div>
      <label class="btn btn-sm ${state.busyB ? "active" : ""}"><input type="checkbox" id="busy-b" ${state.busyB ? "checked" : ""} style="display:none" /> ${state.busyB ? "Busy Week ON" : "Normal Week"}</label>
    </div>` : "";

  $("step-view").innerHTML = `${intro}${busyHtml}<div class="card">${cards}</div>`;
  document.querySelectorAll("[data-vibe]").forEach((b) => (b.onclick = () => { const [id, v] = b.dataset.vibe.split(":"); storeMap[id].vibe = v; render(); }));
  document.querySelectorAll("[data-min]").forEach((r) => (r.oninput = () => {
    const val = Number(r.value), oldM = Number(r.dataset.old);
    storeMap[r.dataset.min].minutes = val;
    $(`min-lbl-${r.dataset.min}`).textContent = val === oldM ? `${val}m (prior)` : `${val}m → EMA ${emaPreview(oldM, val)}m`;
  }));
  document.querySelectorAll("[data-skip]").forEach((c) => (c.onchange = () => { storeMap[c.dataset.skip].skipped = c.checked; render(); }));
  if ($("busy-b")) $("busy-b").onchange = (e) => { state.busyB = e.target.checked; render(); };
  $("next-btn").textContent = slot === "A" ? "Next: Partner's Feedback" : "Rebalance Week 2";
}

function renderStep5() {
  const r = state.rebalance;
  const snapChores = Object.fromEntries((state.snapshot?.chores || []).map((c) => [c.id, c]));
  const prevOwner = Object.fromEntries((state.starterPlan?.chores || []).map((c) => [c.id, c.assigned_slot]));

  const pills = (slot, cls) => r.assignments.filter((a) => a.assigned_to === slot).map((a) => {
    const changed = prevOwner[a.chore_id] && prevOwner[a.chore_id] !== a.assigned_to;
    const tag = a.rotated ? `<span class="badge badge-dark">ROTATED</span>` : changed ? `<span class="badge">CHANGED</span>` : "";
    return `<div class="pill ${cls}"><span>${esc(a.name)} ${tag}</span><span class="meta">${a.disutility_for_assignee}d</span></div>`;
  }).join("");

  const rows = r.assignments.map((a) => {
    const c = snapChores[a.chore_id] || {};
    const va = c.vibe_partner_a || "neutral", vb = c.vibe_partner_b || "neutral";
    const da = a.weekly_minutes * (MULT[va] || 1), db = a.weekly_minutes * (MULT[vb] || 1);
    return { a, va, vb, da, db, ratio: da / Math.max(0.1, db) };
  }).sort((x, y) => x.ratio - y.ratio)
    .map((x) => `<tr><td>${esc(x.a.name)}</td><td class="meta">${x.a.weekly_minutes}m</td><td>${x.va}</td><td>${x.vb}</td><td class="meta">${x.da.toFixed(1)}</td><td class="meta">${x.db.toFixed(1)}</td><td class="meta">${x.ratio.toFixed(2)}</td><td><strong>${esc(x.a.assigned_name)}</strong></td></tr>`)
    .join("");

  $("step-view").innerHTML = `
    ${introHtml("Step 5 · Build a fairer Week 2 plan", "Homeance uses everyone's feedback to rebalance the chores, aiming for a fair outcome that respects individual preferences.", "Kajibuntan Discrete Adjusted Winner · Sort by d_A / d_B → slide cut → WEF1 + Pareto Optimal in O(n log n)")}
    <div class="grid-3" style="margin-bottom:14px">
      <div class="stat-card"><div class="stat-label">Joint Misery</div><div class="stat-val">${r.joint_disutility_before} → ${r.joint_disutility_after}</div><div class="meta">-${r.joint_disutility_drop_pct}%</div><div class="stat-hint">Total perceived burden (min × vibe). Lower means less friction.</div></div>
      <div class="stat-card"><div class="stat-label">Minute Split</div><div class="stat-val">${r.raw_minute_split_pct.A}% / ${r.raw_minute_split_pct.B}%</div><div class="meta">${r.raw_minutes.A}m vs ${r.raw_minutes.B}m</div><div class="stat-hint">Actual weekly chore minutes assigned to You vs Partner.</div></div>
      <div class="stat-card"><div class="stat-label">Fairness Proof</div><div class="stat-val">${r.is_wef1 ? "WEF1 ✓" : "WEF1 ✗"} · ${r.is_pareto_optimal ? "PO ✓" : "PO ✗"}</div><div class="meta">${r.solver_type}</div><div class="stat-hint">WEF1: fair within 1 chore. PO: no swap helps both partners.</div></div>
    </div>
    <div class="card">${splitBarHtml(r.raw_minutes.A, r.raw_minutes.B)}</div>
    ${compareColsHtml(
      { title: `You · ${r.after_disutility.A} disutility`, pct: r.raw_minute_split_pct.A, pills: pills("A", "pill-a") },
      { title: `Partner · ${r.after_disutility.B} disutility`, pct: r.raw_minute_split_pct.B, pills: pills("B", "pill-b") }
    )}
    <details class="card">
      <summary style="cursor:pointer;font-weight:600">Show Math Breakdown Table (Sorted by Kajibuntan Ratio d_A / d_B)</summary>
      <div class="stat-hint" style="margin-top:8px">Ratio &lt; 1 means You mind the chore less; Ratio &gt; 1 means Partner minds it less. Kajibuntan cuts this sorted list for a WEF1 + PO split.</div>
      <table><thead><tr><th>Chore</th><th>Wk Min</th><th>You</th><th>Partner</th><th>d_A</th><th>d_B</th><th>d_A/d_B</th><th>Owner</th></tr></thead><tbody>${rows}</tbody></table>
    </details>`;
  $("next-btn").textContent = "Start Over";
}

async function submitFeedback(slot, map) {
  for (const c of state.starterPlan.chores) {
    const fb = map[c.id];
    if (fb) await send("POST", `/api/chores/${c.id}/complete`, { partner_slot: slot, actual_minutes: fb.minutes, vibe_rating: fb.vibe, skipped: fb.skipped });
  }
}

async function handleNext() {
  showError("");
  const btn = $("next-btn");
  btn.disabled = true;
  try {
    if (state.step === 1) {
      const selected_chores = [...state.selectedIds].map((id) => ({ template_id: id }));
      const rooms = [...new Set(state.catalog.catalogue.filter((c) => state.selectedIds.has(c.id)).map((c) => c.room_name))];
      state.starterPlan = await send("POST", "/api/fairshare/starter-plan", { household_name: "Homeance", partners: [{ name: "You" }, { name: "Partner" }], rooms, selected_chores });
      state.feedbackA = {}; state.feedbackB = {}; state.rebalance = null; state.step = 2;
    } else if (state.step === 2) {
      state.step = 3;
    } else if (state.step === 3) {
      await submitFeedback("A", state.feedbackA);
      state.step = 4;
    } else if (state.step === 4) {
      await submitFeedback("B", state.feedbackB);
      await send("PATCH", `/api/partners/${state.starterPlan.partners[1].id}/availability`, { weekly_available_minutes: state.busyB ? 105 : 175, busy_week: state.busyB });
      const hid = state.starterPlan.household.id;
      state.rebalance = await send("POST", "/api/fairshare/rebalance", { household_id: hid, target_week: 2, action: "apply_from_week_2", persist: true });
      state.snapshot = await api(`/api/households/${hid}`);
      state.step = 5;
    } else {
      state.step = 1;
    }
    render();
  } catch (err) {
    showError(err.message);
  } finally {
    btn.disabled = false;
  }
}

function render() {
  renderStepper();
  $("back-btn").disabled = state.step === 1;
  if (state.step === 1) renderStep1();
  else if (state.step === 2) renderStep2();
  else if (state.step === 3) renderFeedbackStep("A", state.feedbackA);
  else if (state.step === 4) renderFeedbackStep("B", state.feedbackB);
  else renderStep5();
}

async function init() {
  try {
    state.catalog = await api("/api/chores/templates");
    applyRoomPreset(2);
    render();
  } catch (err) {
    showError(err.message);
  }
}

$("back-btn").onclick = () => { if (state.step > 1) { state.step--; render(); } };
$("next-btn").onclick = handleNext;
$("reset-btn").onclick = async () => {
  await api("/api/dev/reset", { method: "POST" }).catch(() => {});
  state.starterPlan = null; state.rebalance = null; state.selectedRooms = new Set(PRIORITY_ROOMS); state.step = 1;
  applyRoomPreset(2); render();
};

init();
