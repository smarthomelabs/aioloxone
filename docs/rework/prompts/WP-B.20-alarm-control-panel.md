# WP-B.20: alarm_control_panel platform

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.20-alarm-control-panel` off `main` |
| Depends on | WP-B.5, WP-B.4 (options flow with `alarm_code_format`), WP-A.10 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | S–M (≈ 1–1.5 days) |
| Owner | decision **D14** (secured code format default; if unanswered use `text`, the fork 1.1 default, and say so). Hardware, after merge: `LC-B.20-1` on the house alarm (unsecured; owner present) |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.20 -b wp/B.20-alarm-control-panel main
cd ~/github/wt/ha-loxone-miniserver-B.20
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/review/LIVE-MINISERVER-CHECKS.md` "RESOLVED 2026-09-13" (the alarm
direction) and #33, `docs/review/prompts/2026-10/WP-7.5-alarm-code-format.md`,
`docs/rework/research/04-loxone-protocol-and-features.md` §3.5 (Alarm) and
§2.6 (secured commands).

## Goal

1. Parity: one panel per `Alarm`, unique id `<uuidAction>`, entity ids as
   in the snapshot (2 records).
2. The **live-verified** direction stays exactly: ARMED_HOME = `delayedon/0`
   (motion suppressed, `disabledMove` 1), ARMED_AWAY = `delayedon/1`;
   NIGHT = HOME, VACATION = AWAY; disarm = `off`. Read: `armed` and
   `disabledMove` → HOME, `armed` alone → AWAY.
3. State model: `None` (unknown) until `armed` is reported; `TRIGGERED`
   while `level > 0`; `ARMING` while armed with a future `armedAt` (exit
   delay) if A.10 exposes it; `PENDING` while `nextLevelAt` is in the
   future and `level == 0` only if the Structure File supports that
   reading (otherwise leave it out and say so).
4. Secured alarms (`isSecured`): the code is required for arm and disarm,
   sent through `client.secured_command` (A.6/A.7: `getvisusalt` → hash →
   `jdev/sps/ios`); `code_format` from the entry option `alarm_code_format`
   (`text` / `number`, D14); a wrong code (`Code 500`) raises the translated
   `ServiceValidationError` `invalid_code`. Unsecured alarms: `code_format
   None`, `code_arm_required False`, regardless of the option.
5. Attributes: `level`, `armed_delay`, `armed_delay_total` as in the fork
   (`alarm_arm_delay_attributes`), no secrets.
6. `tests/parity/pending/alarm_control_panel.txt` is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/alarm_control_panel.py:27-54`
  `alarm_arm_value`; `:55-76` night/vacation; `:77-106`
  `_as_int_seconds`, `alarm_arm_delay_attributes`; `:107-126`
  `alarm_code_format`; `:127-147` setup (option read at `:137`);
  `:148-325` `LoxoneAlarm` (state uuids `:189-194`, event handler
  `:207-228`, secured sends `:261`, `:270`).
- Fork tests to mine: `tests/test_fan_alarm_media.py`,
  `tests/test_wp75_alarm_code_format.py`, `tests/test_control_lock.py`.

### Code from earlier WPs

`aioloxone.controls.security.Alarm` (states, arm command builders with the
verified direction, A.10); the client's `secured_command` and
`LoxoneSecuredCodeError` (A.2/A.6); B.4's `options_flow.py`
(`alarm_code_format`); B.5's registry, entity, command decorator.

## Deliverables

- `custom_components/loxone_miniserver/alarm_control_panel.py`: `SCHEMAS`,
  `LoxoneAlarmPanel`; `PARALLEL_UPDATES = 1`.
- `strings/en/alarm_control_panel.json` (exception `invalid_code`,
  `code_required`), `icons/alarm_control_panel.json` if needed.
- `tests/platforms/test_alarm_control_panel.py` + snapshot; delete
  `tests/parity/pending/alarm_control_panel.txt`.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `delayedon/0` = HOME (motion off), `/1` = AWAY | **O** (verified 2026-09-13) | fork LIVE-MINISERVER-CHECKS "RESOLVED"; F#1 | `alarm_arm_command(mode)` (A.10) | F#1 resolved; keep the regression test |
| `level` 1–6, `> 0` = alarm | D | Structure File v17 Alarm | A.10 | `LC-B.20-1`: trigger a test alarm on the house with the owner present; read `level`, panel shows `triggered`, then `quit` (B.15) |
| `armedAt`, `nextLevelAt` are Unix seconds | D | R4 §2.13 time bases | `aioloxone.protocol.timebase` | – |
| Secured command, `Code 500` = wrong password | D | R4 §2.6 | client | F#33 (secured alarm, letter in the code) carried |
| `jdev/sps/ios` still accepted on fw 17 | I | R4 §5 verification debt | client | F#33 |
| The visualisation password may contain letters | R | `~/github/loxone-mac/docs/pyloxone/secured-controls.md` §3 | – | F#33 |

## Tests (real `hass` + fake Miniserver)

- Unknown before `armed`; `armed=1, disabledMove=1` → `armed_home`;
  `disabledMove=0` → `armed_away`; `level=2` → `triggered`; disarmed → `disarmed`.
- `alarm_arm_home`, `alarm_arm_away`, `alarm_arm_night`,
  `alarm_arm_vacation`, `alarm_disarm` via
  `hass.services.async_call("alarm_control_panel", …, blocking=True)` send
  the exact commands; state does not change until fed.
- Secured alarm (overlay `tests/fixtures/controls/B.20.json`): `code_format`
  follows the option (`text`/`number`), code `ab12` reaches the fake as an
  `ios` command (the fake checks the hash), wrong code → `invalid_code`;
  missing code → `code_required`; the unsecured alarm ignores the option.
- Options change via `hass.config_entries.options.async_init/async_configure`
  reloads the entry and the attribute follows.
- No code, salt or hash appears in logs (caplog DEBUG) or attributes.
- `snapshot_platform`.
- **Non-vacuity proof:** swap `/0` and `/1`; hard-code `CodeFormat.NUMBER`;
  send the code unsecured via `io`. Each must fail a named test.

## Documentation

`CHANGELOG.md`; `LIVE-CHECKS.md` `LC-B.20-1`, F#1 (resolved) and F#33
carried; `docs/integration.md` alarm section (the direction table, the
option).

## Out of scope

The acknowledge button (B.15), the alarm level event (B.16), the motion
switch `dismv` (follow-up; list it in the report), the `<alarm>/sensors`
Tracker sensor (B.11), `checkuservisupwd` stored codes (post-1.0, R4 S11),
CentralAlarm.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Never log or store the code.
- Conventional commits (`feat(alarm): …`), ending with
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

README §4.8, plus: the D14 default used and whether the owner chose it,
which of ARMING/PENDING you implemented and on what evidence, and the exact
owner steps for `LC-B.20-1`.
