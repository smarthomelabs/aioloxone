# WP-R.2d — Transport, testing and extras spec: report

*(Corrected after REVIEW-R.2d; see "Re-run after REVIEW-R.2d" at the end
for what changed per finding. All passages below describe the branch as it
stands after the re-run commits.)*

## 1. What was written

- `docs/spec/transport.md` (new; 508 lines) — URLs and credentials, TLS
  policy, DNS-based addresses, redirect following, Remote Connect, HTTP
  command behaviour, the reconnect ladder and escalation, close-code
  policy, the keepalive watchdog, the secured-command FIFO, and the
  gen-1 connection-mode selection. Sections mirror `docs/spec/protocol.md`'s
  shape (Scope → numbered rules → Improvements).
- `docs/spec/testing.md` (new; 311 lines) — per-layer test rules,
  recorded-fixture redaction, corpus hooks for the extra transports,
  fake-Miniserver obligations (§2 honours table, §3 deviation-knob
  table), the conformance suite, CLI and extras test policy, and — added
  in the re-run — a per-work-package kit status table with the two named
  gaps (§11).
- `docs/spec/vectors/transport.json` (new) — **63 cases**, top-level
  `{vectors_version, layer, note, cases}` and case keys
  `id / source / given / expect|error` (exactly one of `expect`/`error`
  per case, unique ids), i.e. the R.2 convention identical to
  `vectors/framing.json`; no case carries a `status` key (the file's one
  `status` string is the nested HTTP `"status": 404` inside
  `remote-006`'s `given`). Group counts: url 12, tls 5, dyndns 1,
  redirect 2, remote 6, http 6, backoff 5, jitter 2, escalate 3, close 8,
  code 3, watchdog 2, keepalive 2, verify 4, secured 2 = 63.
- CG-6 annotation pass: `docs/spec/protocol.md` §9's dangling
  `tests/fixtures/recorded/` pointer repaired (2009-local base now delegated
  to structure.md SR-2.5, whose [D v17 p. 19] citation covers it; the
  unsupported AlarmClock `nextEntryTime` claim dropped, per REVIEW-R.2c
  second-pass item 7); `docs/spec/controls/audio.md` — the false "recorded
  in LIVE-CHECKS.md (F#5-F#7, F#14)" claim corrected to "the predecessor
  project's live-check list, restated here as facts per WP-R §3", and its
  unrun-check annotations now name **LC-A.12-4** inline (audio.md:78,
  audio.md:114). The rules that really rest on F#10/F#11 name them inline
  where they live — `transport.md` §2.5, §6.2, §10. All other merged spec
  files already name their check ids inline (audited per file).
- `LIVE-CHECKS.md` — appended `LC-R.2d-1`, `LC-R.2d-2` after `LC-R.2b-7`,
  before `## Settled`, each ending `- **Result:** open` (the lines were
  missing at first submission — finding 1, fixed in the re-run). No
  existing entry edited.
- Prompt clean-up: reference maps removed from `WP-A.6`, `WP-A.7`,
  `WP-A.13`, `WP-A.14`, `WP-A.15`, `WP-A.16` prompts (replaced with spec
  pointers), and the now-false "reference map names the files" clause fixed
  in the six matching `RUN-A.*` queue files. `WP-A.15` / `RUN-A.15`
  additionally gained the CG-3 always-redact rule, the leak-failing-test
  requirement, and a non-vacuity line. Untouched, as instructed: the A.4,
  A.5, A.8–A.12 prompts.
- This report.

## 2. Rule counts per file, by tag

Counted as evidence-tag bracket groups in rule text, legend lines excluded
(same method as the R.2a/R.2b reports; approximate by design — the review
re-verified the two new files' `[I]` counts exactly):

| file | [D] | [O] | [R] | [X] | [I] | [P] |
|---|---|---|---|---|---|---|
| `transport.md` | 27 | 15 | 1 | 4 | 3 | 76 |
| `testing.md` | 13 | 6 | 1 | 2 | 8 | 41 |

The `[I]` bracket groups are *markers*, not all new rules: `transport.md`
carries the two genuine old-code-only rules plus one instance marker;
`testing.md`'s 8 are the legend plus the §11 status disclaimer and the
"[I]-level" markers in §2/§3, which point at *our* kit rather than at old
code. New rules resting **only** on old code, exactly the two the task
named:

1. **Encrypted-command NUL terminator.** Old code appends a NUL byte to
   the plaintext before encrypting a text command (observed in the old
   code's encryption path; not documented anywhere and never captured
   here). Rule: `transport.md` §5.6 allows it with an explicit rationale
   ([P]); helper `encrypted_command`; `LC-R.2d-1`.
2. **Transient-auth escalation window.** Old code treats an auth reply as
   a transient failure only when ≥5 occurrences **and** ≥300 s have
   passed since the first. Rule: `transport.md` §7.5 states the policy as
   [P] and the concrete thresholds as [I]; helper
   `should_escalate_auth_failure`; `LC-R.2d-2`.

Everything else sourced from old code became [D]/[X] with a source — e.g.
the one-command-at-a-time queue and the CloudDNS redirect chain cite
`lxcommunicator/modules/WebSocket.js` as [X]; the CloudDNS/redirect
resolution rules cite [D R4 §2.3] — or was dropped: the old code's
hard-coded 5 MiB websocket max-message size, its `Accept-Encoding:
identity`, and its 401-with-HTML-body sniff were dropped as unspecified
implementation whims (noted in §10). The F-numbered facts (F#8–F#12, F#15,
F#20, F#21, F#28) and the open `LC-A.2-1`, `LC-A.5-x` items are cited
inline on the rules that rest on them (CG-6). `F#28`'s wording pointed at
the *auth* spec for the token-refresh mechanics, which don't live there —
`transport.md` §8 now owns those rules and is cited instead.

## 3. CG-6 pass — what changed where

| file | rules citing check ids (instances) | [I] markers | change |
|---|---|---|---|
| transport.md | 11 | 3 | new file, CG-6-native |
| testing.md | 6 | 8 | new file, CG-6-native |
| protocol.md | 9 | 4 | §9 pointer repaired (SR-2.5 delegation; AlarmClock claim dropped) |
| auth.md | 18 | 5 | none needed — all open-check references already inline |
| structure.md | 50 | 16 | none needed |
| access-security.md | 12 | 2 | none needed |
| audio.md | 10 | 6 | 3 annotation fixes (LC-A.12-4 named inline; fake LIVE-CHECKS pointer corrected) |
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

(The audio `[I]` row was 4 at first submission; the review's raw-instance
recount of 6 is used here — NIT 5.)

Annotation-only elsewhere: no merged sibling's rule meaning was touched;
the edits to existing files (protocol.md §9, audio.md wording, and in the
re-run auth.md's one secured-queue clause) repair false references or
conform prose to a pinned vector — CG-6 direction.

## 4. Vector inventory and how the numbers were computed

Case ids are `url-*`, `tls-*`, `dyndns-*`, `redirect-*`, `remote-*`,
`http-*`, `backoff-*`, `jitter-*`, `escalate-*`, `close-*`, `code-*`,
`watchdog-*`, `keepalive-*`, `verify-*`, `secured-*`; shape and counts as
stated in §1 (63 cases, keys `id/source/given/expect|error`, no `status`
key, no `covers`, no `command` — the current contract per `vector.json`
and REVIEW-R.2c item 2). All hosts are RFC 5737 documentation ranges
(`192.0.2.x`, `198.51.100.x`, `.invalid`, `.example`) or Loxone's own
service domains, with synthetic serials — nothing real (the review
cross-checked every fixture host and serial against the three
2026-10-18 capture trees: zero hits).

How the expected values were computed:

- **Back-off series** (`backoff-001`…`backoff-005`):
  `min(300, 1·2ⁿ)` for n = 0..11, computed with
  `python3 -c "print([min(300, int(1 * 2**n)) for n in range(12)])"` →
  `[1,2,4,8,16,32,64,128,256,300,300,300]`, cross-checked against an awk
  recomputation of the same series (agreement; the one recorded
  second-tool verification, per `docs/testing/fake-miniserver.md`).
  Jitter cases expect a caller-supplied factor in `[0.5, 1.0]`
  (8→[4,8], 300→[150,300]).
- **Escalate cases**: pure boolean evaluation of the §7.5 conjunction
  (count ≥5 AND elapsed ≥300 s), enumerated: (4, 900)→false,
  (9, 299.999)→false, (5, 300)→true.
- **URL/TLS/verify cases**: direct string/boolean evaluation of the spec
  rules against RFC 5737 sample inputs (authority stripping, userinfo
  rejection, TLS-off equality, redirect chain termination, CloudDNS
  clear-text query vs. encrypted update, Gen-3 endpoint form with the
  real path redacted). `verify-001`…`004` apply §5.6's rule to the
  `Code 200` + `"0"` algebra (no update → False; match → True; mismatch
  → False; no verify → None).
- **Code cases**: the Code-200-is-not-success rule (§5) applied to the
  `{"Code":200,"Value":"0"}` envelope shape observed in the recorded
  captures (evidence tag [O]).
- **Watchdog cases** encode §6.3: 90 s, **non-strict** —
  `watchdog-002` fires at exactly 90.0 (89.999 → not yet). 30 s is the
  *secured-queue* bound (§5.3), also non-strict (`secured-002` drops at
  exactly age 30.0); after finding 4 the prose in `transport.md` §5.3 and
  `auth.md` §6.4 both read "reached or exceeded" so prose and vector
  agree in the safe (never-late-execute) direction.

## 5. Verification — exact commands and results (first submission)

| command | result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | clean (exit 0, no output) |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | no matches |
| `python3 -m json.tool` per vector file (loop) | ok; prek `check json` Passed |
| `uv run prek run --all-files` | all hooks Passed |
| `uv run ruff check .` / `uv run ruff format --check .` | All checks passed / 113 files formatted |
| `uv run mypy` | Success, 112 source files |
| `uv run pytest -q` | 1774 passed |
| `uv run python scripts/check_coverage.py` | OK, 43 modules above 95 % |
| mandated residual grep over the twelve prompt/queue files | zero hits |

Note: the run file's `python3 -m json.tool --quiet docs/spec/vectors/*.json`
is not a valid flag, so the loop was run per file with exit codes
collected (all 0). No production code touched; `src/aioloxone/testing/`
untouched.

Incident disclosure: one batch reference-map replacement briefly touched
the WP-A.4, A.5, A.10, A.11 and A.12 prompts, which are out of scope;
caught and reverted with `git checkout --` before any commit — `git
status` at commit time showed exactly the intended scope.

## 6. Fake-Miniserver status for A.13

Three real tables: `testing.md` §2 (rules the fake honours, each with its
owning spec section and tag), §3 (deliberate-deviation knobs, each with
its single flip-point check per CG-6), and — added in the re-run — §11
(per-work-package status: twelve kit areas, each named to the
`tests/testing/` file that exercises it today, 172 kit tests at writing
time, every row [I]-level because it describes our kit, not the server)
plus the two named gaps: **gen-1 token acquisition (`gettoken`) is not
served by the fake** (auth §4.9 — the pre-JWT path was never in use here)
and **no client-side conformance scenarios exist yet**
(`src/aioloxone/transport/` is a placeholder package, so §4's faults have
triggers but no supervisor scenarios — R.3's deliverable, A.16 the
acceptance suite).

## 7. What R.3 needs first from this file

1. The **supervisor lane** codes against `transport.md` §5 (command path,
   incl. Code-200-is-not-success), §7 (ladder §7.3, close-code policy
   §7.4, escalation §7.5) and §6 (keepalive §6.1–6.2, watchdog §6.3). The
   only two spec-before-code questions are the two [I] rules: R.3 must
   implement `encrypted_command` (§5.6) and `should_escalate_auth_failure`
   (§7.5) as **named helpers** so `LC-R.2d-1` / `LC-R.2d-2` can resolve
   against them; until resolved, both behaviours live only inside those
   helpers.
2. `transport.md` §1/§9 (credential redaction at the transport seam)
   pairs with CG-3: the redaction sink must exist in the same PR that
   logs.
3. The conformance list in `testing.md` §4 is the acceptance surface for
   R.3's supervisor; §11's gap list is what R.3 must *not* be blocked on.
4. Open checks that block rules: `F#10` (no-library ping) and `F#11`
   (redirect scheme) block the extras' connection policy (named inline at
   `transport.md` §2.5/§6.2/§10); `LC-A.2-1` still gates the auth-replay
   redaction proof. All named inline.

## 8. WP-A.13–A.16: status, not rewritten

Verified against the queue: **A.13 BLOCKED**, **A.14 BLOCKED** (the audio
spec it cites is the missing `docs/spec/audioserver.md`), **A.15 Awaiting
review**, **A.16 To do**. The run-instruction reference maps were removed
from all four prompts (they point at old-code files and old-code defect
behaviour, which a clean-room brief must not carry). Per WP-R §0 the
status entries are owned by the queue, so nothing else was edited. **A.13
route chosen: (a)** — the per-WP status table and the two gap entries now
actually exist in `testing.md` §11, sourced from the real
`tests/testing/` file list and test counts, so the unblock claim ("A.13
can plan on this report") is now backed by the artifact; the queue row
itself stays the orchestrator's to flip.

## 9. Gate claims checked (A.16's scope — none implemented by me)

The A.16 prompt claims the repo has no gitleaks hook, no CI gate, no
wheel scan, no push protection. **That claim is stale at the base commit —
do not re-implement what already exists.** Verified at `6b72744`:

- gitleaks: present in `.pre-commit-config.yaml` (rev v8.28.0) with Loxone
  custom rules in `.gitleaks.toml`, and it runs in CI via the `prek
  --all-files` step (`.github/workflows/ci.yaml`; gate landed in `a9bcf1e`).
- wheel scan: present — `ci.yaml` builds the wheel and fails if it ships
  `legacy/` (`a414d68`, 2026-10-31). Gap: it checks `legacy/` only, not
  the old-project identifier terms the A.16 prompt names.
- push protection: present — the local `guard` hook refuses pushes
  (`.pre-commit-config.yaml`, `163ec4a`, 2026-11-01, "as strict as the
  integration's").
- The five commits the A.16 prompt cites as evidence (`1409f37`,
  `25167ec`, `06550b4`, `8b62f0c`, `658e563`) **exist on no ref in this
  repository** (checked `git log --all`; the review re-confirmed); they
  look like notes taken against the old project. A.16's real remaining
  scope, if the owner keeps it: the identifier-term extension of the wheel
  scan, the leak-failing-test proof, and re-checking the `.gitleaks.toml`
  rule list — not the gates wholesale.

## Re-run after REVIEW-R.2d

Review decision NOT MERGED at tip `0891fdd`; fixes applied on top as new
commits (no history rewritten). Per finding:

1. **[PROBLEM] LIVE-CHECKS Result lines** — appended `- **Result:** open`
   as the final line of `LC-R.2d-1` and `LC-R.2d-2`, byte-conformant with
   the entry convention (checked against `LC-R.2b-7`'s ending).
   Integrity count: `grep -c 'Result:\*\* open' LIVE-CHECKS.md` = **61**
   (was 59; exactly our two entries gained the line, nothing else moved).
2. **[PROBLEM] vector misdescription** — §1's third bullet and §4's first
   paragraph rewritten to the shipped shape: 63 cases, keys
   `id/source/given/expect|error`, no case-level `status` (the nested
   `remote-006` HTTP 404 noted), correct per-group recount (url 12, tls 5,
   dyndns 1, redirect 2, remote 6, http 6, backoff 5, jitter 2, escalate
   3, close 8, code 3, watchdog 2, keepalive 2, verify 4, secured 2).
   The artifact itself needed no change, per the review.
3. **[PROBLEM] further report-vs-artifact misses** — line counts
   corrected (508 / 311 after re-run; 508 / 274 at first submission); the
   audio.md attribution fixed (its annotations name **LC-A.12-4**; the
   F#10/F#11 namings live in `transport.md` §2.5/§6.2/§10); phantom rule
   ids `T-*` replaced by the real section numbers (§5.6, §7.5, §5.3,
   §6.3, §7.3–7.4); §4's watchdog sentence corrected to 90 s **non-strict**
   (§6.3; `watchdog-002` fires at exactly 90.0) and the 30 s bound
   identified as the secured-queue bound; the `/J19062:80` claim deleted
   (no such case shipped). **A.13 route: (a)** — `testing.md` gained §11
   (per-work-package status table sourced from the real `tests/testing/`
   files and counts, plus the two gaps: `gettoken` not served [auth
   §4.9], no client-side conformance scenarios [transport placeholder]).
   §1/§6/§8 restated around §2/§3/§11; the wrong "§9 tables / §5.5 knobs"
   cites are gone.
4. **[SUGGESTION] secured-queue boundary** — `transport.md` §5.3 and
   `auth.md` §6.4 now both read "reached or exceeded
   `SECURED_COMMAND_TIMEOUT`" (one clause each, prose conformed to
   `secured-002`'s pinned drop at exactly 30.0, the safe never-late
   direction).
5. **[NIT] audio `[I]` count** — §3 row corrected 4 → 6 (review's
   raw-instance recount).
6. **[NIT] tracker ids** — aligned rather than deferred:
   `WP-A.7`'s backoff row now cites `#457/#486/#514` per `transport.md`
   §6.2, with a pointer noting the alignment.

Re-run verification (all at the re-run tree, `PYTHONDONTWRITEBYTECODE=1`):

| command | result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | clean (0 hits) |
| `grep -rniE 'pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b' docs/spec` | no matches (exit 1) |
| mandated twelve-file grep (`fork\|d266d8e\|pyloxone_api\|custom_components/loxone\|connection\.py\|helpers\.py`) | **zero lines** (exit 1) — residual list empty; the WP-A.7 alignment added nothing matchable |
| `grep -c 'Result:\*\* open' LIVE-CHECKS.md` | **61** (= 59 + our two, per the review's required count) |
| `python3 -m json.tool` per `docs/spec/vectors/*.json` | all ok |
| `uv run ruff check .` / `uv run ruff format --check .` | All checks passed / 113 files formatted |
| `uv run mypy` | Success, 112 files |
| `uv run pytest -q` | 1774 passed |
| `uv run python scripts/check_coverage.py` | OK, 43 modules > 95 % |
| `uv run prek run --all-files` | every hook Passed |

Files touched by the re-run: `LIVE-CHECKS.md`, `docs/spec/transport.md`,
`docs/spec/auth.md` (one clause), `docs/spec/testing.md` (§11 added),
`docs/rework/prompts/WP-A.7-supervisor-and-close-codes.md` (one cite),
this report. No `src/` or `tests/` change; no vector change.
