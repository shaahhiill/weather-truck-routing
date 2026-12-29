"""Weather risk rules: how dangerous one place is, at one time, for one load.

Pure functions with no Django code. The heatmap uses a TypeScript copy of these
rules, and both are tested against tests/fixtures/risk_cases.json.
"""

from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    """Risk levels. The numbers are also the weights used for average risk."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True)
class Assessment:
    """The risk at one checkpoint, and why."""

    level: Level | None  # None means "No forecast". It must never be read as Low.
    causes: tuple[str, ...] = ()  # Conditions at the worst level. Empty when Low.
    raised_by_load: bool = False  # True when the load made the level worse.


def wind_level(mph: float) -> Level:
    """Level for sustained wind, before the load is considered."""
    if mph >= 55:
        return Level.NO_TRAVEL
    if mph >= 45:
        return Level.SEVERE
    if mph >= 35:
        return Level.HIGH
    if mph >= 25:
        return Level.MODERATE
    return Level.LOW


def wind_level_for_load(mph: float, load_lb: float) -> Level:
    """Level for sustained wind with the load rules applied.

    Load limits are strict: exactly 30,000 lb is not "over 30,000 lb".
    """
    level = wind_level(mph)
    if level == Level.SEVERE and load_lb > 30_000:
        return Level.NO_TRAVEL
    if level == Level.HIGH and load_lb > 40_000:
        return Level.SEVERE
    return level


def rain_level(inches_per_hour: float) -> Level:
    """Level for rain. A limit shared by two bands belongs to the higher one,
    except the last: No Travel starts strictly above 1.00."""
    if inches_per_hour > 1.00:
        return Level.NO_TRAVEL
    if inches_per_hour >= 0.50:
        return Level.SEVERE
    if inches_per_hour >= 0.25:
        return Level.HIGH
    if inches_per_hour >= 0.10:
        return Level.MODERATE
    return Level.LOW


def snow_level(inches_per_hour: float) -> Level:
    """Level for snow. Shared limits work as they do for rain."""
    if inches_per_hour > 3.0:
        return Level.NO_TRAVEL
    if inches_per_hour >= 2.0:
        return Level.SEVERE
    if inches_per_hour >= 1.0:
        return Level.HIGH
    if inches_per_hour >= 0.5:
        return Level.MODERATE
    return Level.LOW


def assess(
    wind_mph: float | None,
    rain_in_hr: float | None,
    snow_in_hr: float | None,
    load_lb: float,
) -> Assessment:
    """Return the worst level among wind, rain and snow, with its causes.

    If any value is missing the result is "No forecast". The one exception is a
    known No Travel condition: nothing missing could make that worse, so it stands.
    """
    levels: dict[str, Level] = {}
    if wind_mph is not None:
        levels["wind"] = wind_level_for_load(wind_mph, load_lb)
    if rain_in_hr is not None:
        levels["rain"] = rain_level(rain_in_hr)
    if snow_in_hr is not None:
        levels["snow"] = snow_level(snow_in_hr)

    worst = max(levels.values(), default=None)
    if len(levels) < 3 and worst != Level.NO_TRAVEL:
        return Assessment(level=None)
    if worst == Level.LOW:
        return Assessment(level=Level.LOW)

    causes = tuple(name for name, level in levels.items() if level == worst)
    # The load only matters if wind, without it, would have left a lower level.
    raised_by_load = causes == ("wind",) and wind_level(wind_mph) < worst
    return Assessment(level=worst, causes=causes, raised_by_load=raised_by_load)
