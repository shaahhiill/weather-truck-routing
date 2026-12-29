# Project memory

Facts and decisions worth keeping between work sessions. The rules the app follows are in the [README](../README.md#decisions).

## Found by testing the live APIs (29 December 2026)

- Valhalla returned 2 routes, not 3, for both Chicago to Denver and Chicago to Milwaukee.
- Adding a via point to Chicago to Denver fails with error 154, because the total goes over 1,500 km. Joining two half-routes works. The best one tested took 1.08 times the fastest time and shared about 1% of its road with the others.
- Both of Valhalla's own Chicago to Denver routes leave I-80 at Kearney, Nebraska, and come back about 6 miles later. Doubling back is therefore compared with the fastest route, not with zero.
- Some joined routes go back over the same road near the via point, so this must be checked.
- Send Valhalla requests as POST. In a GET made by Python, spaces in the JSON become `+` and it returns error 100.
- OSRM returned 1 route for Chicago to Denver, and it can route New York to Los Angeles.
- Open-Meteo returned 100 places for 61 hours in under a second. It returns an error when asked for hours past its 16-day range.
- Windows `curl` fails the secure connection to both routing servers. Node connects normally.

- The Chicago to Denver plan at 10 miles is about 420 KB, or 70 KB compressed. Vercel's limit is 4.5 MB. It takes about 10 seconds the first time.
- Photon returns 403 to clients that do not name themselves, so the app sends its own `User-Agent`.
- Photon's location bias gave poor results ("springfield" found creeks). Limiting the search to the United States worked better.

## Frontend

- MapLibre 6 needs `setWorkerUrl` with Vite's `?worker&url` import, or the map stays blank in the production build.
- Rain and snow are shown exactly. Rounding 0.098 to 0.10 made a correct Low look wrong.

- The map loads separately, so the first download is 76 KB of JavaScript instead of 343 KB (compressed). MapLibre's stylesheet must still load before ours in `main.tsx`. When it loaded last, the map had no height and was blank.
- An automated accessibility check (axe, WCAG 2.2 AA) found no problems on the form, phone and desktop views.

## Heatmap speed (measured on Intel UHD 630 graphics, 1440 by 900)

- Playing: 58.9 frames a second on Los Angeles to San Francisco, 59.6 on Chicago to Denver, 60 on New York to Los Angeles.
- Dragging the slider on New York to Los Angeles: 60 frames a second.
- Drawing one frame takes about 1 ms. Setting up a trip takes about a quarter of a second.
- MapLibre does not re-read a paused canvas. Calling `play()` then `pause()` uploads it once.

## Tool versions

- TypeScript stays on 6.0, because `typescript-eslint` 8 does not support 6.1 or later.
- The JSX accessibility lint plugin does not support ESLint 10, so accessibility is checked in the browser.

## Weather limit on the live site

- Two long trips within a minute reached Open-Meteo's limit of 600 places. It answers 429 with a `Retry-After` header, and works again after that time. The app now waits and asks once more, only for the batches that were refused.
