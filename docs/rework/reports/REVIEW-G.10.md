# REVIEW-G.10 — contract gate list, spec precedence and the lane map

| | |
|---|---|
| Package | [WP-G.10](../prompts/WP-G.10-contract-gate-and-lanes.md) — CG gate list, precedence, module map, vector conventions |
| Branch | `wp/G.10-contract-gate-and-lanes` at `f7d1176` (4 commits off `main` = `df26724`; `main` had not moved when this review ran) |
| Review worktree | `.wt/review-G.10`, branch `review/G.10-findings` (this file's commit) |
| Artifacts reviewed | `docs/spec/README.md`, `docs/spec/contract-pending.md` (artifacts); `docs/rework/reports/WP-G.10.md` (claims ledger) |
| Verdict | **MERGE-CANDIDATE** — merging this half does **not** rule the gate (§Verdict) |

Reviewed as spec prose, not code: no vectors loaded, no `src/` touched. The
gate discipline is measured, not read (§Re-ran). One reconciliation item with
in-flight G.11 is **time-critical** and §R-1; the orchestrator decides it.

## Reconciliation — cited ids vs the sections (id integrity, time-critical)

Every `CG-G10-<n>` a parallel lane cites exists in
`docs/spec/contract-pending.md` with the section its prompt expects. No id is
missing, added or renumbered; the report's "no id deviation" claim holds for
the **ids**. The one **content** divergence is R-1.

| cited by | id | cited subject (branch / prompt) | `contract-pending.md` section | match |
|---|---|---|---|---|
| G.11 `docs/spec/auth.md:349` (spec edit) | CG-G10-10 | client-uuid persistence mechanics deferred to the gate | §CG-G10-10 `TokenData.client_uuid` | ✅ |
| G.11 `docs/spec/auth.md:1061` (spec edit) | CG-G10-7 | reason→contract mapping table | §CG-G10-7 | ⚠️ **R-1** (ids match; table rows diverge) |
| G.11 `docs/spec/auth.md:1106` (spec edit) | CG-G10-9 | `token_rights: int \| None` additive surface | §CG-G10-9 | ✅ (report §"id deviations" omits this citation from its list — R-8) |
| G.12 prompt (plan; no commits) | CG-G10-1 | §3.7 who starts the supervisor | §CG-G10-1 bootstrap split | ✅ |
| G.12 prompt | CG-G10-3 | §3.4 store seam `load() -> (bytes, last_modified) \| None` | §CG-G10-3 | ✅ |
| G.12 prompt | CG-G10-4 | `secured_command` only secured write | §CG-G10-4 | ✅ |
| G.12 prompt | CG-G10-8 | configuration words → class | §CG-G10-8 | ✅ |
| G.13 prompt | CG-G10-5 | SR-7.2 marker `[redacted]`, `TextStateEvent` included | §CG-G10-5 | ✅ |
| G.13 prompt | CG-G10-6 | SR-7.5 set = single `PERSONAL_FIELDS` | §CG-G10-6 | ✅ |
| G.13 prompt | CG-G10-12 | `user_rights: int \| tuple[str,…]`, `default_rating` kept | §CG-G10-12 | ✅ |
| G.14 prompt | CG-G10-4 | `command()` on `isSecured` refuses before sending | §CG-G10-4 | ✅ |
| G.14 prompt | CG-G10-5 | (follows default) | §CG-G10-5 | ✅ |
| G.14 prompt | CG-G10-8 | refusal word → exception table | §CG-G10-8 | ✅ |
| G.14 prompt | CG-G10-13 | intercom reads the resolved-target accessor | §CG-G10-13 | ✅ |

G.13/G.14 branches are still at `df26724` — their citations are prompt text
only; re-run this grep at their review.

## Findings, ranked

### R-1 (MEDIUM, RECONCILIATION — orchestrator decides; not a rename) — CG-G10-7 has two tables

G.11's `docs/spec/auth.md` §8.4 (branch `wp/G.11-protocol-and-auth`,
auth.md:1060, "the content of gate item CG-G10-7, supplied here so the gate
can adopt it verbatim") diverges from `docs/spec/contract-pending.md`
§CG-G10-7's interim table on two rows. Both texts present themselves as the
single mapping a lane must implement (P-2 makes the interim table binding
today; G.11's row says "adopt verbatim"). Side by side:

**`token-invalid`:**

- `docs/spec/contract-pending.md:528` + `:539-541`: raised error
  "none past the machine (`LoxoneTokenError` recorded)"; "`AUTH_REQUIRED`
  is emitted for **exactly** the three reasons `invalid-credentials`,
  `user-blocked`, `user-disabled`"; "`token-invalid` … never becomes
  `AUTH_REQUIRED`: … a login that then fails is `credentials-rejected`,
  which *does* map."
- G.11 auth.md:1073: raised "fallback login succeeded → **nothing**;
  failed **or absent** → `LoxoneTokenError`"; `AuthRequired.reason`
  "`token-invalid` **only** when the §4.7 fallback login also failed".

G.11 covers a case G.10's row does not: a token store with **no** stored
password (`absent`) — then `credentials-rejected` can never fire, and
without G.11's row the dead token surfaces as nothing at all. G.10 followed
its binding prompt (`WP-G.10-contract-gate-and-lanes.md:90`: "only for
`invalid-credentials`, `user-blocked`, `user-disabled`"), so neither lane
disobeyed; the prompt itself under-specified the no-password branch, and
contract v1 §Events (`docs/contract.md:128`) still names `token-invalid` as
an `AuthRequired` reason — G.11 keeps it, G.10 closes it out.

**`hash-alg-unsupported`:**

- `docs/spec/contract-pending.md:525`: `LoxoneAuthError(reason="hash-alg-unsupported")`, auth class.
- G.11 auth.md:1077: `LoxoneUnsupportedError`, none.

Different classes for the same word in the two "single" tables.

Concrete fix (orchestrator's choice, no rename of ids either way):
(a) have G.11 restate §8.4's two rows to the interim table before it merges
and add the `absent`-login branch as its own reason (e.g. `token-dead` →
`invalid-credentials` or a fourth reason the owner rules), or (b) accept
G.11's rows and record both as an explicit owner question beside CG-G10-7
alongside the report's two existing owner decisions (report §1). Either way
the CG-G10-7 gate ruling must name **one** `hash-alg-unsupported` class and
**one** `token-invalid` outcome — a lane that reads both files today can
implement either and both cite a binding source.

Merging G.10 alone creates no contradiction; the contradiction exists only
once both branches are in `main`. That is why G.10 can still merge (§Verdict).

### R-2 (MEDIUM, merge-surface) — `messages.json` landed without its README §2.1 row

G.11's branch ships `docs/spec/vectors/messages.json` but not the `docs/spec/README.md`
row its hand-off demanded **in the same commit** (report §6: "add
`vectors/messages.json` and README §2.1's new group row in the same commit").
Measured on the simulated merge `review/G.10-findings` + `wp/G.11-protocol-and-auth`
(clean merge, no conflicts): README §2.3's own check prints
`named: 20 disk: 21 unmapped: ['messages.json']` — the README's normative
sentence "Every file under `docs/spec/vectors/` is named exactly once"
(README §2.1:74-75) is false in merged state until the row lands. Tests stay
green (`tests/provenance`: 129 passed — the check is a reviewer one-liner,
not CI). Not a defect of G.10's artifact (at G.10's own tip the check prints
20/20/[]/[]/[]), and G.10 is closed so it cannot fix it itself.
Concrete fix: at merge time add to README §2.1 one row
`| `messages` | `messages.json` | <the `protocol.md` §s it pins — read its `note`> | src/aioloxone/protocol/messages.py |`
and name the lane the owner authorises to edit `docs/spec/README.md`.
Also note README §2.1:109-111 promises exactly this failure mode ("or the
check in §2.3 fails — which is the point"): the point only works if the
orchestrator actually runs §2.3 after each wave-1 merge.

### R-3 (LOW) — README V-2 miscounts the failure-shape history

`docs/spec/README.md:187-188`: "Today six cases carry `error` (or `errors`)
at the *top level*". Measured: **seven** — six top-level `error`
(`ctl-cl-019`, `ctl-en-008`, `ctl-au-008`, `ctl-sy-010`, `ctl-sy-012`,
`ctl-lt-025`) plus `controls-irrigation.json` `ctl-ir-007`, which carries
top-level `errors` **beside** `expect` — the partial-failure shape in the
wrong place (`errors` belongs *inside* `expect`), still a case the owning
lane must migrate. Concrete fix: "seven cases …: six top-level `error`, and
`controls-irrigation.json`'s `ctl-ir-007` carries a top-level `errors`
beside `expect` instead of inside it."

### R-4 (LOW) — the Old-id map's scope claim is false inside its own file

`docs/spec/contract-pending.md:52-53`: "The previous round's gate ids appear
**only in this subsection**." They also appear at `:76` (CG-G10-1 header:
"`CG-F12-1` → this file's Old-id map") and at `:744-747` (CG-G10-11's
carried table keys four rows by old id). Every such line does name
`contract-pending.md`, so the mechanical pointer rule the file states
(:28-31) still holds and `grep CG-F12 | grep -v contract-pending` stays
clean — only the sentence is wrong. Concrete fix: "appear only in this
subsection and in lines that name this file".

### R-5 (LOW) — CG-G10-7's `public-key-stale` row cites the wrong recovery section

`docs/spec/contract-pending.md:524`: "retry the key per §4.4a". `auth.md`
§4.4a is the fresh-key-per-token-hash-command rule; the `keyexchange.401`
recovery is the per-pass re-fetch under the §2.6 trust model (`main`
auth.md:138-143: re-fetch next pass is "the trust decision of §2.6, not a
retry"). The **outcome** (connection class, `LoxoneConnectionError`, no
`AuthRequired`) contradicts merged `auth.md` §4.10 (`main` :522 tags
`keyexchange.401` "auth class") **until G.11 merges** — G.11 already flips
that row to "connection class" (its auth.md:618) and matches G.10's outcome
(its auth.md:1078), and the G-QUEUE owner question 3 recommends exactly
this. Transient between merges, same wave, one direction — not a blocker,
but fix the citation now while the file is open: "(§2.6) the next pass
re-fetches the key", drop "§4.4a".

### R-6 (LOW) — CG-G10-6 says CG-3 "created" a module that does not exist

`docs/spec/contract-pending.md:424-425`: "CG-3's ruling **created**
`aioloxone.redaction` with `PERSONAL_FIELDS`". Measured on this branch: no
`src/aioloxone/redaction.py`, no `PERSONAL_FIELDS` anywhere in `src/` — CG-3
was *accepted* (`docs/provenance/contract-gate.md:39`) and the module is
built by the R.3 `contract` lane (RUN-R.3 lane table, contract row:
"`redaction.py` (new, CG-3)"), which README §2.2:133 marks `*(new)*`
correctly. A lane that trusts "created" goes looking for a module that
isn't there. Concrete fix: "CG-3's ruling fixed the names of the module
`aioloxone.redaction` (`PERSONAL_FIELDS`, `redacted_payload`, `redact=`) —
not yet built; the `contract` lane builds it."

### R-7 (INFO, hand-off gap) — controls/README.md §Vectors still teaches the old failure spelling

`docs/spec/controls/README.md:215`: "a case that must fail carries `\"error\"`
(a stable machine word) **instead of** `\"expect\"`" — precisely the spelling
README §3 V-2 forbids, and README §3 claims convention ownership ("normative
for every `docs/spec/vectors/*.json`", :176). README P-6 settles precedence
(the mapped section wins where it states behaviour; §3 wins for vectors), so
nothing is ambiguous for a careful reader — but G.10's §6 hand-off to G.14
lists the word table, the secured-write refusal and the `.cn` vector, and
**misses this §Vectors line**. No sibling touches
`docs/spec/controls/README.md` tonight (measured: no diff in any wave-1
branch). Concrete fix: one bullet added to the G.14 hand-off (report §6 or
the merge note): restate `controls/README.md` §Vectors to V-2
(`"expect": {"error": …}`, `errors` inside `expect`).

### R-8 (INFO) — report id-deviations list incomplete, not wrong

Report §"CG-G10 id deviations" lists G.11 → `-7`, `-10`; G.11's spec edits
also cite `CG-G10-9` (auth.md:1106), which resolves cleanly — the same
section the report's own content-note 1 just extended with T-32. No action
beyond accuracy.

## Cross-reads that held (the highest-risk checks)

- **Gate discipline.** `git diff df26724..HEAD --name-only` = exactly the 3
  permitted files, so `docs/contract.md`, `RUN-R.3.md`, WP-R,
  `docs/protocol/`, `docs/controls/`, `docs/structure.md`,
  `docs/testing/fake-miniserver.md`, `docs/provenance/**`, `LIVE-CHECKS.md`
  and the interface snapshot are byte-identical to main. All proposed edits
  to them are paste-ready only in report §3/§4. Owner gate CLOSED holds:
  every section separates "Proposed contract text" (owner-only, quoted) from
  "Interim rule (binding today)"; no interim rule is phrased as a ruling —
  the three genuine owner choices (CG-G10-5 marker-vs-nothing, CG-G10-10
  field-vs-constant, CG-G10-7's fourth reason) name one to **build** and one
  to be struck.
- **Rewrite vs F.12's CG-F12 list.** All named G-QUEUE owner-step-2 defects
  corrected against the F.12 originals: `-4` type `str | None` (WP-F.12.md
  §CG-F12-4) → `int | None` with the [D v16 p.16-17/p.30] bitmap citation;
  `-8` four-name list → five names incl. `nfcLearnResult`, word-for-word
  equal to `structure.md` SR-7.1's row; `-7` `load() -> str | None` →
  `load() -> tuple[bytes, str] | None` matching `transport.md` §3.4's
  "hands it the raw bytes and the marker … loads from it before the
  version-token request"; `-1` MINOR → **meaning change** (MAJOR unless v1
  unreleased); `-10` keeps its meaning-change class. Old-id map maps all 11
  CG-F12 ids (no rejection needed — none died); `-6`'s "tuple of integers"
  fix present. `CG-F12-1`'s reclassification is carried in report §1 too.
- **Interim-rule literal tests (CG-G10-3, -8, -5 + -2/-1).** CG-G10-3's
  seam, order (apply → emit → dispatch) and load-before-version-token-request
  reproduce `transport.md` §3.4/§3.7 verbatim; §3.7's "idempotent and
  latching" covers interim rules 2 and 5, and the closed-session-raise edge
  exists only in proposed contract text (additive, no contradiction).
  CG-G10-2 equals `transport.md` §3.5 clause for clause, predicate name,
  announced-empty rule, window and `snapshot() is None` included.
  CG-G10-8's table matches `transport.md` §2.7's `probe-reply-unparsable`
  configuration class (transport.md:227) and `controls/README.md` §Arguments
  out of range (clamp scales vs refuse enumerations, class alone decides);
  the new class is exactly what a gate item may propose. `not_xml` is not
  yet named by any merged section — V-2 applies to vectors and none uses
  the word; the G.12/G.14 hand-offs are where it gets named. CG-G10-5's
  structural rule reproduces SR-7.2 (replace `id`, replace `name`, keep
  `userUuid`/`deviceUuid`, keep error sentinels); the fail-closed "replaces
  whole" clause is in SR-7.2, which the interim rule cites — fine.
  No lane needs to invent anything for these five.
- **README §2 truth.** Every named module path exists on this branch except
  `controls/irrigation.py` and `redaction.py`, both marked *(new)* — and
  `irrigation` is marked **[no lane row]** (verified: `grep irrigation
  docs/rework/queue/RUN-R.3.md` → nothing). Lane naming agrees with merged
  RUN-R.3 where unchanged (auth row names `crypto`, `auth-commands` only —
  README §2.2:125 says so and points at the queue correction; the five
  controls rows don't name `controls/README.md` — README §2.2:139 says so).
  Vector conventions match the disk: `expect` is the only expectation,
  `expect.error` is the dominant failure shape (framing 5, transport 15, …),
  `expect.errors` exists where the spec has partial failure (irrigation 2,
  lighting 1); spot-checked climate/energy/irrigation files by hand. Only
  the V-2 count is off (R-3).
- **CG-G10-12 snapshot refs.** Verified against
  `docs/provenance/interface/aioloxone/…` (the table's paths abbreviate the
  `aioloxone/` prefix — acceptable shorthand): `lighting.pyi:11-25`,
  `inputs.pyi:9,27`, `commands.pyi:10`, `const.pyi:16-17`, `locks.pyi:41`,
  `model.pyi:20,38,46` all say what the row claims.
- **Report-vs-artifact.** §5 dispositions cover every in-scope finding id
  (T-1…5, 8…14, 21, 32, 33, 45, 50, 71, 75, 80) with correct locations;
  T-32's subject matches the spec review (`REVIEW-2026-11-03-lib-spec.md:49`);
  §6's nine `file:line` residual pointers match the 11 measured grep lines
  exactly; §7's numbers reproduce (below); the four LC ids it leans on exist
  in `LIVE-CHECKS.md`; `const.TOKEN_PERMISSION == 4` backs CG-G10-14.

## What I re-ran (measurements, not the report's claims)

| check | result |
|---|---|
| `git diff df26724..HEAD --name-only` | exactly 3 files; `-- docs/contract.md docs/provenance` **empty**; `git status --short` clean; `uv.lock` in no commit |
| trailer grep `df26724..HEAD` | empty |
| `uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only` | `0 hit(s) in 0 file(s)`, exit 0; **non-vacuity reproduced in a throw-away worktree**: probe file → `2 hit(s) in 1 file(s)` (scratch removed) |
| orphan check, **my own parse** and the README's one-liner | both: 20 named / 20 on disk / unmapped [] / absent [] / twice [] (throw-away copies: `zzz.json` → `unmapped: ['zzz.json']`; same file in two rows → `named twice: ['zzz.json']`) |
| `uv run --no-sync pytest` | **1828 passed** (zero test delta) |
| `uv run --no-sync pytest tests/provenance/test_r3_lanes.py -q --no-cov` | 4 passed |
| `UV_FROZEN=1 uv run --no-sync prek run --all-files` | **all 17 hooks Passed** (`prek install` not run) |
| provenance gate, lane form: `run_gate.sh --blocking --targets-file <2 new files>` | exit 0; `scan similarity: skipped, flagged -` / `scan citations: ran, flagged 0` — a skip is not a pass; the meaningful scan ran clean |
| residual `grep -rn CG-F12 docs/spec \| grep -v contract-pending.md` | 11 lines, all `transport.md`/`structure.md` = the recorded G.12/G.13 hand-offs; the two new files clean |
| merge sims | `merge main` into review tip: already up to date (main unmoved). `merge-tree` pairwise G.10×G.11, G.10×G.4, G.11×G.4: clean. G.2/G.13/G.14 have no commits (at `df26724`). **No sibling creates `docs/spec/README.md` or `docs/spec/contract-pending.md` — no add/add.** Merged G.10+G.11: `tests/provenance` 129 passed; orphan check fails on `messages.json` (R-2). All aborted/reset; review tree verified clean |
| id integrity | full cite-extract from `wp/G.11-protocol-and-auth` (only branch with spec edits) + prompt cites of G.12/-G.13/-G.14 — table above |

## Verdict

**MERGE-CANDIDATE.** Scope is exactly the three permitted files; every
protected and queue file is byte-identical to main; every report check
reproduced, including both non-vacuity probes; the gate list corrects every
named CG-F12 defect and its interim rules are literal against the merged
spec. R-3/R-4/R-5/R-6 are one-line prose fixes that do not block (fold them
into the merge or a follow-up the owner authorises; R-7 is a hand-off line).
R-1 and R-2 are **orchestrator merge-time actions**, not defects of this
branch: do not let both `token-invalid`/`hash-alg-unsupported` tables into
`main` without deciding which one wins (R-1), and land the `messages` group
row with or immediately after G.11 (R-2).

**Merging this branch does not rule the gate.** It publishes the list and
the interim rules; the owner's rulings on CG-G10-1…-14 (especially the two
owner decisions in report §1: is contract v1 released, and marker vs
nothing) are what open R.3 wave 0. Until then `contract-pending.md` binds
lanes, and `MERGE-CANDIDATE` here says nothing about any of those rulings.
