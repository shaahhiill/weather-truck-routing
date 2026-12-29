# Design

## Direction

- **Type:** Overpass, an open-source font based on the lettering of US highway signs.
- **Colour:** the risk levels are the only strong colours, and they darken as risk rises. Interstate blue marks actions and the current selection. The map tiles are muted.
- **Signature:** the risk strip on each route card shows the road from start to finish, coloured by risk.

## Principles

- A clean working tool for a driver, not a marketing page.
- The recommendation comes first, in plain words, with its reason.
- Never rely on colour alone. The level's name is always shown.

## Layout

- **Desktop:** a panel on the left with the form, recommendation, route cards and checkpoints. The map fills the rest, with the forecast slider over the bottom.
- **Phone:** the same parts, stacked in the order a driver needs them: the trip and recommendation, the map, then the route cards and checkpoints.

## Map

- All routes show at once, coloured by risk along the road. The selected route stands out.
- Routes can be selected from the map or the cards.
- Clicking a checkpoint shows its ETA, weather, level and cause.
- The heatmap has views for overall risk, wind, rain and snow, plus a play button.
- The truck's position follows the slider.

## Motion

- Motion explains a change and stays short.
- Reduced-motion settings are respected.
- The target for the slider and heatmap is 60 frames a second.

## Accessibility

- Everything works with a keyboard and has a visible focus style.
- Every control has a label.
- If the browser cannot show the map, a message says so and everything else still works.

## States

Loading, API error, no results, no forecast, and do not travel.
