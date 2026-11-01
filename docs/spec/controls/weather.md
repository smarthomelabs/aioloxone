# Weather control — behaviour spec

Family: the `weatherServer` structure section plus the weather table
streams — not a control type: nothing registers in the area registry.
Shared rules: [README](README.md). Anchor: v17 §weatherServer 388-420;
value decoding anchor: the observed identifier-7 table shape (R4 §2.11,
recorded in `LIVE-CHECKS.md`).

## The model, in one paragraph

Weather values do **not** arrive as ordinary per-uuid state pushes: the
Miniserver delivers them as an *identifier-7 table* (the weather table)
on two stream uuids — `actual` (the situation right now) and `forecast`
(the next 96 hours) [D §weatherServer 397-404 + O R4 §2.11]. The section
exists **only** when a (cloud) weather service is configured [D 389], so
"no weatherServer section" is a normal configuration, not an error, and
every accessor must tolerate its absence. The table decodes at the
protocol layer; this family maps it onto typed entries, names the
streams, and decodes the condition id.

## Section decoding [D]

| Key | Decoding | Source |
|---|---|---|
| `states` | exactly the stream names `actual` and `forecast` → state uuids; `actual_uuid`/`forecast_uuid` read them, `state_name(uuid)` inverts the map (unknown uuid → `None`) | [D 397-404] |
| `formats` | per-quantity display formats (printf-style text) — display material, never a decoding input | [D §weatherServer] |
| `weatherFieldTypes` (Miniserver 8+) | list/map of `{id, name, analog, unit?, format?}`; entries without an int `id` are skipped; the consumer-visible order is **sorted by id**, because JSON object order carries no meaning [S] | [D 415-417 + S] |
| `weatherTypeTexts` | condition id → *project-language* text — display only; keys that are not integers are skipped | [D 412-414] |

Field types ride along with a decoded snapshot so a consumer can label
and unit-check values by Loxone field id, but **no entry value depends
on them** — an unknown field id still yields its number [D + O].

## Condition decoding

The entry's `weatherType` is a numeric **id**, never text [D]; the
condition comes from that id alone:

* ids 0-7 and 10-29 name conditions (0 = unknown/sun, clear/partly
  cloudy/cloudy/fog/overcast, rain, sleet, snow, thunderstorm families —
  the exact wording per id follows the `weatherTypeTexts` a
  firmware-17 device publishes in English [O, maintainer's device]);
* ids 8 and 9 are documented "not in use" [O — the device publishes the
  gap] and decode, together with **every** id outside the table, as
  *unknown*: never guess a condition for a future firmware [S];
* the public Loxone knowledge-base page words ids 4-7 differently from
  the device texts [D-public] — on that conflict the **device text
  wins**, because it is what this Miniserver means; the wording
  difference is settled by **LC-A.12-8**, the id→name table by
  LC-A.12-8's observation half. Renaming a member cannot change an id.

`condition_text(condition)` returns the project-language text for the
id, `None` when the section carries none — display fallback is the
consumer's job [D 412-414].

## Timestamps

* The table carries a `last_update` moment (protocol layer, RFC-ish
  header) and each entry a raw int32 timestamp [O R4 §2.11].
* **The per-entry epoch is unverified** — Unix vs Loxone-2009 base:
  [I], **LC-A.3-3 / LC-A.12-5**. One named helper converts entry
  timestamps; the raw value stays available next to the converted one,
  so the flip is that helper plus nothing [I]. A consumer that must not
  be wrong compares *entries to each other* (spacing, ordering) rather
  than trusting the absolute wall-clock read [S].
* The first entry of the `actual` table is the current situation [O].

## Not weather

The `weatherStation`-type hardware blocks (sensor inputs) are not part
of this family and deliver no values here; a project may feed the
weather section from the cloud *or* a station — the decoding above is
identical either way [D].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — weather:** a missing `weatherServer` section
  is *no subscription*, distinct from an empty/unknown table, distinct
  from a decoded value of `0` (0 °C, 0 % humidity, wind 0 are real
  readings); `weatherType` 0 is the documented *unknown*, which is still
  "a value arrived" — do not collapse it with "no table yet"; a field
  without `unit` is unknown-unit, not unitless-by-declaration; an entry
  timestamp of 0 decodes through the same helper, epoch caveat
  included [D + S].
* **§5.3 pins:** the id→condition table including the 8/9 gap and the
  unknown-id fallback, the "sorted by id" field order, the actual-is-
  first-entry observation and the two stream names belong in tests the
  docs cannot drift from [D + O].
* **Frozen public names** (N6): `WeatherServer`, `WeatherField`,
  `WeatherCondition`, `WeatherSnapshot`, `ForecastEntry`,
  `decode_weather_table`, `STREAM_NAMES`.
* **Open flips:** LC-A.3-3 / LC-A.12-5 (per-entry epoch — one helper),
  LC-A.12-8 (id 4-7 wording; ids only, never the numeric decode).
