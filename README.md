# Truck route weather

Helps a truck driver choose the safest route from the weather, the load weight and the travel time.

**Live app:** https://truck-route-weather-app.vercel.app

- Finds up to three clearly different truck routes.
- Checks the forecast every 10, 25 or 50 miles, for the time the truck will arrive there.
- Scores the risk from wind, rain, snow and load weight, then recommends a route and says why.
- Shows every route and checkpoint on a map, with a weather heatmap and a 48-hour forecast slider.

The backend is Django and Django REST Framework. The frontend is React, TypeScript and MapLibre GL JS.

## Run it

You need Python 3.12+ and Node 22.12+. Use two terminals. These commands are for Windows PowerShell.

```powershell
# Terminal 1: API on http://127.0.0.1:8000
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
$env:DEBUG = "1"
.venv\Scripts\python manage.py runserver
```

```powershell
# Terminal 2: app on http://localhost:5173
cd frontend
npm install
npm run dev
```

On macOS or Linux, use `.venv/bin/python` and `export DEBUG=1`.

## Test it

The tests use saved API responses, so they never go online.

```powershell
# In backend
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .

# In frontend
npm test
npm run lint
npm run build
```

## Deploy it to Vercel

The app is two Vercel projects from this one repository. Create the backend first, because the frontend needs its address.

The live site comes from the `develop` branch. Vercel uses `main` unless told otherwise, so in each project go to **Settings > Environments > Production** and set the branch to `develop`. Then deploy `develop` again.

**1. Backend**

1. Choose **Add New > Project** and import this repository.
2. Set the project name to `truck-route-weather-api` and the root directory to `backend`. Keep the detected Django preset.
3. Add these environment variables, then deploy:

   | Name | Value |
   |---|---|
   | `SECRET_KEY` | A long random string. Make one with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
   | `ALLOWED_HOSTS` | `.vercel.app` |

   Leave `DEBUG` out, so it stays off.
4. Open `https://<backend address>/api/health`. It should show `{"status":"ok"}`.

**2. Frontend**

1. Compare the backend address Vercel gave you with [frontend/vercel.json](frontend/vercel.json). If they differ, change the file and push, or the app will call the wrong server.
2. Import the repository again. Set the project name to `truck-route-weather-app` and the root directory to `frontend`. Keep the detected Vite preset. It needs no environment variables.
3. Deploy, open the site and plan a trip.

The browser only talks to the frontend address. Vercel passes `/api` requests on to the backend, so there is no CORS setup.

## How it works

1. The form sends the trip to `POST /api/plan`, which checks the input.
2. Valhalla gives truck routes for the loaded weight. If there are fewer than three, the app makes more through a main road to one side.
3. Each route gets checkpoints. Their arrival times come from the router's time for each stretch of road.
4. Open-Meteo gives an hourly forecast for the checkpoints and the area around the routes.
5. Each checkpoint gets a risk level from the weather at its arrival time and the load.
6. The routes are ranked by Severe miles, then High miles, then average risk, then travel time.
7. One response carries everything, including all 48 hours of weather. The slider makes no network requests.

The [architecture notes](Docs/architecture.md) cover the modules and the reasons behind the design.

## Documents

The [Docs](Docs) folder holds the requirements, architecture, design, rules, tasks and project notes.

## Settings

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Required unless `DEBUG` is on |
| `DEBUG` | `1` for local development. Off by default |
| `ALLOWED_HOSTS` | Comma-separated host names, needed in production |

## Decisions

These are the rules the app follows where the brief leaves room.

**Risk levels**

- When a value sits in two bands, the higher risk applies: rain of 0.25 in/hr is High. Rain and snow become No Travel only above 1.00 and 3.0 in/hr.
- Wind bands are continuous: 34.6 mph is Moderate and 35.0 mph is High.
- A checkpoint's level is its worst single condition.
- Wind means sustained wind. Gusts are shown but do not set the level.
- Load limits are strict: exactly 30,000 lb does not trigger the "over 30,000 lb" rule.
- If any of wind, rain or snow is missing, the checkpoint is "No forecast". The exception is when a known value is already No Travel, because nothing missing could make it worse.

**Ranking routes**

- Each checkpoint covers the road up to halfway to its neighbours.
- Average risk is weighted by miles, from Low = 0 to No Travel = 4.
- A route with any No Travel miles ranks below every route without them. If all routes have some, the app says not to depart and shows the least bad one.
- If every route has No Travel miles, the one with the fewest is the least bad.
- Unknown miles count as Severe when routes are compared, so a long gap in the forecast never looks safe.
- Values are compared as the driver sees them: miles to 0.1 and average risk to 0.01.
- A missing forecast is shown as "No forecast", never as Low. A route with unknown miles ranks below fully forecast routes, but above No Travel routes. Its card shows the unknown miles, and the recommendation says when they changed the ranking.

**Weather**

- Each checkpoint uses the forecast for the time the truck gets there. Wind is blended between hours. Rain and snow use the total for the hour being driven.
- A checkpoint uses the forecast for a point within about 2 miles, so that nearby checkpoints can share one.
- The free weather service allows about 600 places a minute. A trip uses at most 500. If a trip needs more, the next larger interval is used and the app says so. If the limit is already used up, the app waits up to a minute and fetches the rest.
- If part of the forecast cannot be fetched, those miles show "No forecast". If none of it can, the app shows an error.
- The recommendation is explained by comparing it with the fastest route.

**Heatmap**

- The heatmap and checkpoints use the same risk rules, load rules and hourly rain and snow totals. At any whole hour, the same place gets the same level in both. The heatmap blends only between hours, and between forecast points.
- The wind, rain and snow views use the same bands but not the load rules, because they show one condition at a time. The overall view includes the load rules.
- Within Low, a stronger tint means closer to Moderate.
- The heatmap reaches 45 miles from a route, fading out over the last 20.
- The slider covers 0 to 48 hours from departure. A trip is allowed if the forecast covers the drive but not all 48 hours. The later hours show "No forecast".

**Routing**

- Valhalla provides truck routes. If it is down, or the trip is over 1,500 km in a straight line, the app uses OSRM. OSRM gives car routes and times, and a notice beside the results says so.
- When the service offers fewer than three routes, the app makes more by routing through a main road to one side of the fastest route. It prefers the most different one, because that is more use in a storm.
- A route is left out if it shares over 85% of its road with another, takes over 1.6 times as long as the fastest, or doubles back over 2 miles more than the fastest does.
- If no truck route exists, the app says so and does not offer a car route.
- Truck weight is the load plus 33,000 lb for an empty tractor and trailer. The router assumes its default truck height and length.

**Place search**

- Search covers the United States only.

**Units and time**

- The app uses mph, inches per hour, miles and pounds. Times are calculated in UTC and shown in the user's local time with the zone named.

## Known limits

- There are no driver breaks or hours-of-service rules. Travel time is driving time only.
- The form asks only for weight, so routes assume the router's default truck height and length.
- Trips over 1,500 km in a straight line use car routes and times.
- The routing, weather and search services are free public servers. They can be slow or busy, and the app says so when they are.
- Forecasts reach 16 days ahead, and later days are less certain.
- This is a planning aid. Check official road and weather warnings before driving.

## Credits

- Truck routes: [Valhalla](https://github.com/valhalla/valhalla), hosted by [FOSSGIS](https://www.fossgis.de/)
- Backup car routes: [OSRM](https://project-osrm.org/)
- Weather: [Open-Meteo](https://open-meteo.com/), licensed under CC BY 4.0
- Place search: [Photon](https://photon.komoot.io/) by komoot
- Map data and tiles: [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- Font: [Overpass](https://overpassfont.org/)

## Use of AI tools

I built this with AI coding tools. They wrote much of the code, tests and documentation from my requirements. I set the rules and priorities, made the decisions listed above, and reviewed and merged the work one phase at a time.
