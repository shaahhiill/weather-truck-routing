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

## Tool versions

- TypeScript stays on 6.0, because `typescript-eslint` 8 does not support 6.1 or later.
- The JSX accessibility lint plugin does not support ESLint 10, so accessibility is checked in the browser.

## Still to check

- Whether Vercel's shared network addresses run into Open-Meteo's free limits.
- The real response size for Chicago to Denver at 10 miles.
