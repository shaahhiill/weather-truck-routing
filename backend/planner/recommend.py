"""Adds up the risk along each route, ranks the routes and explains the choice.

Pure functions with no Django code.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from planner.risk import Level


@dataclass(frozen=True)
class RiskSummary:
    """Risk along a whole route. Known and unknown miles add up to its length."""

    miles_by_level: dict[Level, float]
    unknown_miles: float  # Miles with no forecast.
    average_risk: float | None  # Over known miles only. None if there are none.
    worst_level: Level | None


@dataclass(frozen=True)
class RouteOption:
    """What the ranking needs to know about a route."""

    id: str
    travel_seconds: float
    risk: RiskSummary

    @property
    def no_travel_miles(self) -> float:
        return self.risk.miles_by_level[Level.NO_TRAVEL]


@dataclass(frozen=True)
class Recommendation:
    ranked_ids: tuple[str, ...]  # Best first.
    do_not_depart: bool  # True when every route has No Travel miles.
    reason: str
    forecast_note: str | None  # Set when missing forecasts changed the order.


def midpoints(miles: Sequence[float]) -> list[float]:
    """Where each checkpoint's stretch of road ends and the next one's starts."""
    return [(a + b) / 2 for a, b in pairwise(miles)]


def summarise_risk(miles: Sequence[float], levels: Sequence[Level | None]) -> RiskSummary:
    """Share a route's miles between risk levels.

    `miles` holds each checkpoint's distance from the start, from 0 to the full
    route length. Each checkpoint speaks for the road up to halfway to its
    neighbours, so the shares always add up to the route length.
    """
    if len(miles) != len(levels) or len(miles) < 2:
        raise ValueError("Give one level per checkpoint, and at least two checkpoints.")

    edges = [miles[0], *midpoints(miles), miles[-1]]

    miles_by_level = dict.fromkeys(Level, 0.0)
    unknown_miles = 0.0
    for level, start, end in zip(levels, edges, edges[1:], strict=False):
        if level is None:
            unknown_miles += end - start
        else:
            miles_by_level[level] += end - start

    known_miles = sum(miles_by_level.values())
    weighted = sum(level * length for level, length in miles_by_level.items())
    return RiskSummary(
        miles_by_level=miles_by_level,
        unknown_miles=unknown_miles,
        average_risk=weighted / known_miles if known_miles else None,
        worst_level=max((level for level in levels if level is not None), default=None),
    )


# Positions in the ranking key, used to find which rule decided.
_TIER, _NO_TRAVEL, _SEVERE, _HIGH, _AVERAGE, _TIME = range(6)


def _ranking_key(route: RouteOption, count_unknown: bool = True) -> tuple[float, ...]:
    """Sort key: the lowest is the best route.

    Tier comes first: full forecast (0), some miles unknown (1), any No Travel
    miles (2). The brief's four rules follow. Unknown miles count as Severe, so
    a long gap in the forecast is never treated as good news.

    Values are rounded to what the driver sees, so an invisible difference
    never decides. `count_unknown=False` gives the order as if gaps were ignored.
    """
    risk = route.risk
    unknown = risk.unknown_miles if count_unknown else 0.0
    if route.no_travel_miles > 0:
        tier = 2
    else:
        tier = 1 if unknown > 0 else 0
    return (
        tier,
        round(route.no_travel_miles, 1),
        round(risk.miles_by_level[Level.SEVERE] + unknown, 1),
        round(risk.miles_by_level[Level.HIGH], 1),
        round(risk.average_risk or 0.0, 2),
        route.travel_seconds,
    )


def recommend(routes: Sequence[RouteOption]) -> Recommendation:
    """Rank the routes, best first, and explain the choice in one sentence."""
    if not routes:
        raise ValueError("At least one route is needed.")

    ranked = sorted(routes, key=_ranking_key)
    ranked_ids = tuple(route.id for route in ranked)
    ignoring_gaps = sorted(routes, key=lambda route: _ranking_key(route, count_unknown=False))
    gaps_changed_order = ranked_ids != tuple(route.id for route in ignoring_gaps)

    # The best route has No Travel miles only if all of them do.
    do_not_depart = ranked[0].no_travel_miles > 0
    return Recommendation(
        ranked_ids=ranked_ids,
        do_not_depart=do_not_depart,
        reason=_do_not_depart_reason(ranked) if do_not_depart else _reason(ranked),
        forecast_note=(
            "Missing forecasts changed the ranking: routes with unknown miles are placed lower."
            if gaps_changed_order
            else None
        ),
    )


def _do_not_depart_reason(ranked: Sequence[RouteOption]) -> str:
    miles = _miles(ranked[0].no_travel_miles)
    if len(ranked) == 1:
        return f"Do not depart: the only route found has {miles} at No Travel level."
    return f"Do not depart: every route has No Travel miles, and the least bad has {miles}."


def _reason(ranked: Sequence[RouteOption]) -> str:
    """Name the first rule that puts the best route ahead.

    The comparison is with the fastest route, because that is the one a driver
    would otherwise take. If the best route is the fastest, it is with the runner-up.
    """
    best = ranked[0]
    if all(route.risk.worst_level is None for route in ranked):
        return "There is no forecast for any route, so this is only the fastest one."
    if len(ranked) == 1:
        return "This is the only route found."

    fastest = min(ranked, key=lambda route: route.travel_seconds)
    is_fastest = best.travel_seconds == fastest.travel_seconds
    other, name = (ranked[1], "the next best") if is_fastest else (fastest, "the fastest route")
    best_key, other_key = _ranking_key(best), _ranking_key(other)
    decider = next((i for i in range(len(best_key)) if best_key[i] != other_key[i]), None)

    if decider == _TIER:
        if other.no_travel_miles > 0:
            return (
                f"This route has no No Travel miles, while {name} has "
                f"{_miles(other.no_travel_miles)}."
            )
        return (
            f"This route has a full forecast, while {name} has "
            f"{_miles(other.risk.unknown_miles)} without one."
        )
    if decider == _SEVERE:
        has_gaps = best.risk.unknown_miles > 0 or other.risk.unknown_miles > 0
        kind = "Severe or unknown" if has_gaps else "Severe"
        return _fewer(kind, best_key[_SEVERE], other_key[_SEVERE], name)
    if decider == _HIGH:
        return _fewer("High", best_key[_HIGH], other_key[_HIGH], name)
    if decider == _AVERAGE:
        return (
            f"This route has a lower average risk than {name}: "
            f"{best_key[_AVERAGE]:.2f} against {other_key[_AVERAGE]:.2f}."
        )
    if decider == _TIME:
        minutes = round((other.travel_seconds - best.travel_seconds) / 60)
        saving = _duration(minutes) if minutes else "less than a minute"
        return f"This route is as safe as the next best and {saving} faster."
    return "This route ties with the next best on risk and travel time."


def _fewer(kind: str, best: float, other: float, name: str) -> str:
    return f"This route has fewer {kind} miles than {name}: {_miles(best)} against {_miles(other)}."


def _miles(miles: float) -> str:
    return f"{miles:,.1f} mi"


def _duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    parts = [f"{hours} h" if hours else "", f"{rest} min" if rest else ""]
    return " ".join(part for part in parts if part)
