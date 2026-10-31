# WP-B.22: camera and image platforms (intercom video and last bell picture)

| | |
|---|---|
| Repository | `ha-loxone-miniserver` |
| Branch | `wp/B.22-camera-image` off `main` |
| Depends on | WP-B.5, WP-A.10 (intercom model), WP-A.6 (encrypted `securedDetails` request, HTTP on the injected session) (merged) |
| Runs in parallel with | every other platform WP; must not run with B.3/B.4/B.5 |
| Size | M (≈ 2 days) |
| Owner | hardware: no intercom in the owner's house; live checks need a volunteer with an Intercom (v1) and an IntercomV2 |

You work in a git worktree of `ha-loxone-miniserver`:

```
git -C ~/github/ha-loxone-miniserver fetch --all --prune
git -C ~/github/ha-loxone-miniserver worktree add ~/github/wt/ha-loxone-miniserver-B.22 -b wp/B.22-camera-image main
cd ~/github/wt/ha-loxone-miniserver-B.22
```

Read first: `AGENTS.md`, `.agents/skills/ha-integration-dev/SKILL.md`,
`.agents/skills/ha-testing/SKILL.md`, `.agents/skills/loxone-protocol/SKILL.md`;
in the fork (`/Users/alexandergeeraerts/github/PyLoxone`):
`docs/rework/research/04-loxone-protocol-and-features.md` §2.6 (secured
details), §2.13 (Intercom, IntercomV2), §3.6, §5 M10, §6.1 (homebridge-loxone-proxy);
the Structure File v17 Intercom and IntercomV2 sections
(`~/Library/Caches/pyloxone/StructureFile-v17.txt`, around lines 3440–3620).

## Goal

The most-requested missing feature (six upstream issues, R4 M10):

1. **camera** per `Intercom` / `IntercomV2`:
   - v1: the URL comes from the encrypted `securedDetails.videoInfo`
     (`streamUrl`, `alertImage`, `user`, `pass`), fetched once per setup
     through the A.6 client; replace `cloudDNS` with the Miniserver's
     resolved IP and `remoteConnect` with
     `https://{adoptedip}.{snr}.dyndns.loxonecloud.com:{port}` [D].
   - v2: from the `address` state (or `details.trustAddress` when set),
     `http://<address>/mjpg/video.mjpg` [X].
   - MJPEG streaming through HA's `async_aiohttp_proxy_web` on the injected
     session (`handle_async_mjpeg_stream`); still image from the stream URL
     when it is a jpg, else `alertImage` (v1), else `/jpg/image.jpg` [X].
2. **image** per Intercom v1 with `lastBellEventImages`: "last visitor",
   from `camimage/{uuidAction}/{timestamp}` for the newest entry of
   `lastBellEvents` (or `lastBellTimestamp`), `image_last_updated` from the
   timestamp (`YYYYMMDDHHMMSS`, Miniserver local time).
3. Credentials from `securedDetails` live only in memory in the entity;
   never in logs, attributes, diagnostics (B.29 redacts the URL) or
   `extra_state_attributes`; the stream URL attribute is not exposed.
4. Unavailable while the client is disconnected or the secured details
   could not be fetched (translated repair-free warning once in the log).
5. No parity records (the fork had no camera or image); no pending file.

## Inputs

### Port from (fork at `d266d8e`)

- `custom_components/loxone/intercom.py:41` `INTERCOM_TYPES`, `:47-73`
  `intercom_device_info`, `intercom_state_uuid` (the entities sit on the
  intercom's device).
- No camera code exists in the fork. Read (do not copy) the approach in
  homebridge-loxone-proxy as summarised in R4 §6.1.
- Fork tests: `tests/test_intercom.py` (fixture shapes for both types).

### Code from earlier WPs

`aioloxone.controls.intercom` (`Intercom`, `IntercomV2`, the
`securedDetails` model and the URL substitution helper, A.10); the
client's encrypted `jdev/sps/io/{uuid}/securedDetails` request (A.6);
B.5's registry, entity and devices.

## Deliverables

- `custom_components/loxone_miniserver/camera.py`: `SCHEMAS`,
  `LoxoneIntercomCamera(LoxoneEntity, Camera)`; `PARALLEL_UPDATES = 0`.
- `custom_components/loxone_miniserver/image.py`: `SCHEMAS`,
  `LoxoneLastBellImage(LoxoneEntity, ImageEntity)`; `PARALLEL_UPDATES = 0`.
- Unique ids `<uuidAction>/camera` and `<uuidAction>/last_bell` in
  `unique_ids.py`.
- `strings/en/camera.json`, `strings/en/image.json` (`last_visitor`),
  `icons/image.json` if needed.
- `aioloxone.testing` support: if the fake has no MJPEG endpoint, add one
  in your test module (an aiohttp handler serving a two-frame
  `multipart/x-mixed-replace`), not in the library.
- `tests/platforms/test_camera.py`, `tests/platforms/test_image.py` + snapshots.

## Semantics and evidence

| Rule | Tag | Source | Helper | Live check |
|---|---|---|---|---|
| `securedDetails` must be requested encrypted; carries `videoInfo.streamUrl/alertImage/user/pass` | D | Structure File v17 Intercom; R4 §2.6 | A.10/A.6 | – |
| `cloudDNS` / `remoteConnect` placeholders in `streamUrl` | D | same | `intercom_stream_url(details, ms_ip, snr, port)` (A.10) | `LC-B.22-1` (volunteer, v1: stream plays, snapshot loads) |
| v1 stream auth: Miniserver basic auth vs `videoInfo.user/pass` | I / X | R4 §6.1 | `intercom_auth(details)` | part of `LC-B.22-1` |
| v2 stream at `http://<address>/mjpg/video.mjpg`; no snapshot endpoint | X | homebridge-loxone-proxy (R4 §6.1) | `intercom_v2_stream_url(address)` | `LC-B.22-2` (volunteer, IntercomV2; also whether JWT permission 0 is needed) |
| `camimage/{uuidAction}/{timestamp}` for bell pictures | D | Structure File v17 `lastBellEvents` | `bell_image_path(uuid, ts)` | `LC-B.22-3` |
| `lastBellEvents` `YYYYMMDDHHMMSS|…`, local time | D (format) / I (time zone) | same | `parse_bell_timestamps` (A.10) | part of `LC-B.22-3` |

## Tests (real `hass` + fake Miniserver)

- v1 overlay control (`tests/fixtures/controls/B.22.json`) with
  `securedDetails` served by the fake: camera created on the intercom's
  device; `cloudDNS` and `remoteConnect` substitution; the MJPEG proxy
  returns the fake's frames through `hass_client` on
  `/api/camera_proxy_stream/<entity_id>`; `camera.async_get_image`
  returns a JPEG.
- v2: camera unavailable until `address` arrives, then streams from it.
- Image: feed `lastBellEvents` → `image_last_updated` changes and the
  image is fetched from `camimage/...`; a reconnect does not refetch an
  unchanged image.
- Credentials never appear in states, attributes, caplog (DEBUG) or the
  diagnostics output of the entry.
- `snapshot_platform` for each platform.
- **Non-vacuity proof:** skip the `cloudDNS` substitution; request
  `securedDetails` unencrypted (the fake rejects it); expose the stream URL
  as an attribute. Each must fail a named test.

## Documentation

`CHANGELOG.md` (intercom camera and last-visitor image); `LIVE-CHECKS.md`
`LC-B.22-1`…`3`; `docs/integration.md` intercom section (what works, what
needs a volunteer to confirm).

## Out of scope

Two-way audio and SIP (`audioInfo`), WebRTC/go2rtc, video settings
commands, IntercomV2 answers (`playTts`, B.17), the doorbell event (B.16),
buttons (B.15), mute switch (B.14), non-intercom cameras.

## Rules

- Do not push, tag, publish, open PRs or issues, or comment on GitHub.
  Never contact the Miniserver or the owner's Home Assistant; never call
  `mcp__loxone__*` tools. Do not contact any real camera.
- Use HA's shared aiohttp session (inject-websession); no new dependency.
- Conventional commits (`feat(camera): …`, `feat(image): …`), ending with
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

README §4.8, plus: the volunteer checklist for `LC-B.22-1`…`3` written so a
non-developer can run it, and which v1 auth variant you implemented.
