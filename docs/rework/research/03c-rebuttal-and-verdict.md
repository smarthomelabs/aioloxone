# 03c - Rebuttal to the Go advocate, and verdict

Date: 2026-10-29. Author: the R3 researcher, answering
[03b-go-advocate.md](03b-go-advocate.md) after re-reading
[03-technology-options.md](03-technology-options.md).

Method:

- I fetched HA core's `dev` branch through the GitHub API (`Dockerfile`, `go2rtc`, `util/package.py`,
  `requirements.py`, `package_constraints.txt`).
- I read `~/github/loxstudio` read-only and ran its tests, with no file changes; `git status` is
  clean afterwards.
- I pulled the titles of the cited upstream issues.
- No devices and no live HA host were contacted.

Sources are [Vn], listed at the end.

---

## 0. Verdict in one paragraph

The advocate is right that R3 scored a straw man. "C: a Go bridge over MQTT" was never the
serious Go option. The real one is R3's own pattern E with a Go server, and
the "managed subprocess from a PyPI wheel" delivery mode is technically sound. I verified it
against HA's install code, and the `/config` noexec worry is moot. The advocate is also right
that I under-weighted reliability and dependency churn.

But three of its load-bearing facts are weaker than presented:

- **The loxstudio Go client is a read-only state streamer.** It has no command path, no
  secured or encrypted commands, no TLS, no token reuse or refresh, and it puts the password
  in the websocket URL. It is verified on one firmware-17 Miniserver with 35 controls.
- **#475 is a Miniserver restart bug, not an HA restart bug.** A daemon does not fix it.
- **Most of the dependency churn disappears in Python.** It goes away if the library depends
  only on what HA itself ships (`aiohttp`, `cryptography`).

With those corrections, plan A still wins on the generic criteria. The Go daemon wins
only if the owner's primary goal is *one Loxone runtime for all his tools*.

**Decision: a hybrid.**

1. Ship Python plan A now, with an explicit session contract shaped like the advocate's API.
2. Make the protocol fixtures a language-neutral conformance corpus shared with loxstudio.
3. Keep a Go `loxwired` as a *later, optional* implementation of that same contract, entered
   only through the kill gate in §6.

---

## 1. What I concede

1. **I scored the wrong Go option.** R3 rated E at 3.75 assuming a Python server delivered
   only as an app, and never scored "E in Go with a managed mode". That was a gap, not a
   judgement.
2. **go2rtc is a real precedent for a Go binary supervised by HA.** HA core's `Dockerfile`
   copies `ghcr.io/alexxit/go2rtc:1.9.15` to `/bin/go2rtc` and runs `go2rtc --version` at
   build time [V1]. `homeassistant/components/go2rtc/__init__.py` finds the binary with
   `shutil.which`. It manages it only when `is_docker_env()`; otherwise it requires a user
   URL ("Go2rtc URL required in non-docker installs"). It talks to the binary over a Unix
   socket with randomly generated basic-auth credentials [V2]. `server.py` starts it with
   `asyncio.create_subprocess_exec` and runs a respawn watchdog [V2].
3. **Server-backed core integrations are normal.** `zwave_js` pins
   `zwave-js-server-python==0.74.0`, and `music_assistant` pins `music-assistant-client==1.6.0`
   (fetched for R3). The matter.js swap showed how a stable websocket API lets the server
   change language without touching the integration (R3 [S15, S16]).
4. **"Managed mode from a wheel" works on supported installs.** I checked it against HA's
   install code:
   - HA's container sets `UV_SYSTEM_PYTHON=true` [V1].
   - `homeassistant/util/package.py` adds `--target <user site>` only when *neither*
     `UV_SYSTEM_PYTHON` nor `UV_PYTHON` is set and HA is not in a venv. `pip_kwargs()` passes
     no target at all [V3].
   - So on HA OS and Container, custom-integration requirements land in the image's system
     site-packages, not under `/config`. **The `/config` noexec question is moot for
     supported installs.** A binary inside a wheel never touches `/config`.
   - The `ruff`-style wheel layout exists for both architectures HA OS still supports:
     `ruff-0.17.3-py3-none-musllinux_1_2_{aarch64,x86_64}.whl` is on PyPI [V4], and HA's
     image is Alpine/musl.
   - armv7 is irrelevant, since HA dropped 32-bit in 2025.12 (R3 [S21]).
   - Remaining unverified point: the exec bit on the unpacked binary under `uv pip install`.
     ruff installs and runs this way, so I expect it to work; it still needs a week-1 test on
     a real HA OS box.
5. **Reliability deserved more than 10 %.** R5 ranks "connection never silently dies" and
   "correct state" as needs #1 and #2. I accept moving weight to reliability (§5).
6. **The dependency-churn evidence is real.** The cited issues include `websockets` pins
   (#334 "requires websockets==11.0", #371 "support websockets >=14.0", #521 "Websockets
   version issue") and #378 (46 comments), a connection-drop wave after a library change.
   Pycryptodome imports also blocked the event loop (#328, #329) [V5]. The owner's own
   `loxone-mcp` pins `websockets>=17.0.1` while the fork pins `websockets>=14,<16` and HA
   pins `websockets>=15.0.1` [V6]. Those three cannot share one environment today.
7. **The owner runs four protocol stacks.** Confirmed:
   - the fork (Python, about 4,000 lines);
   - `loxone-mcp` (Python, 2,735 lines);
   - `loxstudio` (Go);
   - `loxone-mac` (Swift, 2,326 lines).

   Unifying them is a legitimate owner goal that R3's generic matrix could not see.
8. **The advocate's own rejections are correct.** In-process Go (c-shared, gopy, WASI) is a
   bad idea, and MQTT and Matter stay off the HA path.

---

## 2. What I rebut

### 2.1 The loxstudio Go client is less of a head start than claimed

I read `core/lox/{ws,token,structure,uuid,testutil}` and ran the tests [V7].

**What holds:**

- `go test -count=1` passes for ws, token, structure and uuid, and `-race` passes for ws.
- Coverage: ws 77.6 %, token 68.5 %, structure 84.0 %.
- The token handshake (keyexchange, getkey2, gettoken with permission 4) is live-verified on
  firmware 17.0.3.31 (`docs/protocol-verified.md`).
- Value, text, daytimer and weather tables are parsed with fixtures.
- Keepalive (2 minutes), reconnect with backoff and resync, and an in-process fake
  Miniserver all exist.
- This is careful, honest code.

**What the HA path needs and the client does not have:**

| Needed by the HA integration | loxstudio `core/lox` | Fork `pyloxone_api` |
|---|---|---|
| Sending control commands (`jdev/sps/io/<uuid>/<cmd>`) and correlating replies | **absent.** `Client` exposes `Start`, `Stop` and `Store` only; there is no command API | present, live-checked |
| Secured commands (visu password hash, `jdev/sps/ios/...`) | **absent** | present |
| Encrypted commands for Gen 1 and for non-TLS links | only `fenc` inside the handshake | present |
| TLS / `wss://` and CloudDNS / Remote Connect | **absent.** `URLFor` always builds `ws://host:443/...` ("no TLS anywhere" on that device) | present (per R3/R4) |
| Credentials | **password in the websocket URL query** (`?user=..&password=..`), redacted in logs | token-based; credentials in the config entry |
| Token reuse or refresh (`authwithtoken`, `refreshjwt`) | **absent.** The token expiry triggers a *full* new handshake ("planned reconnect") | present |
| Structure file | over HTTP basic auth, not the websocket | websocket |
| Breadth of verification | **one Miniserver** (fw 17.0.3.31, 35 controls, 230 value / 173 text states) | 1,283 tests, live checks #1-#33 on the owner's house (larger, with 20 LightControllerV2 controllers per fork notes) |
| Fuzzing | none yet (`func Fuzz` does not appear) | hypothesis-capable, not yet used |

So the "verified 4.3k lines" is roughly 2.9k lines of non-test code. It covers *auth and
state ingestion*, which is about half of what the HA path needs. The missing half (commands,
secured commands, TLS, token lifecycle, multi-firmware breadth) is exactly where the fork
spent its live-check effort.

The advocate's phase-1 estimate ("2-2.5 weeks, same as Python") is therefore optimistic. I
would add **1-2 weeks** for the command path, TLS and token lifecycle, plus their live
re-verification. That puts G at roughly **+2.5 to +4.5 weeks** over plan A, not +1.5.

### 2.2 Restart survival does not fix the bugs it is credited with

- **#475 is about the Miniserver, not HA.** Its title is "entities briefly change to `on`
  after **Miniserver** restart although real state is `off`" [V5]. When the Miniserver
  restarts, a Go daemon loses its session exactly like an in-process library. The cure is
  "unknown until the first confirmed value after resync", which is language-independent. The
  fork already applies it to binary sensors (WP-7.3); plan A applies it everywhere.
- **#487** ("Miniserver becomes unreachable on HA reboot; only recovers on power cycle") is
  only *consistent with* slot leakage, as the advocate itself says. On an HA reboot the
  process dies and the kernel closes its sockets. A Miniserver that stays unreachable until
  a power cycle points at the Miniserver side.
  - The Python-side mitigations are the same ones a daemon needs: a clean close on unload,
    token reuse instead of new tokens per start, and a bounded reconnect.
- **Managed mode loses restart survival anyway.** It is the advocate's default mode, chosen
  for Container parity, and the advocate concedes that in it "the session restarts with HA".
  Restart survival needs app or standalone mode, which brings back the install cost R3 gave E.
- **What remains real:** crash isolation (a panic in the daemon cannot raise "Task exception
  was never retrieved" in HA's loop) and a daemon-side confirmed-state snapshot. These are
  worth something, but #256 and #397 were unhandled task exceptions, which is code quality.
  HA's test harness flags lingering tasks and blocking calls when the real `hass` fixture is
  used.

### 2.3 "About 10 of 13 issues are in the protocol layer" is right about location, wrong about the cure

I sorted the cited titles [V5] by *what would have prevented them*:

| Group | Issues | Prevented by Go daemon? | Prevented in Python plan A by |
|---|---|---|---|
| Third-party dependency pins and changes | #334, #371, #521, #378 | yes | **depending only on HA-shipped `aiohttp` (websocket client) and `cryptography` (RSA, AES-CBC).** HA pins `aiohttp==3.14.5` and `cryptography==50.0.2` in core [V6], so there is nothing left to conflict with |
| Blocking I/O in the event loop | #277, #288, #302, #328, #329 | yes | `cryptography` imports cleanly, the import happens at module load, and HA's blocking-call detector runs in tests |
| Unhandled task exceptions | #256, #397 | mostly (crash isolation) | a structured supervisor task, plus HA's lingering-task checks in tests |
| Python version | #483, #484 | partly | CI on the next CPython before HA moves |
| HA API changes | #154, #307, #420 | no | no (equal for both) |

So Go *does* remove a class of failure by construction, and I credit that in the scores.
Plan A can remove most of the same class by design choice:

- **zero third-party runtime dependencies**, which neither R3 nor the 03b scoring assumed
  for A;
- tests with the real `hass`.

This narrows the reliability gap; it does not close it.

### 2.4 Smaller points

- **The core path is harder with G than 03b suggests.** Core would accept a thin
  `loxone` integration against an *app-delivered* server (the `zwave_js` model). The
  "managed binary from a PyPI wheel" mode has no core precedent that I found. go2rtc is baked
  into the image, not pulled in by a requirement. I would expect review to refuse it; this is
  inference. Under a core goal, G collapses back to "app or URL only", which is R3's E with
  its 3/5 install score.
- **"One implementation instead of four" needs to be precise:**
  - loxstudio needs FTP, LoxCC and config-push code that a runtime daemon will never own, so
    it keeps a Go package whatever HA does.
  - The macOS app talking to a daemon means a Mac user must run, or reach, that daemon.
  - The cheap unification is Python + Python: publishing plan A's library lets `loxone-mcp`
    drop its private stack. That collapses two of four stacks with no new runtime.
- **Security.** G adds a listening socket and a binary supply chain. go2rtc's model (Unix
  socket plus random credentials) is the right template and better than loopback TCP plus a
  bearer token [V2]. The loxstudio "password in the URL" pattern must not cross into a daemon.

---

## 3. Re-scored matrix

Scores are 1 to 5. **G** is the Go daemon with managed, app and standalone modes and a thin
Python integration. **A** is the Python library plus integration; I score it as amended here,
with zero third-party runtime dependencies and the session contract.

| Criterion | A | G | Notes |
|---|---:|---:|---|
| HA feature fidelity | 5 | 5 | equal |
| Install, OS and Container | 5 | 4 | concede 4 for G (managed mode verified, exec bit still to test) |
| Maintenance (1-2 people) | 4 | 3 | two runtimes, schema versioning, a wheel per architecture |
| Testability | 5 | 5 | equal; G has `-race` and fuzz, A has the `hass` fixture on both |
| Latency and reliability | 4 | 5 | concede crash and dependency isolation; #475 not affected |
| Security | 4 | 3 | extra socket and binary supply chain |
| Reach and precedent | 3 | 5 | G serves MCP, macOS and non-HA consumers |
| Migration cost | 5 | 5 | equal (IDs from Loxone UUIDs in Python) |
| **New: delivery risk / time to parity** | 5 | 2 | Go client lacks commands, TLS and token lifecycle (§2.1); +2.5 to +4.5 weeks |

**Weight sets:**

| Weights (fid / inst / maint / test / rel / sec / reach / mig / delivery) | A | G | Leader |
|---|---:|---:|---|
| R3 original (25/15/15/10/10/5/10/10/0) | 450 | 445 | A, marginally |
| 03b proposal (20/15/15/10/15/5/10/10/0) | 445 | 445 | tie |
| **Accepted: reliability up, delivery risk added** (20/15/10/10/15/5/10/5/10) | **450** | **425** | **A** |
| Owner goal "one runtime for all my tools" (15/10/10/10/15/5/25/5/5) | 420 | 445 | **G** |
| Owner goal "upstream + HA core" (G scored as app-only: install 3; reach 10, plus an upstream-fit criterion at 10 where A=5, G=2) | clear A | | **A** |

**My accepted weights:**

- I raise reliability to 15, conceding the point.
- I add "delivery risk" at 10. It is the criterion the 03b matrix omitted, and the one where
  the loxstudio facts actually bite.
- I lower migration (non-discriminating) and maintenance.

With these weights, A leads 450 against 425. Without the delivery-risk criterion, the two
are within 5 points either way, so the advocate's "statistical tie" is fair on the *generic*
criteria.

---

## 4. Recommendation, conditioned on the owner's goal

| If the owner's primary goal is... | Choose | Why |
|---|---|---|
| The best HA integration soon, collaboration with JoDehli, a possible HA core path | **Python plan A (amended)** | Lowest delivery risk, one runtime, core-compatible library, Python contributor pool |
| One Loxone runtime under HA, MCP, macOS and future non-HA consumers | **G, API-first, behind the §6 gate** | Only G can serve all of them as a service; accept +2.5 to +4.5 weeks and two runtimes |
| Not decided yet (my default) | **Hybrid H1 below** | Keeps G open at near-zero cost and decides with data, not advocacy |

### Hybrid H1 (recommended default)

1. **A session contract first.** Before any code, write the contract the integration
   consumes, in Loxone terms:
   - `snapshot()` returning typed controls plus `{uuid: value, ts, confirmed}`;
   - an event stream (`state`, `structure_changed`, `auth_required`, `connection`);
   - `command(uuid, action, args, verify)`.

   This is the 03b API sketch as a Python `Protocol`, with a JSON-schema mirror. The
   integration depends only on the contract.
2. **Implement it in-process in Python** (plan A's library):
   - zero third-party runtime dependencies (`aiohttp` websocket client, `cryptography` for
     RSA/AES);
   - "unknown until confirmed" everywhere;
   - a clean close and token reuse on unload;
   - structured supervision.

   Publish it to PyPI. `loxone-mcp` migrates to it, which takes the owner from four stacks
   to three.
3. **A language-neutral conformance corpus.** Recorded frames, expected decoded events and
   command encodings as JSON fixtures in a small shared repository. The Python library and
   loxstudio's Go `core/lox` both run it in CI. The semantics then converge across languages
   without a runtime dependency. This also captures the 03b testability win: a shared fake
   Miniserver, replay-driven.
4. **A Go daemon only through the gate.** If and when the owner wants the shared runtime, a
   Go `loxwired` implements the *same* contract over websocket, plus a ~800-line
   `aioloxwire` adapter. The integration then switches transport with no entity changes. The
   matter.js episode is the proof that this ordering works (R3 [S15, S16]).

The marginal cost of H1 over plain A is about **2-3 days**: the contract document plus the
corpus format.

---

## 5. Kill-gate criteria if Go is chosen

The gate lasts three weeks from the start of G. **Every item is pass or fail.** Failing any
item marked ★ reverts to H1's in-process Python implementation behind the same contract;
about one week is lost.

1. ★ **Command path parity on a live Miniserver** (with the owner's consent):
   - plain, encrypted and secured commands;
   - reply correlation;
   - read-back verification;
   - for Dimmer, Jalousie, LightControllerV2 mood, IRC preset and a secured Gate or Alarm.
2. ★ **No credentials in URLs.** Token login, `authwithtoken` reuse across daemon restarts,
   and `refreshjwt` before expiry. TLS (`wss`) where the Miniserver offers it; documented
   plain `ws` only on a LAN Gen 1 or without certificate.
3. ★ **Managed mode installs and runs** through HA's real `uv pip install` path:
   - on HA OS aarch64, HA OS amd64 and the Container image;
   - the binary executes (exec bit), the go2rtc-style watchdog respawns it after `kill -9`;
   - a Unix socket with random credentials, not a TCP port.
4. ★ **Entity parity:** `entity_names.json` and the unique IDs are reproduced exactly for the
   owner's house from recorded frames.
5. **Restart soak in app mode:** 20 HA restarts and 5 Miniserver restarts.
   - no 4008/901 errors and no growth in event slots;
   - no entity shows a non-confirmed value after either kind of restart (the #475 case).
6. **Footprint:** daemon RSS ≤ 30 MB and idle CPU < 1 % on an aarch64 HA box with the owner's
   structure.
7. **Contract frozen:** schema v1 with JSON Schema; contract tests pass from both the Go
   server and the Python client; `minSchema`/`maxSchema` negotiation and the
   "server too old/new" repair work.
8. ★ **Schedule:** cumulative burn ≤ plan A + 1.5 weeks at the gate. Beyond that, the
   +2.5 to +4.5 week forecast in §2.1 is confirmed and the gate fails.
9. **Upstream:** JoDehli's position on a Go server dependency is known. A "no" does not fail
   the gate, but it changes the "upstream" scenario in §3 to "fork stays separate".

---

## Sources

- [V1] home-assistant/core `dev`, `Dockerfile` (lines 18-35: `UV_SYSTEM_PYTHON=true`; the
  go2rtc 1.9.15 `COPY` to `/bin/go2rtc`; `go2rtc --version`), fetched 2026-10-29:
  https://github.com/home-assistant/core/blob/dev/Dockerfile
- [V2] home-assistant/core `dev`, `homeassistant/components/go2rtc/__init__.py`
  (`is_docker_env`, `shutil.which("go2rtc")`, "Go2rtc URL required in non-docker installs",
  `token_hex` credentials, `UnixConnector`) and `server.py` (`create_subprocess_exec`,
  "Go2rtc respawn" watchdog): https://github.com/home-assistant/core/tree/dev/homeassistant/components/go2rtc
- [V3] home-assistant/core `dev`, `homeassistant/util/package.py` (`install_package`,
  `_UV_ENV_PYTHON_VARS = ("UV_SYSTEM_PYTHON", "UV_PYTHON")`, the `--target` logic) and
  `homeassistant/requirements.py` (`pip_kwargs`: constraints and timeout only):
  https://github.com/home-assistant/core/blob/dev/homeassistant/util/package.py
- [V4] PyPI JSON for `ruff` 0.17.3 (wheel list, including `py3-none-musllinux_1_2_aarch64`
  and `_x86_64`): https://pypi.org/pypi/ruff/json
- [V5] JoDehli/PyLoxone issue titles and comment counts (#154, #256, #277, #288, #302, #307,
  #328, #329, #334, #371, #378, #397, #420, #475, #483, #484, #487, #521, #532), via the GitHub
  API on 2026-10-29: https://github.com/JoDehli/PyLoxone/issues
- [V6] home-assistant/core `dev`, `homeassistant/package_constraints.txt`
  (`aiohttp==3.14.5`, `cryptography==50.0.2`, `websockets>=15.0.1`, `pycryptodome>=3.6.6`)
  and `pyproject.toml`. Local: `~/github/loxone-mcp/pyproject.toml` (`websockets>=17.0.1`,
  `cryptography>=50.0.0`); fork `manifest.json` (`websockets>=14,<16`, `pycryptodome>=3.20`).
- [V7] Local, read-only: `~/github/loxstudio` (HEAD `c0d33b2`, 2026-09-20; `core/lox` since
  2026-08-25):
  - `core/lox/ws/{client.go,gorilla.go,framing.go,state.go}`;
  - `core/lox/token/token.go`;
  - `core/lox/httpapi/httpapi.go` (structure over HTTP);
  - `docs/protocol-verified.md` (fw 17.0.3.31, port 443 plain HTTP, 35 controls, 230/173
    initial states);
  - `go test -count=1` (ws, token, structure, uuid) all `ok`; `-race` ws `ok`; `-cover` ws
    77.6 %, token 68.5 %, structure 84.0 %;
  - no `func Fuzz`;
  - `git status` clean afterwards.
- [V8] The advocate's report and R3: [03b-go-advocate.md](03b-go-advocate.md),
  [03-technology-options.md](03-technology-options.md) (sources S15-S21 there for matter.js,
  the HA install-type deprecation and analytics).
