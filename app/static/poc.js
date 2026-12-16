const STEP_META = [
  ["CHOOSE CHORES", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 12.2l2.4 2.5L15.8 9.5"/></svg>'],
  ["WEEK 1", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="4" y="5" width="7" height="14" rx="2"/><rect x="13" y="5" width="7" height="14" rx="2"/></svg>'],
  ["YOUR INPUT", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="8"/><circle cx="9.5" cy="10" r="1" fill="currentColor"/><circle cx="14.5" cy="10" r="1" fill="currentColor"/><path d="M9 14.2c.8 1.1 1.9 1.6 3 1.6s2.2-.5 3-1.6"/></svg>'],
  ["PARTNER'S INPUT", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="8"/><circle cx="9.5" cy="10" r="1" fill="currentColor"/><circle cx="14.5" cy="10" r="1" fill="currentColor"/><path d="M9 14.2c.8 1.1 1.9 1.6 3 1.6s2.2-.5 3-1.6"/></svg>'],
  ["WEEK 2 PLAN", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="8"/><path d="M12 4v8h8"/></svg>'],
];
const PRIORITY_ROOMS = ["Whole Home", "Kitchen", "Bathroom", "Bedroom", "Laundry"];
const PREFERENCE_MULTIPLIER = { love_it: 0.7, happy_to_do_it: 0.85, its_fine: 1.0, rather_skip_it: 1.15, too_tough: 1.3 };
const ICON_FOR_PREF = {
  love_it: "enjoy",
  happy_to_do_it: "like",
  its_fine: "neutral",
  rather_skip_it: "rather_skip",
  too_tough: "dislike",
};
const PREFERENCES = [
  ["too_tough", "Too tough", "1.3×"],
  ["rather_skip_it", "Rather skip it", "1.15×"],
  ["its_fine", "It's fine", "1.0×"],
  ["happy_to_do_it", "Happy to do it", "0.85×"],
  ["love_it", "Love it", "0.7×"],
];
const emaPreview = (oldM, actualM) => Math.max(5, Math.round(0.7 * oldM + 0.3 * actualM));

const state = {
  step: 1,
  catalog: null,
  selectedRooms: new Set(PRIORITY_ROOMS),
  selectedIds: new Set(),
  expandedRooms: new Set(),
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
  if (msg) window.scrollTo({ top: 0, behavior: "smooth" });
}

function orderedRooms() {
  const all = state.catalog.rooms || [];
  return [...PRIORITY_ROOMS.filter((r) => all.includes(r)), ...all.filter((r) => !PRIORITY_ROOMS.includes(r))];
}

function selectDefaultChores() {
  state.selectedIds.clear();
  for (const room of state.selectedRooms) {
    const recurring = (state.catalog.by_room[room] || []).filter((c) => c.classification === "recurring");
    for (const c of recurring.slice(0, 2)) state.selectedIds.add(c.id);
  }
}

function toggleRoom(room, checked) {
  const items = state.catalog.by_room[room] || [];
  if (checked) {
    state.selectedRooms.add(room);
    for (const c of items.filter((i) => i.classification === "recurring").slice(0, 2)) state.selectedIds.add(c.id);
  } else {
    state.selectedRooms.delete(room);
    for (const c of items) state.selectedIds.delete(c.id);
  }
}

function promptHtml(title, sub = "") {
  return `<div class="prompt-box"><h2 class="prompt-title">${esc(title)}</h2>${sub ? `<div class="prompt-sub">${esc(sub)}</div>` : ""}</div>`;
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
  nav.innerHTML = STEP_META.map(([label, icon], i) => {
    const n = i + 1;
    const cls = n === state.step ? "active" : n < state.step ? "done" : "";
    const disabled = (n >= 2 && !state.starterPlan) || (n === 5 && !state.rebalance);
    return `<button class="step-tab ${cls}" data-step="${n}" ${disabled ? "disabled" : ""}><span>${label}</span>${icon}</button>`;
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
      const isOn = state.selectedIds.has(c.id);
      return `<label class="chore-check ${isOn ? "checked" : ""}"><span class="chore-left"><input type="checkbox" data-cid="${c.id}" data-croom="${esc(room)}" ${isOn ? "checked" : ""} />${esc(c.name)}</span><span class="meta">${c.frequency} · ${c.estimated_minutes}m</span></label>`;
    }).join("");
    const badge = count > 0 ? `<span class="count-pill on">${count}</span>` : "";
    return `
      <div class="room-box">
        <div class="room-head" data-room="${esc(room)}">
          <label class="room-check-wrap" data-stop="1"><input type="checkbox" data-room-toggle="${esc(room)}" ${checked ? "checked" : ""} /><span class="room-left">${esc(room)}</span></label>
          <span class="room-right">${badge}<span class="chevron">${open ? "⌃" : "⌄"}</span></span>
        </div>
        <div class="room-body ${open ? "" : "hidden"}">${listHtml}</div>
      </div>`;
  }).join("");

  $("step-view").innerHTML = `
    ${promptHtml("First, choose your rooms and chores to be shared.", `${state.selectedRooms.size} rooms · ${state.selectedIds.size} chores · ${totalMin} min/wk (Eurostat BE 2010)`)}
    <div class="room-list">${roomsHtml}</div>`;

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
  $("next-btn").textContent = "Next";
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
    ${promptHtml("Next, confirm your Week 1 split.", "50/50 split by weekly minutes, longest chores first.")}
    <div class="card">${splitBarHtml(wp.raw_minutes_a, wp.raw_minutes_b)}</div>
    ${compareColsHtml(
      { title: `You · ${wp.raw_minutes_a} min`, pct: pctA, pills: pillList("A", "pill-a") },
      { title: `Partner · ${wp.raw_minutes_b} min`, pct: 100 - pctA, pills: pillList("B", "pill-b") }
    )}`;
  $("next-btn").textContent = "Next";
}

function renderFeedbackStep(slot, storeMap) {
  const ticks = [1, 15, 30, 45, 60];
  const cards = state.starterPlan.chores.map((c) => {
    const fb = (storeMap[c.id] ||= { preference: "its_fine", minutes: c.estimated_minutes, skipped: false });
    const ema = emaPreview(c.estimated_minutes, fb.minutes);
    const minText = fb.minutes === c.estimated_minutes ? `${fb.minutes}m (prior)` : `${fb.minutes}m → EMA ${ema}m`;
    const tickHtml = ticks.map((m) => `<button type="button" class="tick-btn" data-snap="${c.id}:${m}" ${fb.skipped ? "disabled" : ""}>${m}m</button>`).join("");
    return `
      <div class="fb-card">
        <div class="row-between"><strong>${esc(c.name)} <span class="meta">(${esc(c.room_name)} · ${c.frequency})</span></strong><label class="meta"><input type="checkbox" data-skip="${c.id}" ${fb.skipped ? "checked" : ""} /> Skip (keep ${c.estimated_minutes}m)</label></div>
        <div class="vibe-group">${PREFERENCES.map(([p, lbl, mult]) => `<button type="button" class="vibe-btn ${fb.preference === p && !fb.skipped ? "active" : ""}" data-vibe="${c.id}:${p}" ${fb.skipped ? "disabled" : ""}><img class="vibe-face" src="/static/vibes/${ICON_FOR_PREF[p]}.svg" alt="${lbl}" /><span>${lbl}</span><span class="meta">${mult}</span></button>`).join("")}</div>
        <div class="slider-row"><span class="meta" style="padding-top:3px">Actual time (prior ${c.estimated_minutes}m):</span><div class="slider-wrap"><input type="range" min="1" max="60" step="1" value="${fb.minutes}" data-min="${c.id}" data-old="${c.estimated_minutes}" ${fb.skipped ? "disabled" : ""} /><div class="slider-ticks">${tickHtml}</div></div><span class="meta" style="padding-top:3px" id="min-lbl-${c.id}">${minText}</span></div>
      </div>`;
  }).join("");

  const intro = slot === "A"
    ? promptHtml("How heavy does each chore feel to you?", "EMA = 0.7×old + 0.3×actual · Ticking Skip keeps the prior time.")
    : promptHtml("Next, how heavy does each chore feel to your partner?", "EMA = 0.7×old + 0.3×actual · Optional Busy Week below.");

  const busyHtml = slot === "B" ? `
    <div class="card row-between">
      <div><strong>Busy Week for Partner?</strong> <span class="meta">(105m vs 175m capacity → 62.5% / 37.5%)</span></div>
      <label class="btn btn-sm ${state.busyB ? "active" : ""}"><input type="checkbox" id="busy-b" ${state.busyB ? "checked" : ""} style="display:none" /> ${state.busyB ? "Busy Week ON" : "Normal Week"}</label>
    </div>` : "";

  $("step-view").innerHTML = `${intro}${busyHtml}<div>${cards}</div>`;
  document.querySelectorAll("[data-vibe]").forEach((b) => (b.onclick = () => { const [id, p] = b.dataset.vibe.split(":"); storeMap[id].preference = p; render(); }));
  document.querySelectorAll("[data-min]").forEach((r) => (r.oninput = () => {
    const val = Number(r.value), oldM = Number(r.dataset.old);
    storeMap[r.dataset.min].minutes = val;
    $(`min-lbl-${r.dataset.min}`).textContent = val === oldM ? `${val}m (prior)` : `${val}m → EMA ${emaPreview(oldM, val)}m`;
  }));
  document.querySelectorAll("[data-snap]").forEach((b) => (b.onclick = () => {
    const [id, m] = b.dataset.snap.split(":");
    storeMap[id].minutes = Number(m);
    render();
  }));
  document.querySelectorAll("[data-skip]").forEach((c) => (c.onchange = () => { storeMap[c.dataset.skip].skipped = c.checked; render(); }));
  if ($("busy-b")) $("busy-b").onchange = (e) => { state.busyB = e.target.checked; render(); };
  $("next-btn").textContent = slot === "A" ? "Next" : "Rebalance Week 2";
}

function renderStep5() {
  const r = state.rebalance;
  const snapChores = Object.fromEntries((state.snapshot?.chores || []).map((c) => [c.id, c]));
  const prevOwner = Object.fromEntries((state.starterPlan?.chores || []).map((c) => [c.id, c.assigned_slot]));

  const pills = (slot, cls) => r.assignments.filter((a) => a.assigned_to === slot).map((a) => {
    const changed = prevOwner[a.chore_id] && prevOwner[a.chore_id] !== a.assigned_to;
    const tag = a.rotated ? `<span class="badge badge-dark">ROTATED</span>` : changed ? `<span class="badge">CHANGED</span>` : "";
    return `<div class="pill ${cls}"><span>${esc(a.name)} ${tag}</span><span class="meta">${a.perceived_burden} pts</span></div>`;
  }).join("");

  const rows = r.assignments.map((a) => {
    const c = snapChores[a.chore_id] || {};
    const pa = c.preference_partner_a || "its_fine", pb = c.preference_partner_b || "its_fine";
    const ba = a.weekly_minutes * (PREFERENCE_MULTIPLIER[pa] || 1), bb = a.weekly_minutes * (PREFERENCE_MULTIPLIER[pb] || 1);
    return { a, pa, pb, ba, bb, ratio: ba / Math.max(0.1, bb) };
  }).sort((x, y) => x.ratio - y.ratio)
    .map((x) => `<tr><td>${esc(x.a.name)}</td><td class="meta">${x.a.weekly_minutes}m</td><td>${x.pa}</td><td>${x.pb}</td><td class="meta">${x.ba.toFixed(1)}</td><td class="meta">${x.bb.toFixed(1)}</td><td class="meta">${x.ratio.toFixed(2)}</td><td><strong>${esc(x.a.assigned_name)}</strong></td></tr>`)
    .join("");

  $("step-view").innerHTML = `
    ${promptHtml("Finally, see your fairer Week 2 plan.", "Rebalanced with Kajibuntan (WEF1) to cut total perceived burden.")}
    <div class="grid-3" style="margin-bottom:14px">
      <div class="stat-card"><div class="stat-label">Joint Burden</div><div class="stat-val">${r.joint_burden_before} → ${r.joint_burden_after}</div><div class="meta">-${r.joint_burden_drop_pct}%</div></div>
      <div class="stat-card"><div class="stat-label">Minute Split</div><div class="stat-val">${r.raw_minute_split_pct.A}% / ${r.raw_minute_split_pct.B}%</div><div class="meta">${r.raw_minutes.A}m vs ${r.raw_minutes.B}m</div></div>
      <div class="stat-card"><div class="stat-label">Fairness Proof</div><div class="stat-val">${r.is_wef1 ? "WEF1 ✓" : "WEF1 ✗"}</div><div class="meta">Kajibuntan WEF1</div></div>
    </div>
    <div class="card">${splitBarHtml(r.raw_minutes.A, r.raw_minutes.B)}</div>
    ${compareColsHtml(
      { title: `You · ${r.after_burden.A} burden pts`, pct: r.raw_minute_split_pct.A, pills: pills("A", "pill-a") },
      { title: `Partner · ${r.after_burden.B} burden pts`, pct: r.raw_minute_split_pct.B, pills: pills("B", "pill-b") }
    )}
    <details class="card">
      <summary style="cursor:pointer;font-weight:600">Show Math Breakdown Table (Sorted by Ratio b_A / b_B)</summary>
      <table><thead><tr><th>Chore</th><th>Wk Min</th><th>You</th><th>Partner</th><th>b_A</th><th>b_B</th><th>b_A/b_B</th><th>Owner</th></tr></thead><tbody>${rows}</tbody></table>
    </details>`;
  $("next-btn").textContent = "Start Over";
}

async function handleNext() {
  showError("");
  const btn = $("next-btn");
  const prevLabel = btn.textContent;
  btn.disabled = true;
  try {
    if (state.step === 1) {
      btn.textContent = "Building split...";
      const selected_chores = [...state.selectedIds].map((id) => ({ template_id: id }));
      const rooms = [...new Set(state.catalog.catalogue.filter((c) => state.selectedIds.has(c.id)).map((c) => c.room_name))];
      state.starterPlan = await send("POST", "/api/fairshare/starter-plan", { household_name: "Homeance", partners: [{ name: "You" }, { name: "Partner" }], rooms, selected_chores });
      state.feedbackA = {}; state.feedbackB = {}; state.rebalance = null; state.step = 2;
    } else if (state.step === 2) {
      state.step = 3;
    } else if (state.step === 3) {
      state.step = 4;
    } else if (state.step === 4) {
      btn.textContent = "Rebalancing...";
      const inlineChores = state.starterPlan.chores.map((c) => {
        const fbA = state.feedbackA[c.id];
        const fbB = state.feedbackB[c.id];
        return {
          id: c.id,
          name: c.name,
          room_name: c.room_name,
          minutes: c.estimated_minutes,
          weekly_occurrences: c.weekly_occurrences,
          preference_a: "its_fine",
          preference_b: "its_fine",
          last_owner: c.assigned_slot || "A",
          scheduled_days: c.scheduled_days || [],
          feedback: {
            partner_a: fbA ? { actual_minutes: fbA.minutes, preference: fbA.preference, skipped: fbA.skipped } : null,
            partner_b: fbB ? { actual_minutes: fbB.minutes, preference: fbB.preference, skipped: fbB.skipped } : null,
          },
        };
      });
      state.rebalance = await send("POST", "/api/fairshare/rebalance", {
        target_week: 2,
        action: "apply_from_week_2",
        persist: false,
        partner_a: { name: "You", weekly_available_minutes: 175 },
        partner_b: { name: "Partner", weekly_available_minutes: state.busyB ? 105 : 175 },
        chores: inlineChores,
      });
      state.snapshot = {
        chores: inlineChores.map((c) => ({
          id: c.id,
          preference_partner_a: c.feedback.partner_a && !c.feedback.partner_a.skipped ? c.feedback.partner_a.preference : "its_fine",
          preference_partner_b: c.feedback.partner_b && !c.feedback.partner_b.skipped ? c.feedback.partner_b.preference : "its_fine",
        })),
      };
      state.step = 5;
    } else {
      state.step = 1;
    }
    render();
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (err) {
    btn.textContent = prevLabel;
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
    selectDefaultChores();
    render();
  } catch (err) {
    showError(err.message);
  }
}

$("back-btn").onclick = () => { if (state.step > 1) { state.step--; render(); } };
$("next-btn").onclick = handleNext;
$("reset-btn").onclick = async () => {
  await api("/api/dev/reset", { method: "POST" }).catch(() => {});
  state.starterPlan = null; state.rebalance = null; state.selectedRooms = new Set(PRIORITY_ROOMS); state.expandedRooms = new Set(); state.step = 1;
  selectDefaultChores(); render();
};

init();
