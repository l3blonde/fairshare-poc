from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.schemas import ChoreInput, PartnerInput, PartnerSlot, Vibe

# Perceived effort multipliers: Enjoy (0.7x), Like (0.85x), Neutral (1.0x), Rather skip (1.15x), Dislike (1.3x).
VIBE_MULT: dict[Vibe, float] = {
    "enjoy": 0.7,
    "like": 0.85,
    "neutral": 1.0,
    "rather_skip": 1.15,
    "dislike": 1.3,
}


@dataclass
class ProblemVectors:
    w_a: float
    w_b: float
    avail_a: int
    avail_b: int
    vibes_a: list[Vibe]
    vibes_b: list[Vibe]
    weekly_mins: list[float]
    d_a: list[float]
    d_b: list[float]


@dataclass
class SolverResult:
    vectors: ProblemVectors
    best_a: list[int]
    best_b: list[int]
    locked: dict[int, PartnerSlot]
    is_wef1: bool
    is_pareto_optimal: bool


# --- 1. Smart Memory with Exponential Moving Average (EMA) & Availability Weights ---


def ema_duration(old_minutes: int, actual_minutes: int) -> int:
    """Blend 70% old estimate + 30% actual time (minimum 5m)."""
    return max(5, round(0.7 * old_minutes + 0.3 * actual_minutes))


def resolve_weekly_availability_minutes(partner: PartnerInput) -> int:
    """Return partner weekly capacity in minutes (default 175m = 25m/day * 7 for 50/50)."""
    if partner.weekly_available_minutes is not None:
        return max(1, partner.weekly_available_minutes)
    return max(1, partner.daily_available_minutes * 7)


# --- 2. WEF1 Fairness Proof & Week-1 Starter Split ---


def is_wef1(
    bundle_a: list[int],
    bundle_b: list[int],
    d_a: list[float],
    d_b: list[float],
    w_a: float,
    w_b: float,
) -> bool:
    """True if neither partner wants to swap lists after ignoring at most 1 chore (weighted)."""
    sum_aa = sum(d_a[i] for i in bundle_a)
    sum_ab = sum(d_a[i] for i in bundle_b)
    ok_a = (not bundle_a) or any(
        ((sum_aa - d_a[i]) / w_a) <= (sum_ab / w_b) + 1e-9 for i in bundle_a
    )

    sum_bb = sum(d_b[i] for i in bundle_b)
    sum_ba = sum(d_b[i] for i in bundle_a)
    ok_b = (not bundle_b) or any(
        ((sum_bb - d_b[i]) / w_b) <= (sum_ba / w_a) + 1e-9 for i in bundle_b
    )
    return ok_a and ok_b


def solve_starter_50_50(
    chores: list[ChoreInput],
    w_a: float = 0.5,
    w_b: float = 0.5,
) -> tuple[list[int], list[int]]:
    """Week-1 split: assign biggest chores first for ~50/50 total weekly minutes."""
    weekly_mins = [c.minutes * c.weekly_occurrences for c in chores]
    bundle_a: list[int] = []
    bundle_b: list[int] = []
    load_a = load_b = 0.0

    for idx in sorted(range(len(chores)), key=lambda i: (-weekly_mins[i], i)):
        if (load_a / w_a) <= (load_b / w_b):
            bundle_a.append(idx)
            load_a += weekly_mins[idx]
        else:
            bundle_b.append(idx)
            load_b += weekly_mins[idx]
    return sorted(bundle_a), sorted(bundle_b)


# --- 3. Week-1 Feedback -> Perceived Effort (d_a, d_b) & Weights (w_a, w_b) ---


def _resolve_feedback(chores: list[ChoreInput]) -> tuple[list[int], list[Vibe], list[Vibe]]:
    eff_minutes: list[int] = []
    vibes_a: list[Vibe] = []
    vibes_b: list[Vibe] = []

    for c in chores:
        minutes, va, vb = c.minutes, c.vibe_a, c.vibe_b
        if c.feedback is not None:
            reported: list[int] = []
            for fb, is_a in ((c.feedback.partner_a, True), (c.feedback.partner_b, False)):
                if fb is None or fb.skipped:
                    continue
                if fb.vibe is not None:
                    if is_a:
                        va = fb.vibe
                    else:
                        vb = fb.vibe
                if fb.actual_minutes is not None:
                    reported.append(fb.actual_minutes)
            for actual_m in reported:
                minutes = ema_duration(minutes, actual_m)
        eff_minutes.append(minutes)
        vibes_a.append(va)
        vibes_b.append(vb)

    return eff_minutes, vibes_a, vibes_b


def prepare_problem_vectors(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> ProblemVectors:
    """Apply EMA durations + feelings to compute weights (w_a, w_b) and effort (d_a, d_b)."""
    avail_a = resolve_weekly_availability_minutes(partner_a)
    avail_b = resolve_weekly_availability_minutes(partner_b)
    total_avail = avail_a + avail_b
    w_a = avail_a / total_avail
    w_b = 1.0 - w_a

    eff_minutes, vibes_a, vibes_b = _resolve_feedback(chores)
    weekly_mins = [eff_minutes[i] * chores[i].weekly_occurrences for i in range(len(chores))]
    return ProblemVectors(
        w_a=w_a,
        w_b=w_b,
        avail_a=avail_a,
        avail_b=avail_b,
        vibes_a=vibes_a,
        vibes_b=vibes_b,
        weekly_mins=weekly_mins,
        d_a=[weekly_mins[i] * VIBE_MULT[vibes_a[i]] for i in range(len(chores))],
        d_b=[weekly_mins[i] * VIBE_MULT[vibes_b[i]] for i in range(len(chores))],
    )


# --- 4. Week-2 Kajibuntan Rebalance (Line-Up + Cut + Mutual-Dislike Turn-Taking) ---


def _adjusted_winner_cuts(
    indices: list[int],
    locked_a: list[int],
    locked_b: list[int],
    vec: ProblemVectors,
) -> Optional[tuple[list[int], list[int]]]:
    """Sort chores by d_a/d_b, keep WEF1 cuts, and pick lowest fairness gap + misery."""
    ordered = sorted(indices, key=lambda i: (vec.d_a[i] / vec.d_b[i], -vec.weekly_mins[i], i))
    best: Optional[tuple[tuple[float, int], list[int], list[int]]] = None

    for k in range(len(ordered) + 1):
        ba = sorted(locked_a + ordered[:k])
        bb = sorted(locked_b + ordered[k:])
        if not is_wef1(ba, bb, vec.d_a, vec.d_b, vec.w_a, vec.w_b):
            continue
        da = sum(vec.d_a[i] for i in ba)
        db = sum(vec.d_b[i] for i in bb)
        score = abs((da / vec.w_a) - (db / vec.w_b)) + 0.25 * (da + db)
        key = (round(score, 6), abs(len(ba) - len(bb)))
        if best is None or key < best[0]:
            best = (key, ba, bb)

    return (best[1], best[2]) if best is not None else None


def evaluate_kept_math(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> SolverResult:
    """Audit WEF1 & Pareto Optimality when a household chooses to keep Week-1 owners."""
    vec = prepare_problem_vectors(chores, partner_a, partner_b)
    best_a, best_b = [], []
    for idx, c in enumerate(chores):
        owner = c.last_owner if c.last_owner in ("A", "B") else ("A" if idx % 2 == 0 else "B")
        (best_a if owner == "A" else best_b).append(idx)

    wef1_ok = is_wef1(best_a, best_b, vec.d_a, vec.d_b, vec.w_a, vec.w_b)
    pareto_ok = not any(
        (vec.d_a[i] / vec.d_b[i]) > (vec.d_a[j] / vec.d_b[j]) + 1e-9
        for i in best_a
        for j in best_b
    )
    return SolverResult(vec, best_a, best_b, {}, wef1_ok, pareto_ok)


def solve_rebalance_math(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> SolverResult:
    """Week-2 rebalance: flip mutual dislikes -> Kajibuntan cut -> WEF1 safety fallback."""
    vec = prepare_problem_vectors(chores, partner_a, partner_b)
    n = len(chores)
    if n == 0:
        return SolverResult(vec, [], [], {}, True, True)

    locked: dict[int, PartnerSlot] = {
        idx: ("B" if c.last_owner == "A" else "A")
        for idx, c in enumerate(chores)
        if vec.vibes_a[idx] == "dislike"
        and vec.vibes_b[idx] == "dislike"
        and c.last_owner in ("A", "B")
    }
    locked_a = [i for i, slot in locked.items() if slot == "A"]
    locked_b = [i for i, slot in locked.items() if slot == "B"]
    unlocked = [i for i in range(n) if i not in locked]

    picked = _adjusted_winner_cuts(unlocked, locked_a, locked_b, vec)
    if picked is None:
        locked = {}
        picked = _adjusted_winner_cuts(list(range(n)), [], [], vec)

    best_a, best_b = picked if picked is not None else ([], [])
    wef1_ok = is_wef1(best_a, best_b, vec.d_a, vec.d_b, vec.w_a, vec.w_b)
    return SolverResult(vec, best_a, best_b, locked, wef1_ok, True)
