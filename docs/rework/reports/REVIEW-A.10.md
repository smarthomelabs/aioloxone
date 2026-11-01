# REVIEW-A.10 — Controls: shading, access, security, intercom

Branch `wp/A.10-controls-shading-security` at `7bf6efc` (six commits, cut from
`main` at `b919145`/`5ac6160` lineage). Reviewed against
`docs/rework/prompts/WP-A.10-controls-shading-security.md`, `AGENTS.md`,
prompts README §2/§4.2–§4.6 and the `review` skill checklist.
Decision: **NOT MERGED** — two evidence misstatements in shipped docs
(one in the CHANGELOG, one repeated across `LIVE-CHECKS.md` and
`docs/controls/shading.md`); the code itself is sound.

Main moved during the review (`main` is now `011b15e`, WP-R). No merge was
attempted, so no conflicts were resolved. When the branch is re-submitted:
expect `structure/parse.py` + `tests/structure/test_registry.py` to collide
with A.9's identical lazy-registry patch — keep **main's** version if main
already has the lazy fix, else keep ours; `CHANGELOG.md`/`LIVE-CHECKS.md`:
keep both sides.

## Findings

1. `[PROBLEM]` CHANGELOG.md:32–33 — "the fork's live-verified gate stop"
   overstates the evidence: gate `stop` is [X fork F#34]/[I] and
   `LC-A.10-1` is **open** ("one reporter's gate, never confirmed here");
   `shading.py:252–261` states this correctly. Only the 2026-09-13 alarm
   resolution is [O]-verified. Fix: e.g. "the documented `stop` word,
   firmware behaviour gated by LC-A.10-1". A user-visible doc must not
   claim verification the repo's own live check records as open
   (README §4.4, `review` skill item 3).
2. `[PROBLEM]` Gate position command named wrong in two shipped docs, with a
   [D] citation that does not exist. The code (`shading.py:264–275`,
   `gate_position_command`) sends `manualPosition/{0-100}` per the fork
   (`cover.py:88–101`) and correctly says SF 2855–2873 documents **no** Gate
   position command [I → LC-A.10-1]. But:
   - LIVE-CHECKS.md:287–299 (`LC-A.10-1`): doubt (2) and the owner test say
     `moveToPosition/{0-100}` and "[D SF 2830-2873] lists the command" —
     SF v17 lists no Gate position command (verified in the local export:
     Gate commands are open/close/stop/forceOpen/forceClose/PartiallyOpen/
     getState), and `moveToPosition` is the *Window* command (SF 6192). The
     owner running LC-A.10-1 as written would test a string the library
     never sends, leaving the actual `manualPosition` assumption untested.
   - docs/controls/shading.md:41 — same wrong command plus "[D SF 2860-2863]"
     (those lines are `stop`/`forceOpen`, no position command).
   Fix both to `manualPosition/{0-100}` cited as "[D absence] + fork
   `cover.py:88-101` [X] → LC-A.10-1".
3. `[SUGGESTION]` docs/controls/shading.md:22 — gate position base points at
   LC-A.10-2 (that is the *Window* stop check); should be LC-A.10-1.
4. `[SUGGESTION]` LIVE-CHECKS.md:330,343 (`LC-A.10-3`) — names helpers
   `window_contact` and `_WINDOW_POSITIONS`, which do not exist; the real
   decoding is `window_position` / `window_unlocked` / `has_lock_info` and the
   `BIT_*` constants in `shading.py`. The Fail action ("extend
   `_WINDOW_POSITIONS` in one place") cannot be carried out as written.
5. `[SUGGESTION]` LIVE-CHECKS.md:352 (`LC-A.10-4`) — names
   `NfcCodeTouch.nfc_events`; the helpers are `nfc_access_events` /
   `NfcCodeTouch.access_events`.
6. `[SUGGESTION]` LIVE-CHECKS.md:315–316 (`LC-A.10-2`) and
   docs/controls/shading.md:39 — claim SF 6149–6200 lists *no* Window `stop`
   ("[D absence]"). SF v17 6198–6199 does document `stop` ("Stop movement",
   since 11.3) — `shading.py:281` cites it correctly. The remaining doubt
   (stop mid-travel on chain drives) is legitimately [I]. Related nit:
   `intercom.py:126` tags "oldest first" [D SF 3498-3503]; the document's
   example is ascending but the order is never stated — better tagged [I].
7. `[SUGGESTION]` security.py:701–709 — the `CREDENTIAL_STATES` docstring
   says A.8's `CREDENTIAL_STATE_RULES` "is built from exactly this data …
   added in one place and enforced everywhere", but `lastid` is present here
   and absent from `structure/index.py:46–47`, and the pin test
   (`test_security.py:311–316`) only checks RULES ⊆ STATES. So `lastid`
   values are *not* redacted through A.8's index path. `index.py` is A.8's
   file (out of A.10's scope) — narrow the docstring claim (or note that
   `lastid` is enforced by consumers of `CREDENTIAL_STATES` only) and file a
   follow-up to fold `lastid` into the index rule.
8. `[SUGGESTION]` `SecuredDetails` credentials are clean in `repr`/`str`/
   f-string/`format` (proven by a scripted check with sentinel values), but
   `dataclasses.asdict` (and the `_plain` engine of `to_jsonable`, which only
   skips `raw`/`index`) would serialise `_video_user`/`_video_pass`/
   `_audio_user`/`_audio_pass` — the same leak class A.8 review finding 3
   flagged. The record never enters the frozen model (A.10 classes carry no
   extra dataclass fields — verified), and the docstring states the duty, so
   this is acceptable here; note it for A.6/B.22 so the object is never fed
   to a generic serialiser, or harden it then. Related, pre-existing
   `[NIT][PRE-EXISTING]`: a pre-8.1 structure whose `details.videoInfo`
   still carries `user`/`pass` would serialise them via `to_jsonable` — SF
   documents these empty since 8.1, so no action in A.10.
9. `[NIT]` Commit bodies carry no non-vacuity evidence (README §4.2 "Bodies
   carry the non-vacuity evidence"; the WP prompt: "record in commit bodies").
   `e288669` has an empty body; the failing-test names live only in the run
   report §3. The history must not be rewritten — carry the §3 table into the
   PR text verbatim when the human sends the branch.
10. `[NIT]` `scripts/__pycache__/sync-agent-files.cpython-314.pyc` is in the
    branch diff — known A.1 artifact committed by the runner; counted once,
    no history rewrite.

## Runner-flagged items — decisions

1. **`controls/_shared.py` (deviation 1): acceptable.** Verified: the module
   imports nothing (pure leaf, stdlib only); only `shading.py`,
   `security.py`, `intercom.py` import it; nothing else in `src/` or `tests/`
   references it. A.9, branching from a main without the file, cannot import
   it by construction; after either merge order the other side is unaffected.
   The module-level cross-area import it avoids is the worse option under the
   same README §2 ownership rule. Keep as-is (folding it into an area module
   post-merge would be churn).
2. **`structure/parse.py` lazy registry (deviation 2): acceptable.** Verified
   the cycle is real (`controls/__init__` → area module → `structure.model` →
   `parse` → partially-initialised `aioloxone.controls`), the fix is minimal
   (function-local import + comment) and `tests/structure/test_registry.py`
   moves the monkeypatch to the lazy lookup point. Mirrored by A.9 — apply
   the merge rules recorded above. `tests/structure/test_registry.py` is a
   second file outside the named area; it rides with the fix.
3. **Intercom wire-type bug fix: verified.** `intercom.py:336–341` matches
   `sub.type` (wire) with a comment; mutating the match back to
   `sub.loxone_type` fails exactly the four named tests
   (`test_intercom_v1_outputs_from_fork_fixture`,
   `test_intercom_v2_outputs_from_a10_fixture`,
   `test_intercom_outputs_skip_non_pushbutton_and_actionless`,
   `test_pushbutton_outputs_parse_as_generic_until_a9`) — the fix is
   non-vacuous and survives A.9 registering `Pushbutton`.
4. **pyc churn:** NIT 10; not counted as a blocker; working-tree pyc rewrite
   from my prek run was restored, not committed.
5. **NFC/security redaction: verified by script.** `SecuredDetails`
   sentinel user/pass absent from `repr`/`str`/f-string/`format`;
   `credential()` returns them on purpose; `NfcAccessEvent` carries no code,
   tag or `description` (a code-echoing description stays out of the repr);
   `NfcCodeTouch` credential uuids land in `credential_state_uuids`
   (`lastcode`/`lasttag`/`events`); A.10's classes add no model-embedded
   dataclass fields, so the A.8 jsonable paths have nothing new to leak
   (the two residual notes are findings 7 and 8).
6. **LC-A.10-1: well-formed except finding 2** (helper/doubt/read-only
   observation/pass/fail-with-helper all present; result open; the code does
   not assume the outcome — `stop` is the documented word [D SF 2861–2862,
   re-verified in SF v17] and only "firmware honours it", the position base
   and the 0.005 jitter ride gated behind the entry). The wrong command
   string in the test must be fixed before B.8 runs it.
7. Post-merge full-suite run is moot (no merge); the branch-side run is in
   the next section.

## Re-runs (all from the worktree root at `7bf6efc`)

| Check | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run pytest -q` | **515 passed**, coverage gate green |
| `uv run ruff check .` / `uv run ruff format --check .` | pass / 52 files formatted |
| `uv run mypy` | no issues in 52 files |
| `uv run python scripts/check_coverage.py` | all 29 modules > 95 % |
| `uv run prek run --all-files` | all hooks passed (known pyc rewrite restored, not committed) |
| `git log main..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | no output |
| commit subjects | `feat(controls)` / `test(controls)` ×2 / `docs(controls)` / `docs(rework)` — conventional, no AI mentions |
| `tests/fixtures/recorded/**` | untouched |
| non-vacuity re-run A | swapped `delayedon/0`↔`/1` in `alarm_arm_command` → 5 failed (`test_alarm_arm_command_direction` all params, `test_alarm_no_argument_commands`, …); restored |
| non-vacuity re-run B | intercom output match back on `loxone_type` → the 4 tests of decision 3 fail; restored |
| [D] spot-checks vs SF v17 export | NFC ms (codeDate/historyDate), Alarm `delayedon/{n}`/`dismv/{n}`, SmokeAlarm cause bits 1/2/4/8 + `mute`/`confirm`/`servicemode`/`startDrill`, Tracker pipe + `\x14`, Jalousie 0=upper/1=lower, Gate `stop`, Window `stop` (6198–6199), bell 0/1 + `YYYYMMDDHHMMSS` example all confirmed at/near the cited lines |
| secret scan | fixture `A.10.json` synthetic (`0a10` uuids, zeroed `serialNo`, generic names); gitleaks ran in prek; scripted sentinel check per decision 5 |

## Deliverables audit

All package deliverables present: three area modules with every named class
and helper (extras: `CoverKind.DOOR` for the fork's folding-door [X]
attribution, and `answers` shipped as a property reading both details and
raw-state forms instead of a free `answers(raw)` helper — both documented,
accepted); four test files + synthetic `tests/fixtures/controls/A.10.json`;
fiction removal documented with the dropped fork tests (report §6);
CHANGELOG/`docs/controls/*`/LC-A.10-1…6 each linking their fork numbers;
`securedDetails` stays a contract operation (contract.py:542) — no second
API. Out of scope respected apart from deviations 1–2 judged above; no
recorded-fixture edits, no HA imports, no new deps, no hardware contact.

## Overall assessment

Request changes: fix findings 1–2 (doc-only, one phrase + two entries), sweep
3–6 in the same pass. Code, tests, evidence chain and hygiene are otherwise
merge-ready. **NOT MERGED.**

## Second pass (re-run `12c3045`+`5de65e6`+`5c84f72`+`92d86d1`)

Re-reviewed at tip `92d86d1` (branch base unchanged, `5ac6160` lineage;
`main` at `3f3c2b6` when the merge was made). Verdict: **MERGED** as
`70c329c`.

### Finding-by-finding verification (current text, not fix-commit claims)

1. **fixed** — `CHANGELOG.md:32–33` now reads "a gate stop built on the
   documented `stop` word — whether firmware honours it is gated by
   LC-A.10-1"; the only remaining "live-verified" claim is the
   2026-09-13 alarm direction (`delayedon/0`/`delayedon/1`), which is [O].
2. **fixed** — `LIVE-CHECKS.md` LC-A.10-1 doubt (2) and the owner test now
   exercise `manualPosition/30`, the string `gate_position_command`
   actually builds (`shading.py:275`), with the `/30`-not-`/50`
   discriminator recorded in the entry ("a half-open value cannot tell
   the two bases apart"; Pass names the inverted base ≈ 70). Tags match
   SF v17 reality: Gate section [D SF 2855-2873] documented as carrying
   **no** position command [D absence], string credited to fork
   `cover.py:88-101` [X], `moveToPosition` named as the *Window* command
   [D SF 6192]. Corroborated against the in-repo protocol reference
   (`.agents/skills/loxone-protocol/reference/controls.md:47–48`: Gate
   commands list has no position command; `moveToPosition/0-100` is
   Window's). `docs/controls/shading.md:41` carries the same corrected
   row.
3. **fixed** — `docs/controls/shading.md:22` gate states row points at
   LC-A.10-1.
4. **fixed** — LC-A.10-3 Helpers name `window_position`, `window_unlocked`,
   `has_lock_info`; Fail names the `BIT_*` table — carried out as written.
5. **fixed** — LC-A.10-4 names `nfc_access_events` / `NfcCodeTouch.access_events`.
6. **fixed** — LC-A.10-2 and `shading.md:39` cite [D SF 6198-6199] for
   Window `stop` (since 11.3); only mid-travel chain-drive behaviour
   stays [I]. "Oldest first" is now [I] in the `parse_last_bell_events`
   docstring (`intercom.py:127–135`) and `intercom.md:14`, with LC-A.10-6
   carrying the test/Pass/Fail step (parser preserves input order, so a
   newest-first finding changes the docstring only).
7. **fixed** — `security.py:701–710` `CREDENTIAL_STATES` comment narrowed:
   the index rule is a pinned *subset*, `lastid` enforced for consumers
   of this mapping only, follow-up = fold `lastid` into A.8's
   `structure/index.py` (file untouched).
8–10 unchanged (report-only / pre-existing / known pyc artifact); finding
9's non-vacuity names are carried in the new commit bodies as asked.

### Re-runs (worktree at `92d86d1`)

| Check | Result |
|---|---|
| `uv sync --locked --all-extras` | ok |
| `uv run pytest -q` | 515 passed, coverage gate green |
| `uv run ruff check .` / `ruff format --check .` | pass / 52 files formatted |
| `uv run mypy` | no issues in 52 files |
| `uv run python scripts/check_coverage.py` | all 29 modules > 95 % |
| `uv run prek run --all-files` | all 16 hooks passed (known pyc rewrite restored, not committed) |
| trailer scan `main..HEAD` | empty |
| secret scan `21b5336..HEAD` | nothing; test IPs are `198.51.100.x` doc space, hosts `.invalid` |
| intercom.md citation spot-checks | `mute/`+`playTts/{idx}` and `pulse` rows consistent with the in-repo protocol reference; "at/near" tolerance applied |

### Merge (into `main` at `3f3c2b6`)

Merge commit `70c329c`. Conflict resolutions, all per the pre-agreed rules:

- `src/aioloxone/structure/parse.py`: identical lazy-registry patch on both
  sides (only WP-attribution comment differed) — kept **main's** side.
- `tests/structure/test_registry.py`: two comment/docstring hunks differed —
  kept **main's** side both times.
- `LIVE-CHECKS.md`: HEAD's LC-A.3-1…3 block vs the branch's LC-A.10-1…6 —
  kept **both sides** (A.3 entries then A.10 entries).
- `CHANGELOG.md` auto-merged (both sides kept).

### Post-merge verification on `main`

`uv run pytest -q`: **928 passed**, coverage gate green;
`scripts/check_coverage.py`: OK, all 35 modules > 95 %.

**Decision: MERGED** (`70c329c`).

