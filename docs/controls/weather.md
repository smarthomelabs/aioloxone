# Weather (`aioloxone.controls.weather`)

Built by work package A.12. Sources: the `weatherServer` structure section
[D], the identifier-7 table layout decoded by A.3 [D], the maintainer's
firmware-17 device for the observed type texts and field shapes [O], and
Loxone's public *Weather Server* knowledge base [D-public]. Open
questions: `LC-A.12-5`, `LC-A.12-8` (and the table epoch itself, LC-A.3-3).

## Values only arrive in tables

Weather values never appear on the plain value stream [O, R4 §2.11] — they
come as identifier-7 weather tables, decoded by A.3's
`aioloxone.protocol.tables.decode_weather_table`. This module maps the
decoded `WeatherTableEntry` onto typed objects:

- `decode_weather_table(table, fields)` → `WeatherSnapshot(uuid,
  last_update, entries, fields, kind)`;
- `ForecastEntry.raw` keeps A.3's `WeatherEntry` untouched (raw
  `timestamp_raw` included); `.time` converts through A.3's named epoch
  helper — the per-entry epoch is [I] and settled by LC-A.3-3/LC-A.12-5;
- `.condition` maps the `weatherType` **id** to `WeatherCondition` —
  never the localised text [D]: ids are stable, `weatherTypeTexts` follow
  the project language. Ids outside the enum and the two documented
  "not in use" slots (8, 9) stay `UNKNOWN` (never guess) [O, D-public];
- `WeatherSnapshot.first` is the current situation on the *actual* table
  [O, R4 §2.11]; the forecast table spans the next 96 h [D].

## The weatherServer section

`WeatherServer.from_info(structure.weather_server)` (typed by A.8; `None`
in → `None` out, no weather subscription [D]) provides:

- `actual_uuid` / `forecast_uuid` (the two stream states [D]) and
  `state_name(uuid)` — the caller stamps `WeatherSnapshot.kind`;
- `fields`: `weatherFieldTypes` entries (`{id, name, analog, unit?,
  format?}` [O shape]) sorted by id;
- `type_texts` / `condition_text(condition)`: the project-language
  display text, decoupled from the enum [D].

`WeatherCondition` member names follow the device's English
`weatherTypeTexts` for ids 1-29 [O]; the public knowledge base words ids
4-7 differently and the device wording wins [D-public, LC-A.12-8].
