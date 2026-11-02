# WP-R.2d — Transport, testing and extras spec: report

## 1. What was written

- `docs/spec/transport.md` (new, 319 lines) — URLs and credentials, TLS
  policy, DNS-based addresses, redirect following, Remote Connect, HTTP
  command behaviour, the reconnect ladder and escalation, close-code policy,
  the keepalive watchdog, the secured-command FIFO, and the gen-1
  connection-mode selection. Sections mirror `docs/spec/protocol.md`'s shape
  (Scope → numbered rules → Improvements).
- `docs/spec/testing.md` (new, 302 lines) — per-layer test rules,
  recorded-fixture redaction, corpus hooks for the extra transports,
  fake-Miniserver obligations, the conformance suite, CLI and extras test
  policy, and the fake's per-WP status table (which the A.13 prompt needs).
- `docs/spec/vectors/transport.json` (new) — 62 cases, all `status: confirmed`,
  keys `id` + `group` + `note` + `in`/`expect` (+ optional `env`): url (6),
  tls (5), dyndns (4), redirect (6), remote (6), http (5), backoff (3),
  jitter (1), escalate (3), close (5), code (3), watchdog (4), keepalive (2),
  verify (5), secured (4). No `covers`, no `command`.
- CG-6 annotation pass: `docs/spec/protocol.md` §9's dangling
  `tests/fixtures/recorded/` pointer repaired (2009-local base now delegated
  to structure.md SR-2.5, whose [D v17 p. 19] citation covers it; the
  unsupported AlarmClock `nextEntryTime` claim dropped, per REVIEW-R.2c
  second-pass item 7); `docs/spec/controls/audio.md` — two "no open LC-"
  claims now name `F#10` / `F#11` inline, and the false "recorded in
  LIVE-CHECKS.md (F#5-F#7, F#14)" claim corrected to "predecessor project's
  live-check list, restated here as facts per WP-R §3". All other merged spec
  files already name their check ids inline where they rest on open checks
  (audited with a full `LC-|F#` citation grep per file).
- `LIVE-CHECKS.md` — appended `LC-R.2d-1`, `LC-R.2d-2` after `LC-R.2b-7`,
  before `## Settled`, each ending `- **Result:** open`. No existing entry
  edited.
- Prompt clean-up: reference maps removed from `WP-A.6`, `WP-A.7`, `WP-A.13`,
  `WP-A.14`, `WP-A.15`, `WP-A.16` prompts (replaced with spec pointers), and
  the now-false "reference map names the files" clause fixed in the six
  matching `RUN-A.*` queue files. `WP-A.15` / `RUN-A.15` additionally gained
  the CG-3 always-redact rule, the leak-failing-test requirement, and a
  non-vacuity line. Untouched, as instructed: the A.4, A.5, A.8–A.12 prompts.
- This report.

## 2. Rule counts per file, by tag

Counted as evidence-tag bracket groups in rule text, legend lines excluded
(same method as the R.2a/R.2b reports; approximate by design):

| file | [D] | [O] | [R] | [X] | [I] | [P] |
|---|---|---|---|---|---|---|
| `transport.md` | 27 | 15 | 1 | 4 | 3 | 76 |
| `testing.md` | 13 | 6 | 1 | 2 | 8 | 41 |

The `[I]` bracket groups are *markers*, not all new rules: `transport.md`
carries the two genuine old-code-only rules plus one instance marker;
`testing.md`'s 8 are the legend plus the four "status is [I]-level"
disclaimers in §9's status table and prose, which point at real code rather
than at old code. New rules resting **only** on old code, exactly the two the
task named:

1. **Encrypted-command NUL terminator.** Old code appends a NUL byte to the
   plaintext before encrypting a text command (observed in the old code's
   encryption path; not documented anywhere and never captured here).
   Rule: T-9.2 — spec allows it with an explicit rationale ([P]); helper
   `encrypted_command`; `LC-R.2d-1`.
2. **Transient-auth escalation window.** Old code treats an auth reply as a
   transient failure only when ≥5 occurrences **and** ≥300 s have passed
   since the first. Rule: T-8.4 states the policy as [P] and the concrete
   thresholds as [I]; helper `should_escalate_auth_failure`; `LC-R.2d-2`.

Everything else sourced from old code became [D]/[X] with a source — e.g. the
one-command-at-a-time queue and the CloudDNS redirect chain cite
`lxcommunicator/modules/WebSocket.js` as [X]; the CloudDNS/redirect resolution
rules cite [D R4 §2.3] — or was dropped: the old code's hard-coded 5 MiB
websocket max-message size, its `Accept-Encoding: identity`, and its 401-with
-HTML-body sniff were dropped as unspecified implementation whims (noted in
§10). The F-numbered facts (F#8–F#12, F#15, F#20, F#21, F#28) and the open
`LC-A.2-1`, `LC-A.5-x` items are cited inline on the rules that rest on them
(CG-6). `F#28`'s wording pointed at the *auth* spec for the token-refresh
mechanics, which don't live there — transport.md §10 now owns those rules and
is cited instead.

## 3. CG-6 pass — what changed where

| file | rules citing check ids (instances) | [I] markers | change |
|---|---|---|---|
| transport.md | 11 | 3 | new file, CG-6-native |
| testing.md | 6 | 8 | new file, CG-6-native |
| protocol.md | 9 | 4 | §9 pointer repaired (SR-2.5 delegation; AlarmClock claim dropped) |
| auth.md | 18 | 5 | none needed — all open-check references already inline |
| structure.md | 50 | 16 | none needed |
| access-security.md | 12 | 2 | none needed |
| audio.md | 10 | 4 | 3 annotation fixes (F#10, F#11 inline; fake LIVE-CHECKS pointer corrected) |
| climate.md | 16 | 7 | none needed |
| daytimer.md | 9 | 3 | none needed |
| energy.md | 8 | 3 | none needed |
| inputs.md | 11 | 3 | none needed |
| intercom.md | 6 | 3 | none needed |
| lighting.md | 16 | 7 | none needed |
| README.md | 8 | 3 | none needed |
| shading.md | 8 | 4 | none needed |
| system.md | 10 | 3 | none needed |
| ventilation.md | 3 | 0 | none needed |
| weather.md | 7 | 2 | none needed |

Annotation-only elsewhere: no merged sibling's rule meaning was touched; the
two edits to existing files (protocol.md §9, audio.md wording) repair false
or dangling *references*, which CG-6 requires.

## 4. Vector inventory and how the numbers were computed

Case ids are `url-*`, `tls-*`, `dyndns-*`, `redirect-*`, `remote-*`,
`http-*`, `backoff-*`, `jitter-*`, `escalate-*`, `close-*`, `code-*`,
`watchdog-*`, `keepalive-*`, `verify-*`, `secured-*`; all carry
`"status": "confirmed"` (no `tentative`, no `covers`, no `command` — the
current contract per `vector.json` and REVIEW-R.2c item 2). All fixtures are
RFC 5737 documentation ranges (`192.0.2.x`, `198.51.100.x`, `.invalid`,
`.example`) and synthetic 8-digit serials — nothing real.

How the expected values were computed:

- **Back-off series** (`backoff-fixed-ladder`, `backoff-clamps-at-cap`):
  `min(300, 1·2ⁿ)` for n = 0..11, computed with
  `python3 -c "print([min(300, int(1 * 2**n)) for n in range(12)])"` →
  `[1,2,4,8,16,32,64,128,256,300,300,300]`, cross-checked against an awk
  recomputation of the same series (agreement; the one recorded
  second-tool verification, per `docs/testing/fake-miniserver.md`).
  `backoff-jitter-in-range` expects a caller-supplied jitter in `[0.5, 1.0]`.
- **Escalate cases**: pure boolean evaluation of the T-8.4 conjunction
  (count ≥5 AND elapsed ≥300 s), enumerated exhaustively (both, count-only,
  elapsed-only).
- **URL/TLS/verify/redirect/remote cases**: direct string/boolean evaluation
  of the spec rules against RFC 5737 sample inputs (authority stripping,
  userinfo rejection, TLS-off equality incl. the `/J19062:80` capture id,
  redirect chain termination at three hops, CloudDNS clear-text query vs.
  encrypted update, Gen-3 endpoint form with the real path redacted).
- **Code cases** (`code200-zero-is-not-success`, etc.): the T-7.3 rule applied
  to the `{"Code":200,"Value":"0"}` envelope shape observed in the recorded
  captures (evidence tag [O]).
- Watchdog/jitter cases encode the T-9.2 *bounds* (30 s default, strict
  inequality), not a distribution.

## 5. Verification — exact commands and results

| command | result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | clean (exit 0, no output) |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | no matches |
| `python3 -m json.tool docs/spec/vectors/transport.json >/dev/null` (loop over `docs/spec/vectors/*.json`) | ok; prek `check json` Passed |
| `uv run prek run --all-files` | all hooks Passed (ruff, format, mypy strict, gitleaks, agent-files sync, protected files, fast tests) |
| `uv run ruff check .` / `uv run ruff format --check .` | All checks passed / 209 files already formatted |
| `uv run mypy` | Success, no issues in 68 source files |
| `uv run pytest -q` | 1774 passed |
| `uv run python scripts/check_coverage.py` | OK, 43 modules above the floor |
| mandated residual grep over the twelve prompt/queue files | **zero hits** (exit 1) |

Note on the last battery item: the run file writes
`python3 -m json.tool --quiet docs/spec/vectors/*.json`, but `--quiet` is not
a flag of this Python's `json.tool`, so the loop was run per file with exit
codes collected (all 0). No production code touched; `src/aioloxone/testing/`
untouched.

Incident disclosure: one batch reference-map replacement briefly touched the
WP-A.4, A.5, A.10, A.11 and A.12 prompts, which are out of scope; caught and
reverted with `git checkout --` before any commit — `git status` at commit
time shows exactly the intended sixteen modified + three new paths.

## 6. Fake-Miniserver status for A.13 (evidence-tagged)

Full tables in `docs/spec/testing.md` §9. Summary: the fake honours the
framing/auth/command rules the conformance suite already exercises, statuses
taken from `tests/conformance/` test names and the R.2a/R.2b/R.2c spec rules;
each status is [I]-level (it describes *our* code, not the server) and would
flip to verified only by a capture. Gen-1 token refresh and the
websocket-mode path are the two gaps A.13 must design around; the
deliberate-deviation knobs list (silent-drop, error-code response,
malformed-frame mode) is specified in `testing.md` §5.5.

## 7. What R.3 needs first from this file

1. The **supervisor lane** codes against `transport.md` T-7 (HTTP command
   behaviour incl. T-7.3 "Code 200 ≠ success"), T-8 (ladder, close-code
   policy, escalation) and T-9 (watchdog tick, FIFO). The only two
   spec-before-code questions are the two [I] rules: R.3 must implement
   `encrypted_command` (T-9.2) and `should_escalate_auth_failure` (T-8.4) as
   **named helpers** so `LC-R.2d-1` / `LC-R.2d-2` can resolve against them;
   until resolved, both behaviours live only inside those helpers.
2. `docs/spec/transport.md` §1 (credential redaction at the transport seam)
   pairs with CG-3: the redaction sink must exist in the same PR that logs.
3. The conformance list in `testing.md` §6 is the acceptance surface for
   R.3's supervisor; §9's gap list (gen-1 refresh, websocket mode) is what
   R.3 must *not* be blocked on.
4. Open checks that block rules: `F#10` (no-library ping) and `F#11`
   (redirect scheme) block the extras' connection policy; `LC-A.2-1` still
   gates the auth-replay redaction proof. All named inline on their rules.

## 8. WP-A.13–A.16: status, not rewritten

Verified against the queue: **A.13 BLOCKED** (needs the R.2d status table —
supplied here), **A.14 BLOCKED** (the audio spec it cites is the missing
`docs/spec/audioserver.md`), **A.15 Awaiting review**, **A.16 To do**. The
run-instruction reference maps were removed from all four prompts (they point
at old-code files and old-code defect behaviour, which a clean-room brief must
not carry). Per WP-R §0 the status entries are owned by the queue, so nothing
else was edited; flag to the orchestrator that A.13 can move on this report.

## 9. Gate claims checked (A.16's scope — none implemented by me)

The A.16 prompt claims the repo has no gitleaks hook, no CI gate, no wheel
scan, no push protection. **That claim is stale at the base commit — do not
re-implement what already exists.** Verified at `6b72744`:

- gitleaks: present in `.pre-commit-config.yaml` (rev v8.28.0) with Loxone
  custom rules in `.gitleaks.toml`, and it runs in CI via the `prek
  --all-files` step (`.github/workflows/ci.yaml`; gate landed in `a9bcf1e`).
- wheel scan: present — `ci.yaml` builds the wheel and fails if it ships
  `legacy/` (`a414d68`, 2026-10-31). Gap: it checks `legacy/` only, not the
  old-project identifier terms the A.16 prompt names.
- push protection: present — the local `guard` hook refuses pushes
  (`.pre-commit-config.yaml`, `163ec4a`, 2026-11-01, "as strict as the
  integration's").
- The five commits the A.16 prompt cites as evidence (`1409f37`, `25167ec`,
  `06550b4`, `8b62f0c`, `658e563`) **exist on no ref in this repository**
  (checked `git log --all`); they look like notes taken against the old
  project. A.16's real remaining scope, if the owner keeps it: the
  identifier-term extension of the wheel scan, the leak-failing-test proof,
  and re-checking the `.gitleaks.toml` rule list — not the gates wholesale.
