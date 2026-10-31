# WP-B.21: media_player platform (AudioZoneV2, rebuilt from the v17 spec)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.21-media-player` off `main` |
| Depends on | WP-B.5, WP-A.12 (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5. B.28 (services) depends on this WP for the TTS/favourite entity methods |
| Size | M (≈ 1.5 days) |
| Owner | hardware: the owner's house has no Audioserver. Live checks need Dave's installation (HW-Dave) or a volunteer; D15 decides when Dave is invited |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.21 -b wp/B.21-media-player main
cd ~/github/wt/ha-loxone-miniserver-B.21
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §1 finding 6, §3.6
(AudioZoneV2), §4 row "Audioserver", §5 M1/M3;
`docs/review/LIVE-MINISERVER-CHECKS.md` #5, #6, #7, #14; the Structure File
v17 AudioZoneV2 section (`~/Library/Caches/pyloxone/StructureFile-v17.txt`,
around line 1526).

## Goal

The fork's media player is "fiction both ways" (R4): it reads states that
do not exist (`active`, `mute`, `source`, `sourceList`, `favouriteList`,
`metadata`) and sends commands that are not documented (`on`, `off`,
`mute/…`, `source/…`). Rebuild it from what v17 documents, and nothing
else:

1. Parity: one `media_player` per `AudioZoneV2`, unique id `<uuidAction>`
   (1 record in the snapshot).
2. State from `playState` (−1 unknown → `None`, 0 stopped → `IDLE`,
   1 paused → `PAUSED`, 2 playing → `PLAYING`) and `power` (0 → `OFF`).
   Available only while `serverState == 2` **and** `clientState == 2`
   (otherwise unavailable; log once).
3. Features: play (`play`, which also powers the client on), pause
   (`pause`), stop (fork F#14 used `pause`; keep that only behind the A.12
   helper and its live check), next/prev, volume set (`volume/{0–100}`,
   scaled with `maxVolume` if A.12 says so), volume step (`volUp`/`volDown`;
   **only** these when `volumeModes` has bit 2 "external up/down pulses"),
   `play_media` for zone favourites (`playZoneFav/{id}`, media type
   `favorite`), TTS via an entity method `async_speak(text, volume)`
   (`tts/{text}/{volume}`; B.28 registers the service).
4. No turn on/off, mute, source or metadata: v17 documents no such
   commands or states. `TURN_ON` maps to `play` only if A.12 documents it
   as the power-on path; say which.
5. Bluetooth (`bluetooth/{0|1}`) is not a media-player feature: list it as a
   follow-up switch (it belongs to B.14), do not add it here.
6. `tests/parity/pending/media_player.txt` is empty and deleted.

## Inputs

### Port from (fork at `d266d8e`) — mostly to delete

- `custom_components/loxone/media_player.py:26` `PARALLEL_UPDATES = 0`;
  `:32-46` features; `:55-76` `play_state_to_media_player_state` (keep the
  idea); `:77-225` `audio_zone_stop_value`, `audio_zone_power_command`,
  `audio_zone_mute_command`, `audio_zone_source_command`,
  `audio_zone_two_state`, `audio_zone_source_options`,
  `audio_zone_names_in_details`, `audio_zone_stream_names_list`,
  `audio_zone_metadata` (fiction: do **not** port); `:258-493`
  `LoxoneAudioZoneV2` (commands at `:421-492`).
- Fork tests: `tests/test_wp67_audio_zone.py`, `tests/test_fan_alarm_media.py`
  (mine for play-state cases only; their power/mute/source cases pin fiction).

### Code from earlier WPs

`aioloxone.controls.media.AudioZoneV2` (states, `volumeModes` bits,
command builders, A.12); B.5's registry, entity, command decorator. The
Audioserver listen-only module (A.14) is **not** used here.

## Deliverables

- `custom_components/loxone_miniserver/media_player.py`: `SCHEMAS`,
  `LoxoneAudioZone(LoxoneEntity, MediaPlayerEntity)`, `async_speak`,
  `async_play_favourite`; `PARALLEL_UPDATES = 1`.
- `strings/en/media_player.json` (exceptions `volume_absolute_unsupported`,
  `favorite_unknown`), `icons/media_player.json` if needed.
- `tests/platforms/test_media_player.py` + snapshot; delete
  `tests/parity/pending/media_player.txt`.
- `docs/decisions/B.21-audiozone-from-spec.md`: what was removed and why,
  so users of the fork's mute/source know.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| States `serverState`, `clientState`, `playState`, `power`, `volume`, `volumeStep`, `maxVolume` (16.1), `bluetooth` (15.0) | D | Structure File v17 AudioZoneV2 | A.12 | – |
| Commands `play`, `pause`, `prev`, `next`, `volume/{v}`, `volUp`, `volDown`, `tts/{text}/{volume}`, `playZoneFav/{id}`, `bluetooth/[1/0]`, `presence/{on,off}` | D | same | A.12 builders | `LC-B.21-1` (HW-Dave: each command, read back `playState`/`volume`) |
| `volumeModes` bit 2: send `volUp`/`volDown` instead of absolute values | D | same (since 12.2) | `audio_zone_volume_mode(details)` | `LC-B.21-2` |
| Stop = `pause` | I | fork F#14 | A.12 `audio_zone_stop_command` | F#14 carried |
| Favourite ids and names: not in the structure file | I | R4 §2.13 (Audioserver API holds them) | `play_media` accepts a numeric id only | `LC-B.21-3` |
| TTS text must be URI-encoded? | I | spec silent | A.12 `tts_command(text, volume)` | part of `LC-B.21-1` |
| `on`/`off`/`mute`/`source` for AudioZoneV2 | fiction | R4 §1.6 [D][R] | removed | F#5–F#7 closed as "not documented" |

## Tests (real `hass` + fake Miniserver)

- Unknown until `playState`; each `playState` and `power` value maps as in
  Goal 2; unavailable until both server and client states are `2`.
- `media_play`, `media_pause`, `media_stop`, `media_next_track`,
  `media_previous_track`, `volume_set`, `volume_up`, `volume_down`,
  `play_media` (favourite) via `hass.services.async_call("media_player", …,
  blocking=True)` send the documented commands; with `volumeModes` bit 2,
  `volume_set` raises the translated error and `volume_up` sends `volUp`.
- Supported features exclude TURN_ON/OFF (unless justified), VOLUME_MUTE,
  SELECT_SOURCE.
- `async_speak` sends the encoded TTS command (direct entity-method test;
  the service test is B.28's).
- `snapshot_platform`.
- **Non-vacuity proof:** reintroduce `on`/`off` power commands; ignore
  `volumeModes`; read availability from `power`. Each must fail a named test.

## Documentation

- `CHANGELOG.md` "Changed/Removed": mute, source and power controls are
  gone because Loxone does not document them; metadata needs the
  Audioserver API (post-1.0, with Dave).
- `LIVE-CHECKS.md` `LC-B.21-1`…`3`; close F#5–F#7 as superseded.

## Out of scope

Audioserver metadata, cover art, browse media and grouping (post-1.0,
A.14 and later), the bluetooth switch (follow-up for B.14), presence
simulation, AudioZone v1 and CentralAudioZone.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools.
- Parity unique id byte-for-byte; no `_attr_icon`; no hard-coded English.
- Conventional commits (`feat(media_player): …`), ending with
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

README §4.8, plus: the list of removed fork features, the exact checklist
for Dave (`LC-B.21-1`…`3`), and whether `TURN_ON` maps to `play`.
