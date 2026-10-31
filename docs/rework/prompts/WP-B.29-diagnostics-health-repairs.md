# WP-B.29: Diagnostics, system health, repairs, `/jdev/sys/info` health sensors

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.29-diagnostics-health-repairs` off `main` |
| Depends on | WP-B.3, WP-B.5 (merged); WP-A.12 (`/jdev/sys/info` parser, MessageCenter model), WP-A.15 (anonymiser) |
| Runs in parallel with | platform WPs, B.25, C.1 (this WP owns `diagnostics.py`, `system_health.py`, `repairs.py`, `health.py`, `issues.py`, `strings/*/{diagnostics,health,issues}.json`) |
| Size | M (≈ 2 days) |
| Owner | none |

```
R=~/github/ha-loxone-miniserver
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/ha-loxone-miniserver-B.29 -b wp/B.29-diagnostics-health-repairs main
cd ~/github/wt/ha-loxone-miniserver-B.29
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`; in the fork
(`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/07-platinum-gap-audit.md` §2.3 rows `diagnostics`,
`repair-issues`, §2.1 `appropriate-polling`;
`docs/rework/research/02-ha-best-practices.md` §1 (Gold `repair-issues`,
2026.11 `config_entry_id=` and `ir.async_refresh_issues`), §2.9;
`docs/rework/research/04-loxone-protocol-and-features.md` §2.12, §4
"System health and diagnostics", §5 S9; `docs/rework/00-rework-proposal.md`
§3 rule 5 (secrets) and §5.1 item 17.

## Goal

1. **Diagnostics** for the entry and per device, self-redacting: the
   library anonymiser does the structural redaction (names, rooms, uuids
   mapped consistently, serial, MAC, URLs, users) and
   `async_redact_data` removes credentials, tokens, salts, keys, visualisation
   codes, NFC `lastcode`/`lasttag`. Content: integration and library
   versions, HA version, firmware, Miniserver type, connection state and
   counters (messages, reconnects, last close code, token valid-until as a
   relative time), structure summary (type counts, unsupported types),
   options, last N library errors. Snapshot-tested.
2. **System health**: per entry, redacted (the fork shows serial, project
   name and URLs unredacted, R7 `diagnostics` row): reachable, connected
   since, firmware, event slots in use if known.
3. **Repairs** module with a fix-flow registry keyed by issue-id prefix
   (README §2: C.4 registers `takeover/repairs.py`), and the issues:
   `firmware_unsupported` (below the library minimum), `user_rights`
   (the user lacks a right a feature needs, from `tokenRights` /
   `currentUser.userRights`), `event_slots_exhausted` (library reported
   4008 / LL 901), `weak_password` (`unsecurePass` from `getjwt`),
   `certificate_expired` (`httpsStatus` 2), Message Center entries
   (ported), and the B.5 `on_unverified` hook as `command_unconfirmed`
   (one issue per control, cleared on the next verified write). Every
   issue passes `config_entry_id=`; stale ones are cleared through
   `ir.async_refresh_issues` (2026.11).
4. **Health sensors** from `/jdev/sys/info` (`health.py`, imported by
   `sensor.py` and `binary_sensor.py` as `health.SCHEMAS`): reboot reason,
   last boot, SD-card errors and usage, max heap, watchdog warnings,
   auth errors, socket errors, NTP errors; all diagnostic category,
   disabled by default except reboot reason. `/jdev/sys/info` is HTTP:
   poll it every 15 minutes (and once after each reconnect) with one owned
   task per entry; document this in `quality_scale.yaml` as the reason
   `appropriate-polling` is `done` (push for every control, a slow poll for
   health only).

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/diagnostics.py` (109 lines): `REDACT_KEYS`
  `:34-57`, `_jsononly` `:58`, `_connection_diagnostics` `:69-92` (reads a
  private library attribute `api._refresh_failures`: the new library must
  expose counters publicly; if A.7 did not, report the gap, do not read
  privates), `async_get_config_entry_diagnostics` `:93-109`.
- `custom_components/loxone/system_health.py` (53 lines).
- `custom_components/loxone/__init__.py:409-418` (`yaml_config_present`:
  not ported), `:721-795` (auth-failed issue: not ported, HA's reauth
  notice covers it, R7 `repair-issues`; firmware issue: ported).
- `custom_components/loxone/sensor.py:384-497` (`message_center_summary`,
  `message_center_issue_severity`, `message_center_entry_timestamp`,
  `_is_get_entries_response`, `message_center_issue_id`) and
  `:1939-2196` (`LoxoneMessageCenterSensor`, issue creation `:2123`). The
  model is in A.12; this WP owns the issues, B.11 owns the sensor.
- `custom_components/loxone/intercom.py:126-175` (`intercom_switches_replaced`:
  not ported; it was a fork-internal migration).
- Fork tests: `tests/test_diagnostics.py`, `tests/test_repairs.py` (459
  lines), `tests/test_message_center.py`, `tests/test_cov_system_health.py`,
  `tests/test_111_nfc_credential_leak.py` (the redaction cases to keep).

### Code from earlier WPs

B.3 runtime/client, B.5 `commands.on_unverified` hook, A.12
`aioloxone.controls.system` (`SysInfo` parser, `MessageCenter`), A.7
connection counters and `SlotsExhausted` event, A.4 token fields
(`unsecure_password`, rights), A.15 anonymiser, A.8
`redacted_state_uuids` (credential states).

## Deliverables

- `diagnostics.py`: `async_get_config_entry_diagnostics`,
  `async_get_device_diagnostics` (the control's structure entry
  anonymised, its current states with credential states removed, its
  entities' registry options).
- `system_health.py`.
- `repairs.py`: `async_create_fix_flow(hass, issue_id, data)` dispatching
  on prefix through `FIX_FLOWS: dict[str, Callable[..., RepairsFlow]]`
  with a registration function `register_fix_flow(prefix, factory)`;
  fix flows here: `weak_password` (opens reauth), `command_unconfirmed`
  (confirm-and-dismiss).
- `issues.py`: one function per issue (`async_raise_…`/`async_clear_…`),
  all with `config_entry_id=`, translated, `learn_more_url` to the docs
  page where it helps; Message Center issue ids keep the fork format
  `message_center_<entry>_<uuid>` (R8 §1.1).
- `health.py`: descriptions for the sys/info sensors and the poller.
- `strings/en/{diagnostics,health,issues}.json`, `icons/health.json`.
- `quality_scale.yaml`: flip `diagnostics`, `repair-issues`,
  `appropriate-polling` (with the comment above).
- `tests/diagnostics/` (syrupy snapshots for entry and device
  diagnostics), `tests/repairs/`, `tests/health/`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `/jdev/sys/info` is an undocumented XML tree with `RebootReason`, `SDerrors`, `MaxHeap`, … | [O] | R4 §2.12 | A.12 parser; `health.py` | `LC-B.29-1` (read-only): owner compares the health sensors with `/jdev/sys/info` fetched in a browser once |
| `httpsStatus` 2 = certificate expired | [D] | R4 §2.1 | `certificate_expired` | – (no TLS on the house) |
| 4008 / LL 901 = no event slot free (31 clients) | [D] | R4 §2.1, §2.8 | `event_slots_exhausted` | – |
| `unsecurePass` in the `getjwt` reply flags a weak password | [D] | R4 §2.5 | `weak_password` | `LC-B.29-2` (read-only): owner reads whether the house user is flagged |
| NFC `lastcode`/`lasttag` must never leave the library | security | proposal §3 rule 5, fork 1.1.1 fix | `redacted_state_uuids` + `async_redact_data` | – |
| An issue must be something the user can fix | [D] rule page | R7 `repair-issues` | no `auth_failed` issue (reauth covers it) | – |

## Tests (real `hass`, fake Miniserver)

- Diagnostics snapshots (entry and one device) with
  `get_diagnostics_for_config_entry`; a regex test that none of the
  fixture's serial, MAC, user, password, token, room names, control names
  or NFC states appear (feed an NfcCodeTouch `lastcode` first).
- System health output redacted.
- Each issue: raised under its condition on the fake server (old firmware
  in `cfg/apiKey`, 4008 close, `unsecurePass: true`, `httpsStatus: 2`,
  a Message Center entry), cleared when the condition goes; the
  `weak_password` fix flow starts reauth; the registry dispatch works for
  a test-registered prefix.
- Health sensors: values from the fake `/jdev/sys/info`; the poller polls
  at the interval (freezegun) and after a reconnect; disabled by default
  except reboot reason.
- **Non-vacuity proof:** remove `lastcode` from the redaction set; omit
  `config_entry_id=`; poll every 30 s; skip the anonymiser. Each must fail
  a named test; record in commit bodies.

## Documentation

- `CHANGELOG.md` `## Unreleased` in prose voice.
- `docs/integration.md` "Troubleshooting": the diagnostics download and
  each repair as symptom → cause → resolution (C.9 polishes).
- `LIVE-CHECKS.md`: `LC-B.29-1`, `LC-B.29-2`.

## Out of scope

Takeover issues (C.*), unsupported-control issue (B.26), the Message
Center sensor itself (B.11), statistics (A.13), an `update` entity.

## Rules

- Do not push, tag, publish or open anything on GitHub; never contact the
  Miniserver or the owner's Home Assistant; never use `mcp__loxone__*`.
- No private library attributes; report missing public counters.
- Small commits (`feat(diagnostics): …`, `feat(repairs): …`,
  `feat(health): …`), no `Signed-off-by`, each ending with
  ```
  Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>
  ```

## Verification

```
uv sync --locked
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_strings.py --check
uv run python scripts/check_coverage.py --report     # diagnostics.py must be 100 %
L=~/github/aioloxone/src
D=~/Library/Caches/pyloxone
PYTHONPATH=$L:. $D/pytest-ha2026.11b -q          # HA 2026.11.0b0
PYTHONPATH=$L:. $D/pytest-ha2026.9 -q            # HA 2026.9.1, only if D2 floor <= 2026.9
PYTHONPATH=$L:. /Users/alexandergeeraerts/github/PyLoxone/.venv/bin/python -m pytest -q   # HA 2026.8.1, only if D2 floor <= 2026.8
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest   # if Docker runs
```

## Report

README §4.8, plus: a redacted sample of the entry diagnostics, the list
of issue ids, library counters you needed and whether they were public.
