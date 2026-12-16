from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.schemas import ChoreInput, PartnerInput, PartnerSlot, PreferenceValue

EMA_ALPHA = 0.3
MIN_CHORE_MINUTES = 5
BURDEN_PENALTY = 0.25
EPS = 1e-9

PREFERENCE_MULTIPLIER: dict[PreferenceValue, float] = {
    "love_it": 0.7,
    "happy_to_do_it": 0.85,
    "its_fine": 1.0,
    "rather_skip_it": 1.15,
    "too_tough": 1.3,
}


def calculate_perceived_burden(duration_minutes: float, preference: PreferenceValue) -> float:
    """Compute perceived burden: duration * preference multiplier."""
    return duration_minutes * PREFERENCE_MULTIPLIER[preference]


@dataclass
class ProblemVectors:
    w_a: float
    w_b: float
    avail_a: int
    avail_b: int
    preferences_a: list[PreferenceValue]
    preferences_b: list[PreferenceValue]
    weekly_minutes: list[float]
    burden_a: list[float]
    burden_b: list[float]


@dataclass
class SolverResult:
    vectors: ProblemVectors
    best_a: list[int]
    best_b: list[int]
    locked: dict[int, PartnerSlot]
    is_wef1: bool


# --- 1. Smart Memory (EMA) & Availability Weights ---


def ema_duration(old_minutes: int, actual_minutes: int) -> int:
    """Blend 70% old estimate + 30% actual time (minimum 5m)."""
    return max(MIN_CHORE_MINUTES, round((1.0 - EMA_ALPHA) * old_minutes + EMA_ALPHA * actual_minutes))


def resolve_weekly_availability_minutes(partner: PartnerInput) -> int:
    """Return partner weekly capacity in minutes (default 175m = 25m/day * 7)."""
    weekly = partner.weekly_available_minutes if partner.weekly_available_minutes is not None else partner.daily_available_minutes * 7
    return max(1, weekly)


# --- 2. WEF1 Fairness Proof & Week-1 Starter Split ---


def _partner_is_wef1(
    own: list[int], other: list[int], burden: list[float], w_own: float, w_other: float
) -> bool:
    if not own:
        return True
    sum_own = sum(burden[j] for j in own)
    threshold = sum(burden[j] for j in other) / w_other + EPS
    return any((sum_own - burden[j]) / w_own <= threshold for j in own)


def is_wef1(
    bundle_a: list[int],
    bundle_b: list[int],
    burden_a: list[float],
    burden_b: list[float],
    w_a: float,
    w_b: float,
) -> bool:
    """True if neither partner envies the other after ignoring at most 1 chore (weighted)."""
    return _partner_is_wef1(bundle_a, bundle_b, burden_a, w_a, w_b) and _partner_is_wef1(
        bundle_b, bundle_a, burden_b, w_b, w_a
    )


def solve_starter_50_50(
    chores: list[ChoreInput],
    w_a: float = 0.5,
    w_b: float = 0.5,
) -> tuple[list[int], list[int]]:
    """Week-1 split: assign longest chores first for ~50/50 total weekly minutes."""
    weekly_minutes = [c.minutes * c.weekly_occurrences for c in chores]
    bundle_a: list[int] = []
    bundle_b: list[int] = []
    load_a = load_b = 0.0

    for j in sorted(range(len(chores)), key=lambda idx: (-weekly_minutes[idx], idx)):
        if load_a / w_a <= load_b / w_b:
            bundle_a.append(j)
            load_a += weekly_minutes[j]
        else:
            bundle_b.append(j)
            load_b += weekly_minutes[j]
    return sorted(bundle_a), sorted(bundle_b)


# --- 3. Feedback -> Perceived Burden & Availability Weights ---


def _resolve_feedback(
    chores: list[ChoreInput],
) -> tuple[list[int], list[PreferenceValue], list[PreferenceValue]]:
    ema_minutes: list[int] = []
    prefs_a: list[PreferenceValue] = []
    prefs_b: list[PreferenceValue] = []

    for c in chores:
        minutes, pa, pb = c.minutes, c.preference_a, c.preference_b
        if c.feedback is not None:
            fb_a, fb_b = c.feedback.partner_a, c.feedback.partner_b
            if fb_a is not None and not fb_a.skipped and fb_a.preference is not None:
                pa = fb_a.preference
            if fb_b is not None and not fb_b.skipped and fb_b.preference is not None:
                pb = fb_b.preference
            reported: list[int] = []
            for fb in (fb_a, fb_b):
                if fb is not None and not fb.skipped and fb.actual_minutes is not None:
                    reported.append(fb.actual_minutes)
            if reported:
                minutes = ema_duration(minutes, round(sum(reported) / len(reported)))
        ema_minutes.append(minutes)
        prefs_a.append(pa)
        prefs_b.append(pb)

    return ema_minutes, prefs_a, prefs_b


def prepare_problem_vectors(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> ProblemVectors:
    """Apply EMA durations + preferences to compute weights (w_a, w_b) and perceived burden."""
    avail_a = resolve_weekly_availability_minutes(partner_a)
    avail_b = resolve_weekly_availability_minutes(partner_b)
    w_a = avail_a / (avail_a + avail_b)

    ema_minutes, prefs_a, prefs_b = _resolve_feedback(chores)
    weekly_minutes = [m * c.weekly_occurrences for m, c in zip(ema_minutes, chores)]
    return ProblemVectors(
        w_a=w_a,
        w_b=1.0 - w_a,
        avail_a=avail_a,
        avail_b=avail_b,
        preferences_a=prefs_a,
        preferences_b=prefs_b,
        weekly_minutes=weekly_minutes,
        burden_a=[calculate_perceived_burden(m, p) for m, p in zip(weekly_minutes, prefs_a)],
        burden_b=[calculate_perceived_burden(m, p) for m, p in zip(weekly_minutes, prefs_b)],
    )


# --- 4. Week-2 Kajibuntan Rebalance (Line-Up + Cut + Mutual Too-Tough Turn-Taking) ---


def _split_score(ba: list[int], bb: list[int], vec: ProblemVectors) -> tuple[float, int]:
    sum_a = sum(vec.burden_a[j] for j in ba)
    sum_b = sum(vec.burden_b[j] for j in bb)
    score = abs(sum_a / vec.w_a - sum_b / vec.w_b) + BURDEN_PENALTY * (sum_a + sum_b)
    return round(score, 6), abs(len(ba) - len(bb))


def _adjusted_winner_cuts(
    indices: list[int],
    locked_a: list[int],
    locked_b: list[int],
    vec: ProblemVectors,
    require_wef1: bool = True,
) -> Optional[tuple[list[int], list[int]]]:
    """Sort chores by burden_a/burden_b, keep WEF1 cuts, and pick lowest fairness gap + burden."""
    ordered = sorted(indices, key=lambda j: (vec.burden_a[j] / vec.burden_b[j], -vec.weekly_minutes[j], j))
    best: Optional[tuple[tuple[float, int], list[int], list[int]]] = None

    for k in range(len(ordered) + 1):
        ba = sorted(locked_a + ordered[:k])
        bb = sorted(locked_b + ordered[k:])
        if require_wef1 and not is_wef1(ba, bb, vec.burden_a, vec.burden_b, vec.w_a, vec.w_b):
            continue
        key = _split_score(ba, bb, vec)
        if best is None or key < best[0]:
            best = (key, ba, bb)

    return (best[1], best[2]) if best is not None else None


def evaluate_kept_math(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> SolverResult:
    """Audit WEF1 when a household chooses to keep Week-1 owners."""
    vec = prepare_problem_vectors(chores, partner_a, partner_b)
    best_a, best_b = [], []
    for j, c in enumerate(chores):
        owner = c.last_owner if c.last_owner in ("A", "B") else ("A" if j % 2 == 0 else "B")
        (best_a if owner == "A" else best_b).append(j)

    wef1_ok = is_wef1(best_a, best_b, vec.burden_a, vec.burden_b, vec.w_a, vec.w_b)
    return SolverResult(vec, best_a, best_b, {}, wef1_ok)


def solve_rebalance_math(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput
) -> SolverResult:
    """Week-2 rebalance: flip mutual too-tough -> Kajibuntan cut -> WEF1 safety fallback."""
    vec = prepare_problem_vectors(chores, partner_a, partner_b)
    n = len(chores)
    if n == 0:
        return SolverResult(vec, [], [], {}, True)

    locked: dict[int, PartnerSlot] = {
        j: ("B" if c.last_owner == "A" else "A")
        for j, c in enumerate(chores)
        if c.rotatable
        and vec.preferences_a[j] == "too_tough"
        and vec.preferences_b[j] == "too_tough"
        and c.last_owner in ("A", "B")
    }
    locked_a = [j for j, slot in locked.items() if slot == "A"]
    locked_b = [j for j, slot in locked.items() if slot == "B"]
    unlocked = [j for j in range(n) if j not in locked]

    picked = _adjusted_winner_cuts(unlocked, locked_a, locked_b, vec, require_wef1=True)
    if picked is None:
        locked = {}
        all_idx = list(range(n))
        picked = _adjusted_winner_cuts(all_idx, [], [], vec, require_wef1=True) or _adjusted_winner_cuts(
            all_idx, [], [], vec, require_wef1=False
        )

    assert picked is not None
    best_a, best_b = picked

    if (
        not locked
        and all(c.last_owner in ("A", "B") for c in chores)
        and all(pa == pb for pa, pb in zip(vec.preferences_a, vec.preferences_b))
    ):
        prev_a = [j for j, c in enumerate(chores) if c.last_owner == "A"]
        prev_b = [j for j, c in enumerate(chores) if c.last_owner == "B"]
        if (
            is_wef1(prev_a, prev_b, vec.burden_a, vec.burden_b, vec.w_a, vec.w_b)
            and _split_score(prev_a, prev_b, vec) <= _split_score(best_a, best_b, vec)
        ):
            best_a, best_b = prev_a, prev_b

    wef1_ok = len(best_a) + len(best_b) == n and is_wef1(
        best_a, best_b, vec.burden_a, vec.burden_b, vec.w_a, vec.w_b
    )
    return SolverResult(vec, best_a, best_b, locked, wef1_ok)
