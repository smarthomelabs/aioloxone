# Weather control — behaviour spec

Family: the `weatherServer` structure section plus the weather table
streams — not a control type: nothing registers in the area registry.
Shared rules: [README](README.md). Anchor: v17 §weatherServer 388-420;
value decoding anchor: the observed identifier-7 table shape, owned by
the protocol spec (`docs/spec/protocol.md` §5, weather table; corpus
`tests/corpus/tables-weather`).

## The model, in one paragraph

Weather values do **not** arrive as ordinary per-uuid state pushes: the
Miniserver delivers them as an *identifier-7 table* (the weather table)
on two stream uuids — `actual` (the situation right now) and `forecast`
(the next 96 hours) [D §weatherServer 397-404 + O — the identifier-7
corpus shape, `docs/spec/protocol.md` §5]. The section exists **only** when a (cloud) weather service is configured [D 389], so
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

## Condition decoding — the id table

The entry's `weatherType` is a numeric **id**, never text [D]; the
condition comes from that id alone. The full table (members are the
frozen public names pinned by the interface snapshot; the text column is
the **device** English wording — display at runtime always reads the
section's own `weatherTypeTexts`, never this column):

| id | member | device English text | evidence |
|---|---|---|---|
| 0 | `UNKNOWN` | no entry in the device's 29-entry list (field fixtures elsewhere spell 0 "mixed weather") | [O LC-A.12-8 device publishes ids 1-29; unknown-id fallback [S]] |
| 1 | `CLEAR_SKY` | Clear Sky | [O — firmware-17 device list, LC-A.12-8] |
| 2 | `CLEAR` | Clear | [O LC-A.12-8] |
| 3 | `PARTLY_CLOUDY` | Partly Cloudy | [O LC-A.12-8] |
| 4 | `HEAVY_CLOUD_COVER` | Heavy Cloud Cover | [O LC-A.12-8 — the public Loxone knowledge base words this id differently; the device wins (§wording conflict)] |
| 5 | `CLOUDY` | Cloudy | [O LC-A.12-8] |
| 6 | `FOG` | Fog | [O LC-A.12-8] |
| 7 | `OVERCAST` | Overcast | [O LC-A.12-8 — same wording-conflict note as id 4] |
| 8 | — | "not in use" → `UNKNOWN` | [O LC-A.12-8 gap; D-public knowledge base agrees] |
| 9 | — | "not in use" → `UNKNOWN` | [O LC-A.12-8 gap] |
| 10 | `LIGHT_RAIN` | Light rain | [O LC-A.12-8] |
| 11 | `RAIN` | Rain | [O LC-A.12-8] |
| 12 | `HEAVY_RAIN` | Heavy rain | [O LC-A.12-8] |
| 13 | `DRIZZLE` | Drizzle | [O LC-A.12-8] |
| 14 | `SLEET` | Sleet | [O LC-A.12-8] |
| 15 | `HEAVY_FREEZING_RAIN` | heavy freezing rain | [O id and member via LC-A.12-8's device list; wording carried by the member name — the verbatim text is not recorded in this repository] |
| 16 | `LIGHT_SHOWER` | light shower | [O as id 15] |
| 17 | `HEAVY_RAIN_SHOWERS` | heavy rain showers | [O as id 15] |
| 18 | `THUNDERSTORMS` | Thunderstorms | [O LC-A.12-8; verbatim in the field fixture] |
| 19 | `STRONG_THUNDERSTORMS` | strong thunderstorms | [O as id 15] |
| 20 | `LIGHT_SNOW` | light snow | [O as id 15] |
| 21 | `SNOW` | snow | [O as id 15] |
| 22 | `HEAVY_SNOW` | heavy snow | [O as id 15] |
| 23 | `LIGHT_SNOW_SHOWERS` | light snow showers | [O as id 15] |
| 24 | `HEAVY_SNOW_SHOWERS` | heavy snow showers | [O as id 15] |
| 25 | `LIGHT_SLEET` | light sleet | [O as id 15] |
| 26 | `SLEET_WET` | sleet, wet | [O as id 15 — the one member whose wording the name cannot reconstruct verbatim; the comma form is [I], display text is device-delivered anyway] |
| 27 | `HEAVY_SLEET` | heavy sleet | [O as id 15] |
| 28 | `LIGHT_SLEET_SHOWERS` | light sleet showers | [O as id 15] |
| 29 | `HEAVY_SLEET_SHOWERS` | heavy sleet showers | [O as id 15] |

* Ids 8 and 9 decode, together with **every** id outside the table (and
  with a boolean, a container or an unparsable value — README §Value
  reading rules 1-4), as *unknown*: never guess a condition for a future
  firmware [S].
* **Wording conflict:** the public Loxone knowledge-base page words ids
  4-7 differently from the device texts ("heavy cloud cover" / "cloudy"
  / "fog" / "overcast" shifted between the two sources) — on that
  conflict the **device text wins**, because it is what this Miniserver
  means; **LC-A.12-8** asks for the read-only `weatherTypeTexts` dump
  that settles it. Renaming a member cannot change an id; the ids are
  the wire fact, the column is vocabulary.
* `condition_text(condition)` returns the project-language text for the
  id from the section, `None` when the section carries none — display
  fallback is the consumer's job [D 412-414].

The table's evidence is one [O] source (LC-A.12-8's device list,
recorded with the 2026 device-authority survey for ids 1-14 plus the
8/9 gap; ids 15-29 pinned by member through that same device) — the
entry stays open until the redacted dump is committed as a capture;
that dump cannot shift an id, only spell its text.

## Timestamps

* The table carries a `last_update` moment (protocol layer, RFC-ish
  header) and each entry a raw int32 timestamp [O, the identifier-7
  corpus shape — `docs/spec/protocol.md` §5].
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
