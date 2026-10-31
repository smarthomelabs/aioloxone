# 03b - The case for Go: a counter-report to R3

Date: 2026-10-29. Written as the **advocate for Go** in a deliberate challenge to
[R3](03-technology-options.md), which recommends "A: native Python integration plus a PyPI
library" (4.50/5) and scores an external bridge in another language at 2.85/5. My job is the
strongest *honest* case for Go: evidence, a concrete architecture, and the places where Go
does not win. Read-only on the repository except this file. No Loxone devices or the live HA
host were contacted. Local evidence was gathered by reading the owner's other repositories
and by cross-compiling and testing one of them in a scratch directory. Sources are [Gn] at
the end. Where a statement is my inference, the text says so.

---

## 0. Summary

1. **R3 scored the wrong Go option.** The 2.85 belongs to "C: a Go/Rust/TS bridge that speaks
   MQTT Discovery". Nobody serious would ship that to HA users, for the reasons R3 gives. The
   real Go option is R3's **E** pattern (a server with a versioned websocket API plus a thin
   Python integration). Z-Wave JS, Matter and Music Assistant all use it in HA core, and so
   does **go2rtc, a Go binary that HA bundles into its own container image** [G1-G4]. R3
   scored E at 3.75 while assuming a Python server. With Go, a "managed subprocess" mode
   copied from HA's own go2rtc integration, and the owner's existing Go code, it scores
   **4.45**. That is a statistical tie with A (4.50). Under a weighting that matches R5's
   evidence (reliability is need #1), it is an exact tie.
2. **R3 missed the biggest fact: the owner already has a verified Go Loxone client.**
   `~/github/loxstudio/core/lox/{ws,token,structure,uuid,testutil}` is about 4,300 lines of
   Go: token handshake (verified on firmware 17), binary framing, event tables, keepalive,
   reconnect-with-resync, a typed structure model and an in-process fake Miniserver. Its
   33 test functions pass. A static `linux/amd64` binary that uses it cross-compiles in 3.9 s
   to 7.9 MB [G5]. R3's library table lists only `XciD/loxone-ws` (8 stars, last push
   2022-06) for Go, so its claim that "no mature library exists in another language" is
   true of the public registries, but not of this owner's own work.
3. **The owner maintains four Loxone protocol stacks today:**
   - the fork's `pyloxone_api` (Python, 3,967 lines);
   - `loxone-mcp` (Python, 2,735 lines, its own separate implementation);
   - `loxstudio` (Go);
   - `loxone-mac` (Swift).

   A Go daemon with a local API, plus a Go module shared with loxstudio, collapses them to
   **one** protocol implementation. That one gets the fake Miniserver, fuzzing and the live
   checks. Of all the options, only a Go daemon can be linked *as a library* by loxstudio and
   reached *as a service* by HA, MCP clients and the macOS app.
4. **Go wins measurably in four places:**
   - **Isolation from HA's dependency churn.** About 10 of the 13 compatibility issues
     sampled from R5 sit in the in-process protocol layer or its dependencies:
     `websockets` pins, `pycryptodome` blocking imports and Python 3.14.
   - **A session that survives HA restarts and reloads.** This removes the startup window
     behind the "phantom on" bug and the leaked event slots.
   - **Fuzzable, race-checked binary parsing.**
   - **One static binary for every non-HA consumer.**
5. **Go loses or ties in these places:**
   - two runtimes and a versioned API to own;
   - a smaller contributor pool in the HA world;
   - less natural collaboration with JoDehli (Python);
   - about 1.5 extra weeks of effort (up to 3 in the risk band);
   - Go has no mature Matter stack;
   - an in-process Go extension (gopy, c-shared or WASM) is a bad idea, and I reject it
     (§2.2).
6. **Recommendation:** "G" (§3): a Go daemon `loxwired` with a versioned websocket API, three
   deployment modes (managed subprocess, HA app, standalone container or binary) and a thin
   Python integration `loxwire`. Do it **API-first, with a 3-week kill gate** (§5). If the
   gate fails, the same API and the Python integration fall back to plan A with little lost.

---

## 1. Where R3 is right, so we don't argue about it

- **The semantic mapping is the hard part.** The HA-side code is about 13,400 lines against
  about 4,000 for protocol. Go does not make `LightControllerV2` moods easier to understand.
- **MQTT Discovery and Matter lose fidelity** (no `media_player`, translations, repairs or
  custom actions) and change every `unique_id`. Z-Wave JS UI's own documentation tells HA
  users *not* to use its MQTT discovery and to use the websocket integration instead [G6].
  Go does not change this, so C and D stay rejected as the HA path.
- **An in-process native extension is unattractive** for a custom integration (wheels per
  platform and per Python ABI). I go further than R3 in §2.2.

The disagreement is narrower and more important. R3 dismisses E with three "does it fit
Loxone?" questions (hardware ownership, implementation quality, heavy workloads). Those are
the reasons HA chose E for Z-Wave and Matter. They are not the only reasons a project might
choose it. R5's #1 need (a connection that never silently dies), #3 need (upgrades that do
not break) and the owner's multi-consumer reality are three more reasons. R3 never weighed
them.

---

## 2. Architecture candidates

### 2.1 (a) Go daemon plus thin Python integration: the HA-endorsed pattern

**Precedent in HA core, checked against the `dev` branch on 2026-10-29 [G2, G3]:**

| Integration | Server | Language | Thin client on PyPI | How it ships |
|---|---|---|---|---|
| `zwave_js` | zwave-js-server | TypeScript/Node | `zwave-js-server-python==0.74.0` | app, or container; `hassio` and zeroconf discovery |
| `matter` | matterjs-server (Python server archived 2026-06) | TypeScript | `matter-python-client==1.5.5` | app ("only supported option") |
| `music_assistant` | MA server | Python | `music-assistant-client==1.6.0` | app, or Docker host-network |
| **`go2rtc`** | **go2rtc** | **Go** | `go2rtc-client==0.4.0` (home-assistant-libs) | **binary copied into HA's own Docker image** (`COPY --from=ghcr.io/alexxit/go2rtc:1.9.15 … /bin/go2rtc`). HA spawns it with `asyncio.create_subprocess_exec` and a respawn watchdog on port 11984. A user can point it at an external go2rtc instead |

The HA organisation also maintains Go itself: `home-assistant/cli` (the `ha` command) and
`home-assistant/os-agent` are Go [G7]. "HA is Python" is true of the integration layer, not of
the HA platform.

**What the integration and the daemon each own:**

| Concern | Daemon `loxwired` (Go) | Integration `loxwire` (Python) |
|---|---|---|
| Websocket, TLS, CloudDNS/Remote Connect, token/JWT, RSA/AES, keepalive, close codes, secured FIFO | yes | no |
| Structure parsing, typed control model, the live-verified semantics (moods, units, meter classes, time bases, locks) | yes, as typed **Loxone** concepts | no |
| Last confirmed value plus timestamp per state, "unknown until confirmed" | yes (survives HA restarts) | mirrors it |
| Read-back verification of writes (R4: `Code 200` proves nothing) | yes | surfaces errors |
| Statistics, weather tables, Audioserver ws :7091, intercom MJPEG proxy | yes, one session per Miniserver | entities |
| Entity descriptions, platforms, `unique_id`, device registry, areas | no | yes |
| Config, options, reauth and reconfigure flows, repairs, diagnostics, translations, services, takeover | no | yes |

The daemon exposes **Loxone-shaped** types, never HA-shaped ones. That is the `zwave_js`
discipline (the discovery schemas live in Python [R3 §E]). It keeps HA semantics in the
`hass` test fixture, where the fork learned they belong.

**API sketch** (modelled on zwave-js-server's schema negotiation [G8]):

```
→ {"type":"version","server":"1.0.0","minSchema":1,"maxSchema":3}
← {"cmd":"set_api_schema","schema":3}
← {"cmd":"miniserver.attach","id":"504F94xxxxxx","host":…,"token":…|"credentials":…}
→ {"type":"result","snapshot":{controls:[…typed…], states:{uuid:{v,ts,confirmed}}, conn:{…}}}
→ {"type":"event","event":"state","uuid":…,"v":…,"ts":…}
→ {"type":"event","event":"structure_changed","lastModified":…}
→ {"type":"event","event":"auth_required","reason":"token_invalid"}   # HA starts reauth
← {"cmd":"control.command","uuid":…,"action":"setBrightness","args":[40],"verify":true}
```

Credentials stay in HA's config entry, as R3 requires. The integration hands them over on
`attach`. The daemon persists only the JWT (as the fork already does) and asks for reauth
through `auth_required`. It never needs the password at rest.

### 2.2 (b) Go compiled into the Python process: rejected, with evidence

- **gopy / `-buildmode=c-shared` via ctypes or cffi.**
  - The c-shared runtime assumes it is the only Go runtime in the process. A second Go
    library breaks signal handling: the last runtime loaded swallows `SIGURG`, so GC
    preemption hangs. The process also cannot `fork()` and keep using Go code [G9].
  - Inside HA, any other custom integration doing the same would be a latent crash.
  - On top of that you need wheels for musllinux and manylinux, aarch64 and amd64, for every
    CPython ABI HA moves to (3.13 → 3.14).
  - **Rejected.**
- **WASM (Go `wasip1`) under `wasmtime-py`.**
  - Feasible on paper: wasmtime 50.0.1 ships `py3-none-musllinux_1_2_{aarch64,x86_64}` wheels
    [G10], so no ABI matrix.
  - But WASI preview 1 has no sockets. You would get a sans-I/O parser in Go and still do all
    the I/O, reconnect and asyncio work in Python. That keeps every cost of Python and adds a
    roughly 20 MB runtime.
  - **Rejected.** It buys none of the isolation that is the point of Go.

A useful corollary: **a static Go binary can still be delivered through pip** with no ABI
coupling. `ruff` and `uv` do exactly this: `py3-none-<platform>` wheels carrying a
native executable. This matters for §3 (managed mode).

### 2.3 (c) MQTT Discovery and other consumers alongside

The daemon can *optionally* publish HA Discovery or plain topics with `paho.golang` (Eclipse,
451 stars, pushed 2026-10-28) [G11], for Node-RED, ioBroker or a second HA. It is **not** the
HA path (§1). It is a cheap add-on once the typed model exists, and the same is true in
Python.

---

## 3. The proposed architecture "G"

```
 Miniserver(s) ─┐  Audioserver :7091 ─┐  Intercom MJPEG ─┐
                ▼                     ▼                  ▼
 ┌──────────────────────── loxwired (Go, static, CGO_ENABLED=0) ───────────────────────┐
 │ module github.com/<org>/loxone-go  (shared with loxstudio, imported as a library)   │
 │   proto: framing, event tables, crypto, token FSM (sans-I/O, fuzzed)               │
 │   client: one goroutine tree per Miniserver; supervisor/backoff; keepalive          │
 │   model: typed controls (go generate from a control-type spec), semantics helpers   │
 │   store: last-confirmed state + ts, persisted JWT, structure cache                  │
 │ api/ws  versioned JSON schema (loopback / Supervisor network, bearer token)         │
 │ api/mcp (optional, official modelcontextprotocol/go-sdk v1.8.0)                     │
 │ api/mqtt (optional), mjpeg proxy, `loxwired fake --replay frames/` for any CI      │
 └───────────────▲───────────────────────────────▲───────────────────────▲────────────┘
                 │ ws (aioloxwire, ~800 LOC)     │ ws/HTTP               │ MCP
        loxwire HA integration          loxone-mac (Swift)       Claude/agents
        (domain, unique_ids, flows,     loxstudio links the
         repairs, translations)         Go module directly
```

**Three deployment modes. All use the same binary and the same API:**

1. **Managed (default, every install type, the go2rtc model).**
   - The integration depends on a PyPI package `loxwired-bin` whose platform wheels carry the
     static binary (the `ruff`/`uv` pattern).
   - On setup it spawns the binary on `127.0.0.1:<random>` with a random bearer token, and runs
     a respawn watchdog copied from `homeassistant/components/go2rtc/server.py` [G2].
   - The binary lives in site-packages, not in `/config`. That avoids any `noexec` question
     about `/config` (unverified, so it must be tested in week 1).
   - Container and Core users get exactly R3-A's install experience: one Marketplace/HACS
     click.
   - What you lose in this mode: the session restarts with HA. What you keep: crash and
     dependency isolation, and a non-blocking event loop.
2. **HA app (opt-in on HA OS).**
   - The same binary in a roughly 10 MB image for `aarch64` and `amd64`. These are the only
     architectures HA still supports since 2025.12 [G12].
   - It announces itself through Supervisor discovery. The `service` field is a free string in
     `supervisor/discovery/validate.py` [G13], so a custom app can trigger a
     "Discovered: Loxwire" card.
   - The session **survives HA restarts, integration reloads and HA updates.**
3. **Standalone.**
   - Docker, systemd or launchd binary on a NAS, Pi or Mac, for Container users who want
     restart survival, and for non-HA consumers.
   - The integration takes a URL, exactly as `music_assistant` and `zwave_js` do.

**Migration keeps IDs, by construction.** The daemon passes through Loxone's own UUIDs and
state keys untouched. `unique_id` is still computed in Python from those UUIDs, so the
`entity_names.json` oracle and the R6 takeover (`async_update_entity_platform`) are identical
to plan A. Choosing Go changes nothing in R6.

---

## 4. Where Go wins, with evidence

### 4.1 Reliability: R5's #1 need, and R3 weighted it at only 10 %

- **The protocol layer sharing HA's Python environment is a measured source of breakage.** R5
  lists 35 HA-compatibility issues. I pulled the titles of the 13 it cites [G14]:
  - #329 and #328: blocking imports of `Crypto.PublicKey.RSA` inside the event loop;
  - #277, #288 and #302: blocking calls;
  - #334, #371 and #521: `websockets` version pins;
  - #483 and #484: Python 3.14.

  **About 10 of 13** (by title; the Python 3.14 pair may touch both layers) sit in the protocol layer or its dependencies, not in the HA entity
  API. Only #154 (`TEMP_CELSIUS`) and #307 (`async_forward_entry_setup`) are clearly HA API
  changes, and #420 is unclear. A static Go binary pins its own crypto and websocket stack,
  and HA's Python upgrades cannot touch it. Plan A must instead keep `aioloxone`'s
  dependencies compatible with whatever HA pins. R5 counts 60 regression titles (17 %) and
  says half the user base updates within three weeks.
- **The worst connection bug was a library change in the shared environment.** #378 (46
  comments) was caused by a `websockets` update. #397 (57 comments) and #256 (31) were
  unhandled task exceptions in the event loop. In Go, an unhandled error in one Miniserver's
  goroutine tree is contained by the supervisor. In HA, it is "Task exception was never
  retrieved" next to every other integration.
- **The session survives HA restarts and reloads (app and standalone modes).**
  - HA restarts at least monthly for updates, plus on every reload.
  - R5 need #2 cites #475: entities flash `on` after a restart and switch an irrigation valve.
    #42 is values dropping to 0 when HA restarts.
  - With the daemon, the integration starts from a snapshot of *confirmed* values with
    timestamps. There is no window in which it has to guess.
  - #487, "Miniserver unreachable on HA reboot; only recovers on power cycle", is consistent
    with leaked sessions. This is my inference; the thread does not prove it. The Miniserver
    has only **31 event slots** and refuses more with 4008/901 (R4 §2.1). One long-lived
    daemon session cannot leak slots across HA reloads.
- **Honest caveat.** In managed mode the session still restarts with HA, so this benefit needs
  the app or standalone mode. R3 is also right that much of the historic flakiness was library
  quality. A well-written Python library fixes much of it. Go raises the floor; it does not
  replace good code.

### 4.2 Testability: equal at the HA layer, better at the wire

- **Native fuzzing.** `go test -fuzz` on the binary frame and event-table parsers.
  `hypothesis` can do similar work in Python, but Go's fuzzer is in the toolchain and keeps a
  corpus.
- **`-race`.** The race detector covers the reconnect, keepalive and secured-FIFO interleavings
  that produced #532 ("keepalive response swallows the next value-states message").
- **A shipped fake Miniserver.**
  - loxstudio already has one (`core/lox/testutil/fake.go`).
  - As `loxwired fake --replay frames/` it becomes a binary that **every** consumer's CI can
    run: pytest with the real `hass` fixture (the lesson in the owner's memory notes), the
    Swift app, the MCP server.
  - The same recorded frames serve as the conformance suite for all of them.
- **A contract test at the API boundary.** The schema (JSON Schema/AsyncAPI) is tested from
  both sides. HA-side testing stays exactly as in plan A: real `hass`, real service calls,
  snapshots.

### 4.3 Reach and reuse: where the owner actually lives

- **One implementation instead of four** (Python fork, Python MCP, Go loxstudio, Swift mac
  app). Each live-verified fix (the URL-encoded `fenc` ciphertext gotcha on firmware 17,
  documented in loxstudio's `token.go`; the time-base table in R4 §2.13) is made once.
- **The MCP server comes almost free.**
  - The official Go MCP SDK (v1.8.0, 2026-09, 5.3k stars [G15]) can sit inside the daemon on
    the same session, without using a second event slot.
  - R5 §4.2 shows the demand: mcp-loxone (37 stars), lox-cli (53) and lox (30).
- **The macOS app talks to a local API** instead of carrying the protocol in Swift.
- **loxstudio links the module.** This is the only option where the HA work and the desktop
  editor share code at compile time.
- **Non-HA ecosystems.** One binary for Homey, openHAB, Node-RED (websocket or MQTT), Synology
  and Windows. `GOOS`/`GOARCH` cross-compilation needs no toolchain matrix.
- **Matter: honest status.**
  - The pure-Go stacks are `go-fabric` (a port of matter.js, 2 stars, very new) and
    `backkem/matter` ("ALPHA") [G16].
  - A Go Matter bridge is **not** ready in 2026. If wanted, a matter.js sidecar would talk to
    the daemon's API. That is still better than a second Loxone client in TypeScript.

### 4.4 Distribution and footprint

- **One static binary.**
  - `CGO_ENABLED=0` binaries run unchanged on HA's Alpine (musl) image, Debian, macOS and
    Windows.
  - loxstudio's `cmd/loxprobe` built for `linux/arm64` (7.3 MB) and `linux/amd64` (7.9 MB,
    "statically linked") in under 4 s [G5].
- **Honest notes on the build:**
  - The `linux/arm` (armv7) build **failed**: an untyped constant overflows 32-bit `int` in
    loxstudio's `core/lox/config/loxcc.go:43`. This is irrelevant to HA, which dropped 32-bit
    in 2025.12 [G12], but it shows that "cross-compiles everywhere" still needs CI.
  - Memory: I estimate a daemon of this kind in the low tens of MB RSS. I have not measured
    it, and on HA's 2-8 GB aarch64 boxes it is not a deciding factor.

### 4.5 Long-term maintainability

- **The Go 1 compatibility promise.** Code from 2012 still builds. Compare R2 §2.11's HA
  deprecation calendar plus Python-version churn.
- **The HA-facing churn does not go away:** platforms, `native_*` climate and device-registry
  changes still hit the thin integration. It shrinks to the part that is HA's business anyway.
- **Owner fit.** The owner already writes Go in production-like quality: loxstudio has about
  30,000 lines with tests and PII guards.

---

## 5. Costs I must own

| Cost | Size | Mitigation |
|---|---|---|
| **Two runtimes and two release trains** | real; about 15-20 % more release work | Managed mode pins the exact binary version through `loxwired-bin==X.Y.Z` in `manifest.json`, so coupling is exact for most users. App and standalone users get a schema range and a **repair** "server too old/new", like `zwave_js` (whose real-world cost shows in core #121365 "Z-Wave JS Server version is incompatible" [G8]). goreleaser builds binaries, the app image and wheels from one tag |
| **API versioning** | permanent design discipline | Copy zwave-js-server's `minSchema`/`maxSchema` plus `set_api_schema` [G8]. Additive changes bump the schema; breaking ones keep the old schema for one cycle |
| **Container users without apps** | 17.7 % of HA installs (R3 §1.2) | Managed mode gives them the same one-click install as plan A. Standalone mode is optional, not required. This is the main reason G beats R3's E on install |
| **Config flow, translations, repairs, services stay in Python** | unavoidable; that is the point of a thin integration | Not duplicated: these were never in the protocol layer |
| **Semantics split across a process boundary** | the main design risk | Rule: the daemon exposes Loxone concepts (typed states, verified commands) and never HA concepts. The live-check catalogue entries move with the helper they verify |
| **Contributor pool** | Python dominates HA; JoDehli and the Audioserver contributor are Python people | The integration (where most feature PRs land) stays Python. Protocol contributions need Go, and JoDehli's #523 wish ("separate packages for audio") becomes a Go module. Collaboration with upstream is genuinely harder. **This is Go's weakest point** |
| **HA core path** | harder than plan A | Core accepts server-backed integrations (`zwave_js`, `matter`, `music_assistant` take a PyPI client, and the server ships as an app). Reviewers may still ask "why not a Python library?" for a plain websocket client, because hardware ownership is absent. Keeping the API language-neutral leaves a Python server possible, as R3 itself recommends |
| **Security** | an extra listening socket and a binary supply chain | Loopback plus bearer token (managed), the Supervisor-internal network (app), signed checksums and SBOM via goreleaser, and redaction in the daemon (secrets never cross the API; the NFC `lastcode`/`lasttag` filter lives server-side) |
| **In-process option** | none | §2.2: rejected |

### Effort compared with the Python plan (9.5-12.5 weeks)

| Phase | Python plan (00 §6) | Go plan G | Why |
|---|---|---|---|
| 0. Decide, reserve, **API spec** | 0.5 | 1 | JSON Schema plus the `aioloxwire` client skeleton |
| 1. Protocol library / daemon core | 2-2.5 | 2-2.5 | Starts from loxstudio's verified 4.3k lines plus porting the fork's close codes, Gen 1 command encryption, Remote Connect and secured FIFO. Adds the API server, minus nothing |
| 1b. Packaging (wheels-with-binary, app, container, goreleaser), managed-mode watchdog | - | 1 | New work |
| 2. Integration to parity | 3-4 | 3-3.5 | The same HA work, slightly thinner (no transport) |
| 3. Takeover and bridge | 1-1.5 | 1-1.5 | Identical |
| 4. Top features | 2-3 | 2-3 | MJPEG proxy and Audioserver are easier in Go; statistics are equal |
| 5. Beta and 1.0 | 1 + soak | 1 + soak | Plus a soak with HA restarts under the app |
| **Total** | **9.5-12.5** | **11-14** | **About +1.5 weeks; the risk band is +3** |

**Migration path with a kill gate:**

1. **Weeks 1-3.**
   - Extract `loxone-go` from loxstudio.
   - Build `loxwired` with the API.
   - Build `aioloxwire` and a skeleton integration with light, sensor and switch.
   - **Gate:**
     - managed mode works on HA OS *and* Container (including the `noexec` check);
     - `entity_names.json` is reproduced for the owner's house from recorded frames;
     - the daemon survives 20 HA restarts in app mode with no 4008 and no unknown-state
       window.
   - If the gate fails, the API and the integration are kept and the server is reimplemented
     in Python on the plan-A library. About one week is lost.
2. **Then plan A's phases 2-5 unchanged.** The MCP endpoint and the macOS app switch to the
   daemon after 1.0.

---

## 6. Re-scoring the R3 matrix

I keep R3's criteria and scores for A, and add **G** (Go daemon, three modes, thin
integration). R3's **E** column assumed a Python server, app-only install and no reuse.

| Criterion | Weight | A | E (R3) | **G** | Justification for G |
|---|---:|---:|---:|---:|---|
| HA feature fidelity | 25 | 5 | 5 | **5** | A normal integration; the intercom MJPEG proxy is easier |
| Install, OS and Container | 15 | 5 | 3 | **4** | Managed mode is equal to A on every install type. -1 for the extra binary-wheel failure mode, until it is proven |
| Maintenance (1-2 people) | 15 | 4 | 2 | **3** | Two languages and schema versioning, offset by isolation from HA's dependency churn and one stack instead of four |
| Testability | 10 | 5 | 4 | **5** | Fuzz, race and a shared fake-Miniserver binary; HA side identical to A |
| Latency and reliability | 10 | 4 | 4 | **5** | Survives restarts (app mode), crash isolation, no leaked slots, confirmed-state snapshot; a loopback hop is sub-millisecond |
| Security | 5 | 4 | 3 | **3** | Extra socket and binary supply chain; mitigated, not removed |
| Reach and precedent | 10 | 3 | 4 | **5** | HA + MCP + macOS + loxstudio + MQTT; go2rtc, zwave_js, matter as precedent. Upstream collaboration is a minus |
| Migration cost | 10 | 5 | 4 | **5** | IDs computed in Python from Loxone UUIDs, same as A; the extra install step is already counted under Install |
| **Total /500** | 100 | **450** | 375 | **445** | |
| **Normalised** | | **4.50** | 3.75 | **4.45** | |

**The weights are wrong in one place.** "Latency and reliability" at 10 % ignores R5, where the
connection and correct state are needs #1 and #2 (54 issues and 501 comments, plus #475
flagged as a safety issue). Fidelity at 25 % no longer separates the serious options: A, E
and G all score 5. Moving 5 points from fidelity to reliability (fidelity 20, reliability 15)
gives:

- **A = 445 (4.45)**
- **G = 445 (4.45)**

That is an exact tie. If "Reach" also reflects the owner's four existing protocol stacks
(15 instead of 10, taken from Install), G leads: 450 against 435.

**My conclusion as advocate.** R3's "4.50 vs 2.85" was a comparison with a straw man. The
honest comparison is A against G, and it is a tie on the generic criteria. It is decided by
two owner-specific facts that the generic matrix cannot see:

- **For G:** the owner already maintains a verified Go Loxone stack and three other consumers.
- **For A:** upstream collaboration and the HA contributor pool are Python.

If the owner's horizon is "the best HA integration, possibly in core, together with
JoDehli", choose A. If it is "one reliable Loxone runtime that HA, my MCP server, my macOS
app and loxstudio all stand on", choose G, API-first and behind the week-3 gate.

---

## Sources

- [G1] HA go2rtc integration docs: https://www.home-assistant.io/integrations/go2rtc/ ; AlexxIT,
  "go2rtc is built in Home Assistant 2024.11": https://github.com/AlexxIT/Blog/issues/26
- [G2] home-assistant/core `dev` (fetched 2026-10-29): `Dockerfile` lines 28-35 (go2rtc 1.9.15
  copied to `/bin/go2rtc`); `homeassistant/components/go2rtc/{const.py,server.py,manifest.json}`
  (`HA_MANAGED_API_PORT = 11984`, `create_subprocess_exec`, respawn watchdog,
  `go2rtc-client==0.4.0`); https://github.com/home-assistant-libs/python-go2rtc-client
- [G3] home-assistant/core manifests for `zwave_js`, `matter`, `music_assistant` (requirements as
  quoted); HA Music Assistant docs: https://www.home-assistant.io/integrations/music_assistant/
- [G4] HA Z-Wave docs: https://www.home-assistant.io/integrations/zwave_js/ ; R3 [S15-S17] for the
  matterjs-server swap
- [G5] Local, read-only: `~/github/loxstudio` (go.mod `go 1.25.0`, gorilla/websocket);
  `core/lox/{ws,token,structure,uuid,testutil}` 4,344 lines; `go test` of those four packages
  passes (33 test functions); `CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" ./cmd/loxprobe`
  for linux/arm64 = 7.3 MB, linux/amd64 = 7.9 MB static in 3.88 s wall time, linux/arm GOARM=7 fails
  at `core/lox/config/loxcc.go:43`; Go 1.27.2 on darwin/arm64. Also `~/github/loxone-mcp/src` (2,735
  lines Python) and `~/github/loxone-mac` (Swift). Build artefacts deleted afterwards.
- [G6] Z-Wave JS UI app docs (MQTT discovery not recommended for HA):
  https://github.com/hassio-addons/app-zwave-js-ui/blob/main/zwave-js-ui/DOCS.md
- [G7] https://github.com/home-assistant/cli ; https://github.com/home-assistant/os-agent ; HA OS
  release 6 blog: https://www.home-assistant.io/blog/2021/06/11/home-assistant-os-release-6/
- [G8] zwave-js-server (schema negotiation): https://github.com/zwave-js/zwave-js-server ; HA core
  issue #121365: https://github.com/home-assistant/core/issues/121365
- [G9] golang/go #65050 (panic with multiple c-shared libraries):
  https://github.com/golang/go/issues/65050 ; lsegal/forgo issue #5 and PR #6 (signal and module table
  conflicts): https://github.com/lsegal/forgo/issues/5 ; go-buildmodeshared notes on fork():
  https://github.com/ewindfall/go-buildmodeshared-howto/blob/master/gofrompython/README.md
- [G10] PyPI JSON for `wasmtime` 50.0.1 (wheel list, queried 2026-10-29): https://pypi.org/pypi/wasmtime/json
- [G11] https://github.com/eclipse-paho/paho.golang (451 stars, pushed 2026-10-28)
- [G12] HA blog, deprecating 32-bit and Core/Supervised:
  https://www.home-assistant.io/blog/2025/05/22/deprecating-core-and-supervised-installation-methods-and-32-bit-systems/ ;
  supervisor PR #6607: https://github.com/home-assistant/supervisor/pull/6607
- [G13] home-assistant/supervisor `supervisor/discovery/validate.py` (`ATTR_SERVICE: str`), fetched
  2026-10-29
- [G14] JoDehli/PyLoxone issues #154, #277, #288, #302, #307, #328, #329, #334, #371, #378, #397, #420,
  #483, #484, #521, #532 (titles via `gh issue view`, 2026-10-29)
- [G15] https://github.com/modelcontextprotocol/go-sdk (v1.8.0, 2026-09-14)
- [G16] https://github.com/SukramJ/go-fabric ; https://github.com/backkem/matter ;
  https://github.com/XciD/loxone-ws (8 stars, last push 2022-06-07)
- Internal: R3 (matrix, E analysis), R4 §2.1 (31 event slots, 4008/901), R5 §2-5 (issue themes,
  needs ranking, #475, #487, #523), 00-rework-proposal §6 (effort)
