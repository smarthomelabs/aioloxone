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
- [ ] Controls carry no `details` block (the redaction hook leaves it out).
- [ ] The uuids are remapped: compare one uuid you know from Loxone Config —
      it must not appear. The last block of a remapped uuid may start
      `ffff504f94…`; the six digits after that must not be your MAC's.

### 3a. The manual pass: what the recorder cannot catch

**What the anonymiser does catch.** It replaces every name the structure
defines (rooms, categories, controls, users, the project, operating modes),
and every string in these *shapes*, wherever it sits:

- **IP addresses** (IPv4 and IPv6; also an IPv4 followed by a full stop) —
  network addresses, *not* postal addresses;
- **MACs** of any vendor: `aa:bb:cc:dd:ee:ff`, `aa-bb-…`, the Cisco form
  `aabb.ccdd.eeff`, and 12 bare hex digits that mix letters and digits;
  Loxone serials;
- **phone numbers** with a `+` prefix, or of 8 digits or more written with
  spaces (also non-breaking or thin spaces), `/`, `.`, `-` (also Unicode
  dashes) or `()`, also glued to `tel:`, `GSM:`, `Tel.` or a name and `/`;
  digit runs of 9 or more;
- **IBANs** (compact `BE71096123456769`, or in groups of four) and the
  **Belgian national register number** (`85.07.30-033.28`);
- **e-mail addresses**, also with accents (`jörg@müller.de`); URLs, host
  names and `loxonecloud.com` addresses.

**What it does not catch** — look for these yourself:

- **postal addresses** (`Kerkstraat 12, 9000 Gent`);
- **licence plates** (`1-ABC-234`);
- **coordinates written in text** (`51.05432, 3.71234`, or degrees,
  minutes and seconds) — only the `latitude`/`longitude`/`altitude` fields
  are set to `0`;
- **e-mail addresses written out** (`jan at telenet dot be`,
  `jan[at]telenet.be`);
- **names inside sentences** (`Hi Jo, door open`, `Opa Jef zijn kamer`):
  nothing tells a short name apart from an ordinary word;
- a phone written with **commas** (`0475,12,34,56`): a comma is the
  Belgian decimal mark, so `0475,1234` is read as a number;
- **tokens and base64 blobs**;
- an IP address in a field whose name contains `version` or `firmware`
  (such a field is read as a version number).

**Step by step.** Open `structure.json` in an editor. For each place below,
read every string value; anything from the list above, or anything that
says something about you, your house or the people in it, is a reason to
delete the entry and stop.

1. [ ] `rooms` → each room: every field other than `name` (already
       replaced) and `uuid` — including `image`.
2. [ ] `cats` → each category: every field other than `name` and `uuid` —
       including `image`.
3. [ ] `controls` → each control: every field other than `name`, `type`,
       `uuidAction`, `room`, `cat` and the uuids under `states` — read
       `defaultIcon`, `image`, `statistic` (including its `outputs`) and any
       other field. (`details` is already left out.)
4. [ ] `controls` → each control's `subControls` → each sub-control: the
       same fields as step 3.
5. [ ] `messageCenter`: every string value.
6. [ ] `weatherServer`: every string value other than the `format` entries
       and the `weatherFieldTypes` labels (`temperature`, `humidity`, …).
7. [ ] `globalStates`: only uuids should be there.
8. [ ] `operatingModes`: the keys are numbers, the values `Mode …`.
9. [ ] `times`, `autopilot`, `modes`, `roomGroups`, if present: every
       string value.
10. [ ] Any other top-level section: its strings should all read `Value …`
        (sections the anonymiser does not know are replaced whole); read
        them anyway.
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
      or a clock time (`12:34`). Check that **no kept number is one you
      recognise**: a code, a PIN, a latitude or longitude (`51.0543`), part of
      a phone number.
- [ ] No NFC code or tag: the reader's `lastcode`, `lasttag` and `events`
      records are dropped, and its `codes`/`history`, an intercom's `address`
      and a `TextInput` are always `Text …`. In the decoded list above, the
      reader's state uuids (look them up under the `NfcCodeTouch` control in
      `structure.json` → `states`) must not appear with any other text.
- [ ] Value, daytimer and weather tables carry numbers only; nothing to read.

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
