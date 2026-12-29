# Project rules

## Git

- `develop` is the working branch. Never commit to it directly.
- Branch from `develop` as `feat/`, `fix/` or `chore/` plus a short name.
- Every change goes through a pull request into `develop`.
- PR descriptions are short: what changed, why, and how it was tested.

## Code

- Correct and clear comes before extra features.
- Each module has one job. Risk, ranking, routing and weather code does not import Django.
- Comments explain why, not what the next line does.
- TypeScript runs in strict mode. Ruff and ESLint must pass.

## Data

- The app never shows made-up weather or routes. Fake data belongs only in tests.
- Check a third-party API with a real request before writing code for it.
- A missing forecast is "No forecast", never Low.
- Calculate times in UTC. Convert only for display.

## Tests

- Tests never call live services. They use saved real responses.
- Every band edge and load limit is tested below, at and above its value.

## Security

- No secrets in the code. Settings come from environment variables.
- `DEBUG` is off unless it is turned on.
- All API input is validated.
- Plans and searches are limited per visitor.
- Logs say what kind of failure happened, never where someone is going.
- The site's security headers are in `frontend/vercel.json`. A new outside service must be added to its content security policy.
