# WP-B.16: event platform (pushbuttons, doorbell, NFC accesses, Tracker, notifications)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.16-event` off `main` |
| Depends on | WP-B.5, WP-A.9, WP-A.10, WP-A.12 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | M (≈ 1.5–2 days) |
| Owner | hardware, after merge: NFC Code Touch and Tracker in the owner's house (read-only observation, `LC-B.16-1`, `LC-B.16-2`) |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.16 -b wp/B.16-event main
cd ~/github/wt/ha-loxone-miniserver-B.16
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/02-ha-best-practices.md` §2.7 (event entities,
`ButtonEventType`, no device triggers),
`docs/rework/research/04-loxone-protocol-and-features.md` §3.2 (NfcCodeTouch),
§3.6 (Intercom, Tracker), §2.9 (`globalStates.notifications`), §4 rows
"Alarms with history" and "Notifications", and proposal §5.1 row 5.

## Goal

Event entities replace the fork's bus events and device-trigger wishes
(R2 §0.3): automations trigger on entity state, not on `loxone_event`.

1. **Doorbell** (parity): `Intercom`/`IntercomV2` `<uuid>/bell`,
   `EventDeviceClass.DOORBELL`, event type `ring`, fired on a rising `bell`
   edge only.
2. **NFC access** (replaces the fork's `loxone_nfc_auth` bus event): one
   event entity per NfcCodeTouch; event types for granted / denied (from
   the history entry type, if A.10 decodes it; otherwise one type
   `access`); attributes `user` and the access type; **never** `lastcode`,
   `lasttag` or `lastid`.
3. **Pushbutton presses**: `EventDeviceClass.BUTTON`, standard
   `ButtonEventType` types derived from `active` edges (`press` on 0→1;
   add `release` only if the edge model justifies it). Disabled by default
   (noisy).
4. **Tracker**: one event per new entry line (the fork kept a 255-character
   sensor; that sensor stays in B.11 for parity).
5. **Notifications**: one event entity on the hub device for
   `globalStates.notifications` (title, message, level, uuid).
6. **Alarm level change**: event on the Alarm device when `level` changes
   (types `alarm`, `cleared`).
7. A start, a reconnect or a structure reload is a **baseline**, never an
   event (fork rule, `sensor.py:713-800`).
8. `tests/parity/pending/event.txt` (2 records: the two `/bell` doorbells)
   is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/event.py:25` `EVENT_RING`; `:45-52` `_ringing`;
  `:53-107` `LoxoneIntercomDoorbell` (unique id `<uuid>/bell` at `:75`,
  baseline on reconnect `_on_connection_state`).
- `custom_components/loxone/sensor.py:652-712` `nfc_code_date`,
  `nfc_auth_event_payload`; `:713-800` `LoxoneNfcCodeTouchSensor`: the
  trigger is `historyDate` (fallback `codeDate`), the first value after a
  start or reconnect is a baseline, `lastcode`/`lasttag` never consumed.
- `custom_components/loxone/sensor.py:1537-1612` `tracker_entries`,
  `LoxoneTrackerSensor`; `:1902-1938` `LoxoneNotificationsSensor`.
- Fork tests to mine: `tests/test_intercom.py`,
  `tests/test_wp610_nfc_lightscene.py`, `tests/test_111_nfc_credential_leak.py`
  (credential-strip assertions), `tests/test_wp66_controls.py` (Tracker).

### Code from earlier WPs

`aioloxone.controls.intercom` (bell), `aioloxone.controls.security`
(NfcCodeTouch, Alarm level, Tracker; the credential state list from
`aioloxone.structure`, A.8), `aioloxone.controls.inputs` (Pushbutton),
`aioloxone.controls.system` (notifications); B.5's registry and entity.

## Deliverables

- `custom_components/loxone_miniserver/event.py`: `SCHEMAS`, one
  `LoxoneEventEntity` with an `edge_fn(previous, current) -> list[(type,
  attrs)]` in the description, baseline handling on (re)connect;
  `PARALLEL_UPDATES = 0`.
- Unique ids: parity `<uuid>/bell`; new: `<uuid>/access` (NFC),
  `<uuid>/press` (Pushbutton), `<uuid>/entries` (Tracker),
  `<uuid>/level` (Alarm), `<serial>-loxone_notifications` (hub). Add them
  to `unique_ids.py` with tests.
- `strings/en/event.json` (entity names and every `event_type` state
  translation), `icons/event.json`.
- `tests/platforms/test_event.py` + snapshot; delete
  `tests/parity/pending/event.txt`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `bell` is 1 while ringing; a ring = rising edge | D / O (fork) | Structure File v17 Intercom; fork `event.py:45-57` | `doorbell_rang(prev, cur)` | F#17 carried |
| An NFC access is a change of `historyDate` (ms timestamp); `codeDate` changes when a code is edited | D / O partial | Structure File v17 NfcCodeTouch; fork `sensor.py:713-735`; F#21 partially confirmed | `nfc_access_occurred(prev, cur)` | `LC-B.16-1`: tap a tag on the house reader, observe exactly one event, no credential in the attributes |
| Granted vs denied from the `history` entry `type 0–13` | D (types) / I (mapping) | R4 §2.13 | `nfc_access_kind(type)` in A.10 | part of `LC-B.16-1` |
| Credential states (`lastcode`, `lasttag`, `lastid`) never leave the library | project rule | proposal §3 rule 5, fork 1.1.1 fix | A.8 credential list | test |
| Pushbutton `active` 0→1 is a press | D | Structure File v17 p.110 | `pushbutton_edges` | volunteer |
| Tracker `entries`: `|`-separated, `\x14` newline, at most `maxEntries` | D | Structure File v17 p.134 | `tracker_new_entries(prev, cur)` (diff, not re-emit) | `LC-B.16-2` (house Tracker: arm/disarm alarm logs an entry; one event per new line) |
| Notification push shape `{uid, ts, type 10, title, message, data{lvl, uuid}}` | D | R4 §2.9 | A.12 | volunteer |
| Alarm `level > 0` = alarm, back to 0 = cleared | D | R4 §3.5 | A.10 | – |
| Baseline after start/reconnect never fires | O (fork design) | fork `sensor.py:713-800`, `event.py` | entity base | test |

## Tests (real `hass` + fake Miniserver)

- Doorbell: `feed(bell, 1)` → one `ring` event (state = timestamp,
  attribute `event_type == "ring"`); `1` again → no new event; `0` then `1`
  → second event. Reconnect while `bell == 1` → no event.
- NFC: first `historyDate` value after setup → no event; a new value →
  one event with `user` from `lastuser`; feed `lastcode`/`lasttag` values
  and assert they appear in no state, no attribute, no bus event, no log
  record (caplog at DEBUG).
- Pushbutton, Tracker (two new lines in one update → two events, in
  order), notifications, alarm level, each with a baseline test.
- `snapshot_platform` for the event platform (enabled and
  disabled-by-default entities).
- **Non-vacuity proof:** fire on every `bell` value instead of the rising
  edge; trigger NFC on `codeDate`; remove the baseline; let `lastcode` into
  the attributes. Each must fail a named test.

## Documentation

- `CHANGELOG.md`: the new event entities; `loxone_nfc_auth` is replaced by
  the NFC event entity (C.6 provides the opt-in legacy bus event).
- `LIVE-CHECKS.md`: `LC-B.16-1`, `LC-B.16-2`; F#21 updated.
- `docs/integration.md` "Supported functionality": events section (one
  automation example per event entity, UI first).

## Out of scope

Legacy bus events and `loxone_send` (C.6), integration triggers
(`triggers.yaml`; only if docs-triggers needs them later), control history
(`gethistory`, post-1.0), NFC history polling beyond what the state stream
gives.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Never log, fire or expose NFC codes, tags or ids; the test above must
  pin it.
- Conventional commits (`feat(event): …`), ending with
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

README §4.8, plus: the event types per entity, the new unique-id keys, and
the exact owner steps for `LC-B.16-1` and `LC-B.16-2`.
