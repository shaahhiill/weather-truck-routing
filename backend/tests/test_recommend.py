"""Miles per level, the ranking rules one at a time, and the reasons given."""

import pytest

from planner.recommend import RouteOption, recommend, summarise_risk
from planner.risk import Level, assess

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Level


def route(id, *stretches, hours=10.0):
    """Build a route from (miles, level) stretches. A level of None is a forecast gap."""
    # Two checkpoints at the ends of each stretch give that stretch its exact miles.
    miles, levels, start = [], [], 0.0
    for length, level in stretches:
        miles += [start, start + length]
        levels += [level, level]
        start += length
    return RouteOption(id=id, travel_seconds=hours * 3600, risk=summarise_risk(miles, levels))


def test_each_checkpoint_covers_half_way_to_its_neighbours():
    summary = summarise_risk([0, 10, 20, 24], [LOW, SEVERE, None, HIGH])

    assert summary.miles_by_level == {LOW: 5, MODERATE: 0, HIGH: 2, SEVERE: 10, NO_TRAVEL: 0}
    assert summary.unknown_miles == 7
    assert summary.worst_level == SEVERE


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_miles_add_up_to_the_route_length(interval):
    length = 1016.0593
    miles = [*range(0, int(length) + 1, interval), length]
    levels = [[LOW, HIGH, None, SEVERE][i % 4] for i in range(len(miles))]

    summary = summarise_risk(miles, levels)

    total = sum(summary.miles_by_level.values()) + summary.unknown_miles
    assert total == pytest.approx(length)


def test_average_risk_is_weighted_by_known_miles():
    # 75 mi of Low (0) and 25 mi of No Travel (4) average 1. The gap is left out.
    assert route("a", (75, LOW), (25, NO_TRAVEL), (50, None)).risk.average_risk == 1


def test_a_route_with_no_forecast_has_no_average_or_level():
    risk = route("a", (100, None)).risk

    assert risk.average_risk is None
    assert risk.worst_level is None


@pytest.mark.parametrize(("miles", "levels"), [([0], [LOW]), ([0, 10], [LOW])])
def test_summary_rejects_unusable_checkpoints(miles, levels):
    with pytest.raises(ValueError):
        summarise_risk(miles, levels)


# In each case "a" wins on one rule and loses on every rule after it.
@pytest.mark.parametrize(
    ("a", "b", "reason"),
    [
        pytest.param(
            route("a", (90, HIGH), (10, SEVERE), hours=12),
            route("b", (80, LOW), (20, SEVERE), hours=10),
            "This route has fewer Severe miles than the fastest route: 10.0 mi against 20.0 mi.",
            id="fewest Severe miles",
        ),
        pytest.param(
            route("a", (90, MODERATE), (10, HIGH), hours=12),
            route("b", (80, LOW), (20, HIGH), hours=10),
            "This route has fewer High miles than the fastest route: 10.0 mi against 20.0 mi.",
            id="fewest High miles",
        ),
        pytest.param(
            route("a", (90, LOW), (10, MODERATE), hours=12),
            route("b", (80, LOW), (20, MODERATE), hours=10),
            "This route has a lower average risk than the fastest route: 0.10 against 0.20.",
            id="lowest average risk",
        ),
        pytest.param(
            route("a", (100, LOW), hours=10),
            route("b", (100, LOW), hours=11.5),
            "This route is as safe as the next best and 1 h 30 min faster.",
            id="shortest travel time",
        ),
        pytest.param(
            route("a", (100, SEVERE), hours=12),
            route("b", (99, LOW), (1, NO_TRAVEL), hours=10),
            "This route has no No Travel miles, while the fastest route has 1.0 mi.",
            id="No Travel ranks last",
        ),
        pytest.param(
            route("a", (100, SEVERE), hours=12),
            route("b", (95, LOW), (5, None), hours=10),
            "This route has a full forecast, while the fastest route has 5.0 mi without one.",
            id="missing forecast ranks lower",
        ),
        pytest.param(
            route("a", (95, SEVERE), (5, None), hours=12),
            route("b", (99, LOW), (1, NO_TRAVEL), hours=10),
            "This route has no No Travel miles, while the fastest route has 1.0 mi.",
            id="missing forecast ranks above No Travel",
        ),
        pytest.param(
            route("a", (90, HIGH), (5, SEVERE), (5, None), hours=12),
            route("b", (80, LOW), (20, None), hours=10),
            "This route has fewer Severe or unknown miles than the fastest route: "
            "10.0 mi against 20.0 mi.",
            id="unknown miles count as Severe",
        ),
    ],
)
def test_each_rule_decides_alone(a, b, reason):
    for routes in ([a, b], [b, a]):
        result = recommend(routes)

        assert result.ranked_ids == ("a", "b")
        assert result.reason == reason
        assert not result.do_not_depart


def test_the_fastest_route_is_compared_with_the_next_best():
    result = recommend(
        [route("a", (90, LOW), (10, HIGH), hours=9), route("b", (80, LOW), (20, HIGH), hours=10)]
    )

    assert result.reason == (
        "This route has fewer High miles than the next best: 10.0 mi against 20.0 mi."
    )


def test_a_slower_choice_is_explained_against_the_fastest_route():
    stormy = route("stormy", (70, LOW), (30, SEVERE), hours=8)
    result = recommend([stormy, route("b", (100, LOW), hours=9), route("c", (100, LOW), hours=10)])

    assert result.ranked_ids == ("b", "c", "stormy")
    assert result.reason == (
        "This route has fewer Severe miles than the fastest route: 0.0 mi against 30.0 mi."
    )


def test_differences_too_small_to_show_do_not_decide():
    slower = route("slower", (99.99, LOW), (10.01, SEVERE), hours=12)
    faster = route("faster", (99.96, LOW), (10.04, SEVERE), hours=10)

    assert recommend([slower, faster]).ranked_ids == ("faster", "slower")


def test_every_route_unsafe_says_do_not_depart_and_names_the_least_bad():
    worse = route("worse", (70, LOW), (30, NO_TRAVEL), hours=8)
    least_bad = route("least bad", (90, SEVERE), (10, NO_TRAVEL), hours=12)

    result = recommend([worse, least_bad])

    assert result.do_not_depart
    assert result.ranked_ids == ("least bad", "worse")
    assert result.reason == (
        "Do not depart: every route has No Travel miles, and the least bad has 10.0 mi."
    )


def test_single_route():
    assert recommend([route("a", (100, LOW))]).reason == "This is the only route found."

    unsafe = recommend([route("a", (100, NO_TRAVEL))])
    assert unsafe.do_not_depart
    assert unsafe.reason == ("Do not depart: the only route found has 100.0 mi at No Travel level.")


def test_note_appears_only_when_missing_forecasts_change_the_order():
    clear = route("clear", (100, LOW), hours=10)
    slow_gap = route("gap", (90, LOW), (10, None), hours=12)
    fast_gap = route("gap", (90, LOW), (10, None), hours=8)

    assert recommend([clear, slow_gap]).forecast_note is None
    assert recommend([clear, fast_gap]).forecast_note == (
        "Missing forecasts changed the ranking: routes with unknown miles are placed lower."
    )


def test_no_forecast_anywhere_is_not_presented_as_safe():
    result = recommend([route("slow", (100, None), hours=12), route("fast", (100, None), hours=9)])

    assert result.ranked_ids == ("fast", "slow")
    assert result.reason == ("There is no forecast for any route, so this is only the fastest one.")


def test_identical_routes_tie():
    result = recommend([route("a", (100, LOW)), route("b", (100, LOW))])

    assert result.reason == "This route ties with the next best on risk and travel time."


def test_no_routes_is_an_error():
    with pytest.raises(ValueError):
        recommend([])


def test_a_heavier_load_changes_the_recommendation():
    """40 mph wind on the short route is High for a light load, Severe for a heavy one."""

    def ranking(load_lb):
        windy = assess(40, 0, 0, load_lb).level
        rainy = assess(0, 0.3, 0, load_lb).level
        return recommend(
            [
                route("windy", (50, LOW), (10, windy), hours=8),
                route("rainy", (50, LOW), (20, rainy), hours=9),
            ]
        ).ranked_ids

    assert ranking(20_000) == ("windy", "rainy")
    assert ranking(45_000) == ("rainy", "windy")
