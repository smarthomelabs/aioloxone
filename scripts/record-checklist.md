# Checklist: reviewing a recording before it is committed

`aioloxone record` anonymises and redacts every payload before it touches the
disk, and refuses to write when its self-check finds an original value. This
checklist is the human second look. Run it on the `git diff` of the new entry
directory **before** `git add`. If any box cannot be ticked, delete the entry
and record again; never hand-edit a recording to fix it.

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

**What the anonymiser does catch.** Outside `msInfo` it is *default-deny*
(finding L-M11): a key stays only when it is a protocol key of the structure
spec (`name`, `type`, `uuidAction`, `room`, `cat`, `image`, `states`,
`isSecured`, `defaultRating`, `restrictions`, `details`, …), a uuid or an id;
a state name or sub-control suffix stays only while it holds none of your
room, category or control names. A string stays only under such a key and in
that key's documented form: a control `type` the library knows, a category
`type` of `lights`, `indoortemperature`, `shading` or `media`, a `format` a
printf format with a unit, an `image` a lower-case icon name (at most under
`Icons/` or `IconsFilled/`) or `<uuid>.svg`, a weather field label one of the
documented weather quantities, a `color` `#RRGGBB`, a `states` value a uuid.
A number stays only under a numeric key **of the record that holds it**: a
room's `defaultRating` and room `type`; a category's `defaultRating`,
`color` and `colorShade`; a control's or sub-control's `defaultRating` and
`restrictions`; a `statistic`'s `frequency` and its outputs' `id` and
`visuType`; the `id` of a weather field, a `times` entry and a `modes` entry.
The same key name anywhere else, and every number in `caller`, `mailer`,
`mediaServer` and any section the anonymiser does not know, reads `0`. Every
other key reads `Key …`, every other string `Value …` (or
`Room …`/`Control …`/`Mode …` for a name) and every other number `0`; a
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
  digits within ±180 (`51.0543`, `51,0543`) and a latitude/longitude pair
  (`51.05, 3.72`) become `num-…`, in a text state as anywhere else
  (owner ruling 2026-12-06); round values such as `0.0000` are kept;
- **IBANs** (compact `BE71096123456769`, or in groups of four) and the
  **Belgian national register number** (`85.07.30-033.28`);
- **e-mail addresses**, also with accents (`jörg@müller.de`); URLs, host
  names and `loxonecloud.com` addresses.

**What it does not catch** — look for these yourself. Default-deny means these
only survive in a value that was *kept* — a protocol word, a format, an icon
path, a number under a protocol key, a text-table measurement — or in a frame;
read those:

- **postal addresses** (`Kerkstraat 12, 9000 Gent`);
- **licence plates** (`1-ABC-234`);
- **coordinates in a kept number**: a value-table value whose state name
  does not say what it is, or a coordinate with fewer than four fraction
  digits written alone (`51.05`); only the `msInfo` coordinate fields, the
  location states below and coordinate-shaped text are replaced;
- **a name the structure never defines used as a state name** (a `states`
  key `AnnaPieters`): only known names are found inside keys;
- **e-mail addresses written out** (`jan at telenet dot be`,
  `jan[at]telenet.be`);
- **names the structure never defines** inside sentences (`Hi Jo, door
  open`, `Opa Jef zijn kamer`): only names the structure file defines are
  known; nothing tells any other name apart from an ordinary word;
- a phone written with **commas** (`0475,12,34,56`): a comma is the
  Belgian decimal mark, so `0475,1234` is read as a number;
- **tokens and base64 blobs**;
- an IP address in a field whose name contains `version` or `firmware`
  (such a field is read as a version number).

**Step by step.** Open `structure.json` in an editor. For each place below,
read every string value; anything from the list above, or anything that
says something about you, your house or the people in it, is a reason to
delete the entry and stop.

Everything that reads `Key …`, `Value …` or `0` was replaced by the
default-deny rule; read what is *left*:

1. [ ] `rooms` → each room: every field other than `name` (already
       replaced) and `uuid` — including `image` and `color`.
2. [ ] `cats` → each category: every field other than `name` and `uuid` —
       including `image` and `type` (an undocumented category type already
       reads `Value …`).
3. [ ] `controls` → each control: every field other than `name`, `uuidAction`,
       `room`, `cat` and the uuids under `states` — read `type`,
       `defaultIcon`, `image`, the state *names* under `states`, `statistic`
       (including its `outputs` formats) and any other field. (`details` is
       already left out.)
4. [ ] `controls` → each control's `subControls` → each sub-control: the
       same fields as step 3.
5. [ ] `messageCenter`: every string value.
6. [ ] `weatherServer`: every string value other than the `format` entries
       and the `weatherFieldTypes` labels that name a documented quantity
       (`temperature`, `Wind Speed`, …; any other label reads `Value …`).
7. [ ] `globalStates`: only uuids should be there.
8. [ ] `operatingModes`: the keys are numbers, the values `Mode …`.
9. [ ] `times`, `autopilot`, `modes`, `roomGroups`, if present: every
       string value.
10. [ ] Any other top-level section: its name and keys should read `Key …`,
        its strings `Value …` and its numbers `0` (sections the anonymiser
        does not know are replaced whole); read them anyway.
11. [ ] `msInfo`: only `languageCode`, `swVersion`, `miniserverType`,
        `tempUnit`, booleans, `0`s and `[redacted]`/`Value …` values.

## 4. `frames.jsonl`

- [ ] Only `"dir": "in"` binary frames and `"dir": "out"` lines that read
      exactly `keepalive` or `jdev/sps/enablebinstatusupdate`.
- [ ] No `"kind": "text"` line from the Miniserver (`"dir": "in"`).
- [ ] **Decode the text tables and read every kept value.** From the
      repository root, with the entry at `tests/corpus/<entry>`:

      ```bash
      uv run python - tests/corpus/<entry> <<'PY'
      import sys
      from aioloxone.testing import load_corpus, to_expected
      for event in to_expected(load_corpus(sys.argv[1])):
          if event["type"] == "text_state":
              print(event["uuid"], repr(event["text"]))
      PY
      ```

      Every text must be either a `Text …` pseudonym, or a measurement (a
      number with an allowed unit, such as `21.5 °C`, `4711 W`, `0475,1234`)
      or a clock time (`12:34`). A coordinate-shaped text (`51.0543`) is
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
      without `_`, and in German or Dutch (`sonnenaufgang`, `zonsondergang`, …)
      (finding L-M10, review MI-3). Check it: decode the value table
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

## 5. Validation and commit

- [ ] `uv run pytest tests/test_corpus_schema.py` passes with the entry in
      place.
- [ ] The entry replays: `uv run pytest tests/cli/test_record.py` still
      passes (it does not read your entry, but proves the recorder you used).
- [ ] Commit the entry on its own, without a work-package change, with the
      evidence tag and firmware in the message, for example:
      `corpus: house recording (O, fw 17.2.8.28, gen1)`.
- [ ] Nothing else from the recording (a shell history line with the
      password, a scratch copy) is left anywhere in the repository.
