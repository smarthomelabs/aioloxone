# WP-B.23: weather platform

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.23-weather` off `main` |
| Depends on | WP-B.5, WP-A.12 (weather model), WP-A.3 (weather table decoder) (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5. Run bundle with B.7 is fine |
| Size | S–M (≈ 1–1.5 days) |
| Owner | hardware, after merge, read-only: the owner's Miniserver publishes a `weatherServer` with 22 typed fields [O]; `LC-B.23-1` |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.23 -b wp/B.23-weather main
cd ~/github/wt/ha-loxone-miniserver-B.23
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §1 finding 3,
§2.7 (weather table layout), §2.11 (weather structure), §4 row "Weather",
§5 M4; `~/github/loxone-mac/docs/pyloxone/statistics-weather-visibility.md`
(read-only, [R]).

## Goal

1. One `weather` entity per Miniserver with a `weatherServer` section, on
   the hub device, unique id `<serial>-loxone_weather` (follows the fork's
   `<serial>-loxone_*` pattern for hub entities; add it to `unique_ids.py`).
2. Current conditions from the newest entry of the weather table
   (identifier 7): temperature, apparent temperature, dew point, humidity,
   pressure, wind speed and bearing, precipitation, condition. Units from
   `weatherFieldTypes` / `format` via the A.8 unit parser, mapped to HA
   `UnitOf*` (native units, HA converts).
3. `WeatherEntityFeature.FORECAST_HOURLY` from the 96 h table; forecast
   updates pushed with `async_update_listeners` when a new table arrives.
4. Condition from the Loxone **weather type id** (never the localised
   `weatherTypeTexts`), through one table in A.12
   (`loxone_weather_condition(type_id) -> str | None`); unknown ids → `None`
   and one debug log.
5. Values `None` until the first table; unavailable when disconnected.
6. Optional diagnostic sensors that HA weather lacks (solar radiation) are
   **not** in this WP; list them as a follow-up for B.11.
7. No parity records (the fork discarded the table, `message.py:284-290`);
   no pending file.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/pyloxone_api/message.py:284-290`
  `WeatherStatesTable.as_dict()` returns `{}`: the gap this WP closes.
- No other fork code; fixture `tests/fixtures/LoxAPP3.json` has no
  `weatherServer` (use an overlay).

### Code from earlier WPs

`aioloxone.controls.weather` (A.12: `WeatherServer` model, field types,
condition map, forecast entries with aware datetimes), the weather event
from the client's event stream (A.2 `WeatherEvent`), A.3 table decoder,
`aioloxone.testing` (the fake can push a weather table); B.5's entity base.

## Deliverables

- `custom_components/loxone_miniserver/weather.py`: `SCHEMAS` (hub-level
  schema keyed on the presence of `weatherServer`),
  `LoxoneWeather(LoxoneEntity, WeatherEntity)`; `PARALLEL_UPDATES = 0`.
- `strings/en/weather.json`, `icons/weather.json` only if needed.
- `tests/fixtures/controls/B.23.json`: a synthetic `weatherServer` section
  (shape from the Structure File, field ids 1–11 and 26–36 as R4 §2.11
  lists; no values from the owner's file).
- `tests/platforms/test_weather.py` + snapshot.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| Table layout: uuid, uint32 lastUpdate (s since 2009 UTC), int32 n, n × {int32 timestamp, weatherType, windDirection, solarRadiation, relativeHumidity; float64 temperature, perceivedTemperature, dewPoint, precipitation, windSpeed, barometricPressure} | D | Communicating v17 (R4 §2.7) | A.3 / A.12 | – |
| Entry `timestamp` epoch (2009 UTC vs unix) | I | R4 §5 verification debt | `aioloxone.protocol.timebase` choice in A.12 | `LC-B.23-1` (house, read-only: compare the first forecast hour with the Loxone app) |
| Condition map by type id (29 types on the device) | D (ids) / I (mapping to HA conditions) | Structure File `weatherTypeTexts`; [O] count | `loxone_weather_condition` | part of `LC-B.23-1` (owner notes 3 days of conditions vs the app) |
| Wind speed `km/h`, pressure `hPa`, precipitation `l/m²/h` → mm/h | O (formats on the device) | R4 §2.11 | A.8 unit parser | – |
| Forecast covers 96 h | D | R4 §2.11 | – | – |

## Tests (real `hass` + fake Miniserver)

- No `weatherServer` → no weather entity.
- With the overlay: `unknown`/`None` attributes until the fake pushes a
  table; then current values and condition; `weather.get_forecasts` with
  `type: hourly` via `hass.services.async_call(..., blocking=True,
  return_response=True)` returns 96 entries with aware datetimes in order.
- A second table updates the forecast subscribers.
- Unknown weather type → condition `None`.
- `snapshot_platform`.
- **Non-vacuity proof:** map by the localised text instead of the id; use
  unix epoch where 2009 is expected (or the reverse, whichever A.12 chose);
  drop the forecast listener update. Each must fail a named test.

## Documentation

`CHANGELOG.md` (new weather entity); `LIVE-CHECKS.md` `LC-B.23-1`;
`docs/integration.md` weather section (needs a Loxone weather service
subscription).

## Out of scope

Daily/twice-daily forecasts (only if the table supports them without
inference), weather sensors beyond the entity, the weather service
subscription itself.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools. Never copy the owner's `weatherServer` content.
- Conventional commits (`feat(weather): …`), ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```
  No `Signed-off-by`.

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q
# below the recommended floor; only if D2 allows, else report "skipped: below floor"
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker is up
```

## Report

README §4.8, plus: the condition table (type id → HA condition) with the
evidence tag of each row, and the epoch assumption.
