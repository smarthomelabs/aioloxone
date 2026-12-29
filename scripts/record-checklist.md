# Checklist: reviewing a recording before you share it

**A recording is never committed to this repository** — not even anonymised.
The corpus is synthetic only (owner decision 2026-12-06). This checklist is
for one person who recorded their own Miniserver and wants to share the
result by their own choice (with a maintainer, in a bug report).

`aioloxone record` anonymises and redacts every payload before it touches the
disk, and refuses to write when its self-check finds an original value. The
anonymiser is a **best-effort local tool**: it lowers what a recording gives
away, it does not prove that nothing identifying is left. This checklist is
the human second look, and it is the step that decides. Run it on the entry
directory before it leaves your machine. If any box cannot be ticked, delete
the entry and record again; never hand-edit a recording to fix it.

## 1. What the recorder printed

- [ ] The run ended with `wrote …/meta.json`, `structure.json`, `frames.jsonl`
      and no `AnonymiserLeakError`.
- [ ] The `anonymised:` and `dropped:` lines show counts only — no names, no
      addresses. (`dropped` normally lists `text_replies` and `commands`.)

## 2. `meta.json`

- [ ] `"source": "recorded"`, `"evidence": "O"`.
- [ ] `firmware` is the Miniserver's firmware text and `generation` one of
      `gen1`, `gen2`, `go`, `compact`.
- [ ] `date` is the capture date; `redaction` is
      `{"tool": "aioloxone.anonymise", "version": "<n>"}`.
- [ ] `notes` names the duration and counts only.

## 3. `structure.json` — search it, do not skim it

Search the diff for each of these; every hit is a reason to stop:

- [ ] your house, project, Miniserver or street name, your town;
- [ ] any room, category, control or operating-mode name you recognise
      (they must read `[redacted]`, `Room …`, `Control …`, `Mode …`);
- [ ] your user names or e-mail addresses;
- [ ] your serial or MAC in any spelling (`504F94…`, `50:4F:94:…`,
      lower case) — the entry's serial must be a synthetic value;
- [ ] any IP address of your network (`192.168.`, `10.`, `172.16–31.`); only
      `192.0.2.x` documentation addresses may appear;
- [ ] any host name, `loxonecloud.com` address or URL other than
      `….example.invalid`;
- [ ] coordinates other than `0`;
- [ ] `msInfo` fields `serialNr`, `projectName`, `msName`, `location`,
      `localUrl`, `remoteUrl` and `currentUser.name`: each is `[redacted]`.
- [ ] Controls carry no `details` block (the anonymiser leaves it out, and
      the redaction hook does again).
- [ ] The uuids are remapped: compare one uuid you know from Loxone Config —
      it must not appear. The last block of a remapped uuid may start
      `ffff504f94…`; the six digits after that must not be your MAC's.

### 3a. The manual pass: what the recorder cannot catch

**What the anonymiser does catch.** It walks the structure by a schema of
the structure spec (WP-P.11c, `docs/rework/design/P.11c-anonymiser-schema.md`).
A key the spec does not describe at that place is **removed** with its value,
at any depth: unknown top-level sections, `caller`, `mailer`, `mediaServer`,
`times`, `modes`, `autopilot` and `roomGroups`, and any field a room, category,
control or `msInfo` does not document. A value stays only in its documented
kind: a uuid (remapped); a control `type` the controls spec or the library
knows; a category `type` of `lights`, `indoortemperature`, `shading` or
`media`; a `format` that is a printf format with a unit; a `unit`; a weather
field label that names a documented weather quantity; a `color` `#RRGGBB` or a
number up to `0xFFFFFF`; an `image` only as a custom icon `Icons/<uuid>.png`
(no built-in icon list is documented, so every other icon reads `Value …`).
A number stays only in its documented range: a `defaultRating` 0 to 10, a
category `colorShade` 0 to 100, `restrictions` 0 to 63, a `statistic`
`frequency` 0 to 12 and its outputs' `id` 0 to 6 and `visuType` 0 to 2, a
weather field `id` 0 to 999; anything else is removed. A `format` is one
printf conversion with at most a two-digit width and precision. A state name
stays only when a *state table* of the controls spec lists it for the
control's own `type` (plus `jLocked`) — a command word such as `on` or a
detail field such as `maxLength` does not count — or for `globalStates`, the message centre and the weather server
their documented members; every other state name reads `Key …` and its value
reads `0` (value table) or `Text …` (text table). A sub-control suffix stays
as an I/O tag (`AI1`) or a documented state word, otherwise it reads `K…`.
Names read `Room …`/`Control …`/`Mode …`, other free text `Value …`; a
control's `details` block is left out. It also replaces every name the
structure defines (rooms, categories, controls, users, the project, operating
modes) wherever it appears, in any case and from two characters on (a
one-character name only as a whole value), and every string in these *shapes*,
wherever it sits:

- **IP addresses** (IPv4 and IPv6; also an IPv4 followed by a full stop) —
  network addresses, *not* postal addresses;
- **MACs** of any vendor: `aa:bb:cc:dd:ee:ff`, `aa-bb-…`, the Cisco form
  `aabb.ccdd.eeff`, and 12 bare hex digits that mix letters and digits;
  Loxone serials;
- **phone numbers** with a `+` prefix, or of 8 digits or more written with
  spaces (also non-breaking or thin spaces), `/`, `.`, `-` (also Unicode
  dashes) or `()`, also glued to `tel:`, `GSM:`, `Tel.` or a name and `/`;
  digit runs of 9 or more;
- **coordinates written as text**: a decimal with four or more fraction
  digits within ±180, also with leading zeros (`51.0543`, `51,0543`,
  `0013,1275`), a decimal with a degree sign or minutes (`51.05°`,
  `51°3'15"N`), and a latitude/longitude pair even when one half is round
  (`51.05, 3.72`, `53.26; 0.00`, `53,26; 13,12`) become `num-…`, in a text
  state as anywhere else (owner ruling 2026-12-06); round values such as
  `0.0000` are kept, and so is a number with an explicit non-geographic unit
  (`21.5432 °C`, `13.1275 kWh`);
- **IBANs** (compact `BE71096123456769`, or in groups of four) and the
  **Belgian national register number** (`85.07.30-033.28`);
- **e-mail addresses**, also with accents (`jörg@müller.de`); URLs, host
  names and `loxonecloud.com` addresses.

**What it does not catch** — look for these yourself. The schema means these
only survive in a value that was *kept* — a protocol word, a format, a number
in its documented range, a documented state's value or text-table measurement
— or in a frame; read those:

- **postal addresses** (`Kerkstraat 12, 9000 Gent`);
- **licence plates** (`1-ABC-234`);
- **coordinates in a kept number**: the value-table value of a *documented*
  state (the spec gives no range per state), or a coordinate with fewer than
  four fraction digits written alone (`51.05`); only the `msInfo` coordinate
  fields, the location states below and coordinate-shaped text are replaced;
- **e-mail addresses written out** (`jan at telenet dot be`,
  `jan[at]telenet.be`);
- **names the structure never defines** inside sentences (`Hi Jo, door
  open`, `Opa Jef zijn kamer`): only names the structure file defines are
  known; nothing tells any other name apart from an ordinary word;
- a phone written with **commas** (`0475,12,34,56`): a comma is the
  Belgian decimal mark, so `0475,1234` is read as a number;
- **tokens and base64 blobs**;
- a longitude written with a `W` (or `s`) hemisphere letter and no degree
  sign (`3.7174 W`): it reads as watts (seconds) and is kept;
- a short number with an allowed unit, or a clock time, in a documented
  state's text: it is kept as a measurement whatever it really is.

`msInfo.swVersion` is kept only when it cannot be an IPv4 address or is the
firmware text the Miniserver reported during the recording; any other
IPv4-shaped version is replaced.

**Step by step.** Open `structure.json` in an editor. For each place below,
read every string value; anything from the list above, or anything that
says something about you, your house or the people in it, is a reason to
delete the entry and stop.

Everything that reads `Key …`, `Value …` or `0` was replaced by the schema,
and anything the schema does not describe is gone; read what is *left*:

1. [ ] `rooms` → each room: every field other than `name` (already
       replaced) and `uuid` — including `image` and `color`.
2. [ ] `cats` → each category: every field other than `name` and `uuid` —
       including `image` and `type` (an undocumented category type already
       reads `Value …`).
3. [ ] `controls` → each control: every field other than `name`, `uuidAction`,
       `room`, `cat` and the uuids under `states` — read `type`, the state
       *names* under `states` (documented ones, the rest `Key …`) and
       `statistic` (including its `outputs` names and formats). (`details`,
       `image` and every undocumented field are already left out.)
4. [ ] `controls` → each control's `subControls` → each sub-control: the
       same fields as step 3.
5. [ ] `messageCenter`: every string value.
6. [ ] `weatherServer`: every string value other than the `format` entries
       and the `weatherFieldTypes` labels that name a documented quantity
       (`temperature`, `Wind Speed`, …; any other label reads `Value …`).
7. [ ] `globalStates`: only uuids should be there.
8. [ ] `operatingModes`: the keys are numbers, the values `Mode …`.
9. [ ] No other top-level section: `times`, `autopilot`, `modes`,
       `roomGroups`, `caller`, `mailer`, `mediaServer` and unknown sections
       are removed. If one is there, the entry was not written by anonymiser
       version 5 or later; delete it and stop.
10. [ ] `msInfo`: only `languageCode`, `swVersion`, `miniserverType`,
        `tempUnit`, `squareMeasure`, `sortByRating`, `currentUser`, `0`s and
        `[redacted]`/`Value …` values.

## 4. `frames.jsonl`

- [ ] Only `"dir": "in"` binary frames and `"dir": "out"` lines that read
      exactly `keepalive` or `jdev/sps/enablebinstatusupdate`.
- [ ] No `"kind": "text"` line from the Miniserver (`"dir": "in"`), and no
      binary frame whose header names identifier 0 (a text reply).
- [ ] **Decode the text tables and read every kept value.** With the entry
      outside any clone, at `<outside-repository>/<entry>`:

      ```bash
      uv run python - <outside-repository>/<entry> <<'PY'
      import sys
      from aioloxone.testing import load_corpus, to_expected
      for event in to_expected(load_corpus(sys.argv[1])):
          if event["type"] == "text_state":
              print(event["uuid"], repr(event["text"]))
      PY
      ```

      Every text must be either a `Text …` pseudonym, or a measurement (a
      number with an allowed unit, such as `21.5 °C`, `4711 W`, `0475,1234`)
      or a clock time (`12:34`) of a state the controls spec documents; an
      undocumented state's text and a coordinate-shaped text (`51.0543`) are
      already `Text …`. Check that **no kept number is one you recognise**: a
      code, a PIN, a short latitude or longitude (`51.05`), part of a phone
      number.
- [ ] No NFC code or tag: the reader's `lastcode`, `lasttag` and `events`
      records are dropped, and its `codes`/`history`, an intercom's `address`
      and a `TextInput` are always `Text …`. In the decoded list above, the
      reader's state uuids (look them up under the `NfcCodeTouch` control in
      `structure.json` → `states`) must not appear with any other text.
- [ ] Value, daytimer and weather tables carry numbers only, but **numbers
      can place the house**. The anonymiser sets every *location state* to
      `0` in the value table (and to `Text …` in the text table):
      `globalStates.sunrise`/`sunset` (with the recording date they give
      latitude and longitude to a few tens of kilometres), `miniserverTime`,
      and any state whose name holds sunrise, sunset, dawn, dusk, twilight,
      azimuth, elevation, altitude, latitude, longitude, the sun's position,
      day length, noon, local time, a time-zone, UTC, GMT or daylight-saving
      offset, or the words `lat`, `lon` or `lng` — in any case, with or
      without `_`, and in German or Dutch (`sonnenaufgang`, `zonsondergang`,
      `zeitzone`, `tijdzone`, `zomertijd`, …), also `midday`, `transit` and
      the sun's altitude (finding L-M10, reviews MI-3 and P.11b item 7). An
      undocumented state's value reads `0` as well. Check it: decode the value table
      the same way as the text table above, printing `event["value"]` for
      `event["type"] == "state"`, and
      confirm that the uuids of `globalStates.sunrise`, `sunset` and
      `miniserverTime` in `structure.json` read `0.0`. Then look for any other
      state whose value you would recognise as a place or a local time (an
      astronomical clock, a weather station's position): it is not covered
      by name, so delete the entry and stop.
- [ ] The weather table holds the house's local forecast; with the recording
      date it hints at the region (more coarsely than sunrise and sunset).
      The anonymiser keeps it on purpose: the owner ruled on 2026-12-06 that
      the forecast values are acceptable in a recording. Nothing to delete
      here for the forecast alone.

## 5. Before you share it

- [ ] The entry loads: `uv run python -c "from aioloxone.testing import
      load_corpus; load_corpus('<entry>')"` raises nothing.
- [ ] You read every box above yourself; the anonymiser's self-check passing
      is not enough (see "What it does not catch").
- [ ] **Do not commit it.** Keep the entry outside any clone of this
      repository, and share it directly with the person who asked for it.
      `tests/corpus/test_session_synthetic.py` fails on any recorded entry
      in `tests/corpus/`.
- [ ] Nothing else from the recording (a shell history line with the
      password, a scratch copy) is left anywhere you do not intend.
