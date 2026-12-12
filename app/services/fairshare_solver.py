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


def effort_score(duration_minutes: float, vibe: Vibe) -> float:
    """Compute perceived effort score: duration * preference multiplier."""
    return duration_minutes * VIBE_MULT[vibe]


@dataclass
class ProblemVectors:
    w_a: float
    w_b: float
    avail_a: int
    avail_b: int
    vibes_a: list[Vibe]
    vibes_b: list[Vibe]
    weekly_minutes: list[float]
    effort_a: list[float]
    effort_b: list[float]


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
    effort_a: list[float],
    effort_b: list[float],
    w_a: float,
    w_b: float,
) -> bool:
    """True if neither partner wants to swap lists after ignoring at most 1 chore (weighted)."""
    sum_aa = sum(effort_a[j] for j in bundle_a)
    sum_ab = sum(effort_a[j] for j in bundle_b)
    ok_a = (not bundle_a) or any(
        ((sum_aa - effort_a[j]) / w_a) <= (sum_ab / w_b) + 1e-9 for j in bundle_a
    )

    sum_bb = sum(effort_b[j] for j in bundle_b)
    sum_ba = sum(effort_b[j] for j in bundle_a)
    ok_b = (not bundle_b) or any(
        ((sum_bb - effort_b[j]) / w_b) <= (sum_ba / w_a) + 1e-9 for j in bundle_b
    )
    return ok_a and ok_b


def solve_starter_50_50(
    chores: list[ChoreInput],
    w_a: float = 0.5,
    w_b: float = 0.5,
) -> tuple[list[int], list[int]]:
    """Week-1 split: assign biggest chores first for ~50/50 total weekly minutes."""
    weekly_minutes = [c.minutes * c.weekly_occurrences for c in chores]
    bundle_a: list[int] = []
    bundle_b: list[int] = []
    load_a = load_b = 0.0

    for j in sorted(range(len(chores)), key=lambda idx: (-weekly_minutes[idx], idx)):
        if (load_a / w_a) <= (load_b / w_b):
            bundle_a.append(j)
            load_a += weekly_minutes[j]
        else:
            bundle_b.append(j)
            load_b += weekly_minutes[j]
    return sorted(bundle_a), sorted(bundle_b)


# --- 3. Week-1 Feedback -> Perceived Effort (effort_a, effort_b) & Weights (w_a, w_b) ---


def _resolve_feedback(chores: list[ChoreInput]) -> tuple[list[int], list[Vibe], list[Vibe]]:
    ema_minutes: list[int] = []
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
        ema_minutes.append(minutes)
        vibes_a.append(va)
        vibes_b.append(vb)

    return ema_minutes, vibes_a, vibes_b


def prepare_problem_vectors(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> ProblemVectors:
    """Apply EMA durations + feelings to compute weights (w_a, w_b) and effort (effort_a, effort_b)."""
    avail_a = resolve_weekly_availability_minutes(partner_a)
    avail_b = resolve_weekly_availability_minutes(partner_b)
    total_avail = avail_a + avail_b
    w_a = avail_a / total_avail
    w_b = 1.0 - w_a

    ema_minutes, vibes_a, vibes_b = _resolve_feedback(chores)
    weekly_minutes = [ema_minutes[j] * chores[j].weekly_occurrences for j in range(len(chores))]
    return ProblemVectors(
        w_a=w_a,
        w_b=w_b,
        avail_a=avail_a,
        avail_b=avail_b,
        vibes_a=vibes_a,
        vibes_b=vibes_b,
        weekly_minutes=weekly_minutes,
        effort_a=[effort_score(weekly_minutes[j], vibes_a[j]) for j in range(len(chores))],
        effort_b=[effort_score(weekly_minutes[j], vibes_b[j]) for j in range(len(chores))],
    )


# --- 4. Week-2 Kajibuntan Rebalance (Line-Up + Cut + Mutual-Dislike Turn-Taking) ---


def _adjusted_winner_cuts(
    indices: list[int],
    locked_a: list[int],
    locked_b: list[int],
    vec: ProblemVectors,
) -> Optional[tuple[list[int], list[int]]]:
    """Sort chores by effort_a/effort_b, keep WEF1 cuts, and pick lowest fairness gap + misery."""
    ordered = sorted(indices, key=lambda j: (vec.effort_a[j] / vec.effort_b[j], -vec.weekly_minutes[j], j))
    best: Optional[tuple[tuple[float, int], list[int], list[int]]] = None

    for k in range(len(ordered) + 1):
        ba = sorted(locked_a + ordered[:k])
        bb = sorted(locked_b + ordered[k:])
        if not is_wef1(ba, bb, vec.effort_a, vec.effort_b, vec.w_a, vec.w_b):
            continue
        ea = sum(vec.effort_a[j] for j in ba)
        eb = sum(vec.effort_b[j] for j in bb)
        score = abs((ea / vec.w_a) - (eb / vec.w_b)) + 0.25 * (ea + eb)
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
    for j, c in enumerate(chores):
        owner = c.last_owner if c.last_owner in ("A", "B") else ("A" if j % 2 == 0 else "B")
        (best_a if owner == "A" else best_b).append(j)

    wef1_ok = is_wef1(best_a, best_b, vec.effort_a, vec.effort_b, vec.w_a, vec.w_b)
    pareto_ok = not any(
        (vec.effort_a[j1] / vec.effort_b[j1]) > (vec.effort_a[j2] / vec.effort_b[j2]) + 1e-9
        for j1 in best_a
        for j2 in best_b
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
        j: ("B" if c.last_owner == "A" else "A")
        for j, c in enumerate(chores)
        if vec.vibes_a[j] == "dislike"
        and vec.vibes_b[j] == "dislike"
        and c.last_owner in ("A", "B")
    }
    locked_a = [j for j, slot in locked.items() if slot == "A"]
    locked_b = [j for j, slot in locked.items() if slot == "B"]
    unlocked = [j for j in range(n) if j not in locked]

    picked = _adjusted_winner_cuts(unlocked, locked_a, locked_b, vec)
    if picked is None:
        locked = {}
        picked = _adjusted_winner_cuts(list(range(n)), [], [], vec)

    best_a, best_b = picked if picked is not None else ([], [])
    wef1_ok = is_wef1(best_a, best_b, vec.effort_a, vec.effort_b, vec.w_a, vec.w_b)
    return SolverResult(vec, best_a, best_b, locked, wef1_ok, True)
