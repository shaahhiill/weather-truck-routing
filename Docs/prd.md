# Product requirements

## Problem

A truck driver choosing a route needs to know what the weather will be when they reach each stretch of road, not what it is now. A safe load in light wind can be unsafe in strong wind, so load weight matters too.

## User

A truck driver, or a dispatcher planning for one, before departure.

## The user enters

- Origin and destination
- Departure date and time
- Load weight in pounds (0 to 80,000)
- How often to check the weather: every 10, 25 or 50 miles

## The app must

1. Offer 3 route options from a routing API, or say so when fewer exist.
2. Sample weather at each checkpoint for the truck's estimated arrival time there.
3. Work out weather risk from the rules below.
4. Recommend the best route and give the reason in one sentence.
5. Show routes, checkpoints, risk levels, ETAs and summaries on a map.
6. Show a weather heatmap along the corridor, with a 0 to 48 hour slider.

## Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules:

- Wind of 55 mph or more: No Travel for any load
- Wind of 45–54 mph with a load over 30,000 lb: No Travel
- Wind of 35–44 mph with a load over 40,000 lb: Severe

## Choosing a route

Compare in this order: fewest Severe miles, fewest High miles, lowest average risk, shortest travel time. The [README](../README.md#decisions) lists how No Travel, missing forecasts and shared limits are handled.

## Out of scope

- Driver breaks and hours-of-service rules
- Turn-by-turn navigation
- Accounts and saved trips
- Weather alerts after departure
