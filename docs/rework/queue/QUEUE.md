# Night queue: run order for the work packages

One `RUN-<WP>.md` per package is a complete, paste-ready prompt. Agents run in
their own git worktrees (`~/github/<repo>/.wt/<WP>`, cut from `main`; `.wt/` is
excluded via `.git/info/exclude` — write it once per clone:
`grep -qxF '.wt/' .git/info/exclude || echo '.wt/' >> .git/info/exclude` — and
the host starts **inside** the worktree, never in the shared checkout), so
several can run at once inside a wave. Dependents need their prerequisites
**merged on `main`**; the run prompt makes an agent stop with `BLOCKED` if they
are not. After each run, a reviewer agent (`REVIEW-template.md`) re-verifies and
merges, or leaves `NOT MERGED` findings. Marks: `HW` needs the owner's hardware
(the agent prepares and stops), `D<n>` an owner decision (defaults are used if
unanswered), `MANUAL` is not for unattended runs. `R.3` in a Depends-on cell is
the shorthand defined next: **R.3 lanes protocol, auth, testing, contract
merged on `main`**.

**The R.3 gate (owner-held).** WP-R phase R.3 — the clean-room rebuild — is not
in this queue and no orchestrator starts it: see `RUN-R.3.md` and WP-R §4. Its
lanes are a prerequisite of the library's transport layer, so the rows below say
so: **A.6, A.7 and A.13–A.16 depend on "R.3 lanes protocol, auth, testing,
contract merged"** (WP-R §7.3: the A.5 owner gate opens for A.6 only once those
are on `main`, and A.7/A.13–A.16 hang off A.6). A run that cannot find
`docs/rework/reports/WP-R.3-<lane>.md` and `docs/rework/reports/REVIEW-R.3-<lane>.md`
on `main` for each of those four lanes reports `BLOCKED: R.3 lane <lane>` and
stops — the clean-room rules in those prompts assume the derived code they
replace is already gone.

## Loop for an unattended night

1. Pick the lowest wave whose gate (README §3) is satisfied.
2. Start one agent per `RUN-<WP>.md` of that wave (parallel is fine; file
   ownership is in README §2).
3. For each finished run, start a reviewer with `REVIEW-template.md`.
4. When every package of the wave is merged, go to the next wave. A `NOT
   MERGED` package blocks only its dependents; re-run it with the review
   findings appended to its prompt.

Waves 0 and the `HW`/`MANUAL` items stop at the owner; everything else runs.

| Wave | WP | Title | Repo | Depends on | Size | Marks | Run file |
|---|---|---|---|---|---|---|---|
| 1 | A.1 | Repository bootstrap | aioloxone | – | M | D3, D5, D6 | [RUN-A.1.md](RUN-A.1.md) |
| 1 | A.2 | Session contract and conformance-corpus format | aioloxone | A.1 | M | review of the contract | [RUN-A.2.md](RUN-A.2.md) |
| 1 | B.1 | Repository bootstrap, manifest, CI matrix, translation build | ha-loxone-miniserver | A.1 | M | D2, D3, D9, D10 | [RUN-B.1.md](RUN-B.1.md) |
| 2 | A.3 | Sans-I/O framing, LL envelope and event tables | aioloxone | A.2 | M | – | [RUN-A.3.md](RUN-A.3.md) |
| 2 | A.8 | Typed structure model, units, locks, structure diff | aioloxone | A.2 | M | – | [RUN-A.8.md](RUN-A.8.md) |
| 2 | B.2 | Quality-scale file and self-check suite | ha-loxone-miniserver | B.1 | M | – | [RUN-B.2.md](RUN-B.2.md) |
| 3 | A.10 | Controls: shading, access, security, intercom | aioloxone | A.8 | M | – | [RUN-A.10.md](RUN-A.10.md) |
| 3 | A.11 | Controls: climate, ventilation, daytimers | aioloxone | A.8, A.3 | M | – | [RUN-A.11.md](RUN-A.11.md) |
| 3 | A.12 | Controls: energy, audio zone, weather, system | aioloxone | A.8, A.3 | M (may split: AudioZoneV2 can move to a follow-up run) | – | [RUN-A.12.md](RUN-A.12.md) |
| 3 | A.4 | Crypto, command builders and the auth/token state machine | aioloxone | A.3 | M | D6, D7 | [RUN-A.4.md](RUN-A.4.md) |
| 3 | A.9 | Controls: lighting, switching and inputs | aioloxone | A.8 | M | – | [RUN-A.9.md](RUN-A.9.md) |
| 4 | A.5 | Fake Miniserver test kit | aioloxone | A.3, A.4 | M | – | [RUN-A.5.md](RUN-A.5.md) |
| 5 | A.6 | Transport on an injected aiohttp session, bootstrap, Remote Connect v17 | aioloxone | A.5, **R.3** | M | HW (live check, non-blocking) | [RUN-A.6.md](RUN-A.6.md) |
| 5 | A.7 | Supervisor, close-code policy, token persistence | aioloxone | A.6, **R.3** | M | – | [RUN-A.7.md](RUN-A.7.md) |
| 6 | A.13 | Statistics API (StatisticV2 and v1) | aioloxone | A.7, A.8, **R.3** | M | HW (live check), post-1.0 consumer | [RUN-A.13.md](RUN-A.13.md) |
| 6 | A.14 | Audioserver module scaffold (listen-only, optional) | aioloxone | A.6, **R.3** | S–M | HW-Dave, D15 | [RUN-A.14.md](RUN-A.14.md) |
| 6 | A.15 | CLI, recorder with anonymiser, LoxLIVE discovery | aioloxone | A.7, A.8, **R.3** | M | HW (owner records the house corpus) | [RUN-A.15.md](RUN-A.15.md) |
| 6 | B.3 | entry.py, typed runtime_data, hub device, availability, test harness | ha-loxone-miniserver | B.1, A.7, A.8 | M | – | [RUN-B.3.md](RUN-B.3.md) |
| 7 | B.4 | Config flow: user, DHCP, reauth, reconfigure, options (100 %) | ha-loxone-miniserver | B.3, A.6, A.15 | M | – | [RUN-B.4.md](RUN-B.4.md) |
| 7 | B.5 | Control registry, generic entity, command path, parity scaffold | ha-loxone-miniserver | B.3 | M | D13, D16 | [RUN-B.5.md](RUN-B.5.md) |
| 8 | A.16 | Conformance suite, soak tests, phase-1 acceptance | aioloxone | A.7, A.9–A.12, A.15, **R.3** | M | HW (phase-1 exit run) | [RUN-A.16.md](RUN-A.16.md) |
| 8 | B.10 | fan (Ventilation) | ha-loxone-miniserver | B.5, A.11 | M | HW (live check, write) | [RUN-B.10.md](RUN-B.10.md) |
| 8 | B.11 | sensor: core | ha-loxone-miniserver | B.5, A.9, A.12 | M | – | [RUN-B.11.md](RUN-B.11.md) |
| 8 | B.12 | sensor: energy model | ha-loxone-miniserver | B.5, A.12 | M | HW (live check, read-only) | [RUN-B.12.md](RUN-B.12.md) |
| 8 | B.13 | binary_sensor | ha-loxone-miniserver | B.5, A.9, A.10 | M | – | [RUN-B.13.md](RUN-B.13.md) |
| 8 | B.14 | switch | ha-loxone-miniserver | B.5, A.9–A.11 | S | – | [RUN-B.14.md](RUN-B.14.md) |
| 8 | B.15 | button | ha-loxone-miniserver | B.5, A.9–A.11 | S | – | [RUN-B.15.md](RUN-B.15.md) |
| 8 | B.16 | event | ha-loxone-miniserver | B.5, A.9, A.10, A.12 | M | HW (NFC, read-only) | [RUN-B.16.md](RUN-B.16.md) |
| 8 | B.17 | select | ha-loxone-miniserver | B.5, A.9, A.10 | S | – | [RUN-B.17.md](RUN-B.17.md) |
| 8 | B.18 | number | ha-loxone-miniserver | B.5, A.9, A.11 | S | – | [RUN-B.18.md](RUN-B.18.md) |
| 8 | B.19 | text | ha-loxone-miniserver | B.5, A.9 | S | – | [RUN-B.19.md](RUN-B.19.md) |
| 8 | B.20 | alarm_control_panel | ha-loxone-miniserver | B.5, A.10, B.4 | S–M | D14 | [RUN-B.20.md](RUN-B.20.md) |
| 8 | B.21 | media_player (AudioZoneV2) | ha-loxone-miniserver | B.5, A.12 | M | HW-Dave / volunteer | [RUN-B.21.md](RUN-B.21.md) |
| 8 | B.22 | camera and image (intercom) | ha-loxone-miniserver | B.5, A.10, A.6 | M | volunteer hardware | [RUN-B.22.md](RUN-B.22.md) |
| 8 | B.23 | weather | ha-loxone-miniserver | B.5, A.12 | S–M | HW (read-only) | [RUN-B.23.md](RUN-B.23.md) |
| 8 | B.24 | lock and valve | ha-loxone-miniserver | B.5, A.10, A.12 | S | post-1.0; also adds `aioloxone.controls.irrigation` on a second branch in the library | [RUN-B.24.md](RUN-B.24.md) |
| 8 | B.25 | Dynamic and stale devices, structure caching | ha-loxone-miniserver | B.5, A.6, A.7, A.8 | M | – | [RUN-B.25.md](RUN-B.25.md) |
| 8 | B.29 | Diagnostics, system health, repairs, `/jdev/sys/info` health sensors | ha-loxone-miniserver | B.3, B.5, A.12, A.15 | M | – | [RUN-B.29.md](RUN-B.29.md) |
| 8 | B.6 | light | ha-loxone-miniserver | B.5, A.9 | M | HW (live checks) | [RUN-B.6.md](RUN-B.6.md) |
| 8 | B.7 | scene | ha-loxone-miniserver | B.5, A.9 | S | – | [RUN-B.7.md](RUN-B.7.md) |
| 8 | B.8 | cover | ha-loxone-miniserver | B.5, A.10 | M | HW (live check) | [RUN-B.8.md](RUN-B.8.md) |
| 8 | B.9 | climate | ha-loxone-miniserver | B.5, A.11 | M | – (no room controller in the house) | [RUN-B.9.md](RUN-B.9.md) |
| 8 | C.1 | Takeover fixtures and legacy-entry reader | ha-loxone-miniserver | B.3, A.5 | M | – | [RUN-C.1.md](RUN-C.1.md) |
| 9 | B.26 | Unsupported controls, selective import, supported-blocks page | ha-loxone-miniserver | B.4, B.5, A.15 | M | D18 | [RUN-B.26.md](RUN-B.26.md) |
| 9 | B.27 | HA → Loxone value picker | ha-loxone-miniserver | B.4, B.5, A.9 | M | D17 | [RUN-B.27.md](RUN-B.27.md) |
| 9 | B.28 | Services | ha-loxone-miniserver | B.5, B.8, B.21 | S–M | – | [RUN-B.28.md](RUN-B.28.md) |
| 9 | C.2 | Takeover config-flow steps | ha-loxone-miniserver | C.1, B.4 | M | – | [RUN-C.2.md](RUN-C.2.md) |
| 9 | C.3 | Adoption engine | ha-loxone-miniserver | C.2 | M | – | [RUN-C.3.md](RUN-C.3.md) |
| 10 | C.4 | Finish, rollback, "Miniserver replaced", duplicate-uuid guard | ha-loxone-miniserver | C.3, B.29 | M | – | [RUN-C.4.md](RUN-C.4.md) |
| 10 | C.5 | Automation and script scanner, `takeover_review` | ha-loxone-miniserver | C.3 | M | D8 | [RUN-C.5.md](RUN-C.5.md) |
| 10 | C.6 | Compatibility shims: service aliases and legacy events | ha-loxone-miniserver | C.3, B.28 | M | D11 | [RUN-C.6.md](RUN-C.6.md) |
| 10 | C.9 | Docs site, migration guide, compatibility matrix | ha-loxone-miniserver | B.26, C.3 | M | D12 | [RUN-C.9.md](RUN-C.9.md) |
| 11 | B.30 | Release gate: parity, translations, coverage | ha-loxone-miniserver | B.6–B.29 | M | – | [RUN-B.30.md](RUN-B.30.md) |
| 11 | C.7 | Takeover end-to-end suite | ha-loxone-miniserver | C.4–C.6, B.30 | M | – | [RUN-C.7.md](RUN-C.7.md) |
| 12 | C.10 | Beta, 1.0, `hacs/default`, announcements | ha-loxone-miniserver | everything | M | HW, D15 (owner executes), MANUAL | [RUN-C.10.md](RUN-C.10.md) |
| 12 | C.8 | Fork bridge release 1.2.0 | PyLoxone (the old fork) | C.2 | M | ships with 1.0, MANUAL | [RUN-C.8.md](RUN-C.8.md) |

Gates between waves (from README §3):

- after wave 0: names reserved, D1–D6 answered
- after wave 1: contract reviewed by the owner
- after wave 2: –
- after wave 3: –
- after wave 4: fake Miniserver passes key exchange and replay
- before wave 5 (A.6, A.7) and every A-run behind them: **WP-R R.3 lanes
  `protocol`, `auth`, `testing` and `contract` are merged on `main`** —
  `docs/rework/reports/WP-R.3-<lane>.md` and `REVIEW-R.3-<lane>.md` exist for each
  (owner-held phase, `RUN-R.3.md`; WP-R §7.3)
- after wave 5: library connects to the fake end to end
- after wave 6: owner records the house corpus with A.15 (read-only)
- after wave 7: parity scaffold green (pending lists in place)
- after wave 8: owner runs the phase-1 acceptance (A.16)
- after wave 9: –
- after wave 10: –
- after wave 11: every unique id reproduced on min/latest/beta HA
- after wave 12: beta soak on both houses
