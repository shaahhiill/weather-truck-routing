# Architecture

This describes the intended design. [Tasks.md](Tasks.md) shows which parts are built.

## Overview

```
Browser (React, MapLibre)
   |  /api/*
Django API ---- Valhalla (truck routes), OSRM (backup)
           ---- Open-Meteo (forecast)
           ---- Photon (place search)
```

The browser uses one address. In development, Vite forwards `/api` to Django. On Vercel, a rewrite does the same.

## Backend modules

All in `backend/planner/`. The logic modules do not import Django, so they can be tested without a server.

| Module | Job |
|---|---|
| `geo` | Distances, polyline decoding, line simplifying |
| `risk` | Weather bands and load rules |
| `recommend` | Ranks routes and writes the reason |
| `routing` | Gets routes, makes up the third one, works out ETAs |
| `weather` | Fetches forecasts in batches, reads the value at an ETA |
| `corridor` | Chooses the interval and the places that need a forecast |
| `geocode` | Searches for places |
| `service` | Joins the modules into one plan |
| `views`, `serializers` | HTTP and input validation |

## Planning a trip

1. Validate the input.
2. Get up to 3 clearly different routes.
3. Place checkpoints and work out each ETA from the router's time for each stretch of road.
4. Fetch the forecast once for the checkpoints and the area around the routes.
5. Give each checkpoint a level from the weather at its ETA.
6. Add up miles per level, rank the routes and write the reason.
7. Return everything in one response, including 48 hours of heatmap data.

## Design choices

- **No database.** Plans come from live data and nothing is saved. The cache only saves time, and the app works without it.
- **Extra routes are joined from two halves.** Valhalla limits a request to 1,500 km. Chicago to Denver is about 1,474 km in a straight line, so adding a point to one side goes over. Requesting each half separately avoids this.
- **Heatmap work happens in the browser.** Moving the slider makes no network requests. Which forecast points affect each pixel is worked out once per trip, and each frame only blends numbers. The slider's time is kept outside React, so moving it redraws only the slider and the map.
- **One set of risk rules.** The browser needs the rules to colour the heatmap. The cases in `backend/tests/fixtures/risk_cases.json` test both the Python and the TypeScript version, so the two cannot drift apart.

## Limits to respect

| Service | Limit |
|---|---|
| Open-Meteo, free | 600 calls a minute, 5,000 an hour, 10,000 a day |
| Valhalla, public server | 1,500 km per request |
| Vercel, free | 4.5 MB per response, 300 seconds per request |
