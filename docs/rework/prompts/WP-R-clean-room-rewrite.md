# WP-R: Clean-room rewrite — no PyLoxone-derived code in either repository

| | |
|---|---|
| Repository | `aioloxone` (R.1–R.4, R.6), `ha-loxone-miniserver` (R.5) |
| Branch | one per phase: `wp/R.<n>-<slug>` off `main` |
| Depends on | owner decisions R-D2…R-D5 below (phase R.0); R-D1 decided 2026-11-01 |
| Runs in parallel with | **nothing that ports from the fork.** While WP-R is open, every A/B/C package runs under the clean-room rules in §4 |
| Size | L (≈ 6–8 agent runs of size M, plus one owner step for the history rewrite) |
| Status | **Owner-held.** Not in `queue/QUEUE.md`; no orchestrator starts it. The owner starts R.0 by hand |

## 1. Goal

Today the README says: *"This library is the successor of PyLoxone … Its
protocol code is imported with full git history under `legacy/` as the
porting reference, and large parts of `src/aioloxone/` are derived from it.
See NOTICE."* The goal of WP-R is that this sentence becomes **false and can
be deleted honestly**:

1. No file in `src/`, `tests/`, `schema/` or `scripts/` of either repository is
   derived from PyLoxone source code (upstream `JoDehli/PyLoxone` or the fork
   `alxzndr/PyLoxone`, any commit).
2. `legacy/` and its 88 imported commits are gone from the library's history,
   not only from the working tree.
3. `NOTICE` and the README no longer claim derivation. A courtesy
   acknowledgement may stay (owner decision R-D4); it is no longer a licence
   obligation.
4. A repeatable gate (similarity scan + citation lint) proves 1 in CI and keeps
   it true for every later package.
5. The rebuilt code is **better** than what it replaces, not a re-typed copy:
   the owner's instruction with R-D1 is "rebuild everything ported, and while
   we do that make it better". §5 says what "better" means and how it is
   measured.

What WP-R does **not** remove: knowledge. Protocol facts, wire formats, bug
histories, live-check results and the Loxone documentation are not
copyrightable expression; they are the *specification* the clean
implementation is written from (§3).

## 2. Why the work is needed (measured 2026-11-01)

### 2.1 What is derived today

`legacy/README.md` and the A-package prompts made porting the method: every
A.3–A.16 prompt has a "Port from (fork at `d266d8e`)" section, and the
merged code says so in its docstrings (`Ported from the fork at d266d8e
(helpers.py:392-500)` in `structure/firmware.py`, likewise `index.py`,
`units.py`, `locks.py`, `controls/lighting.py`, `controls/inputs.py`,
`protocol/ll.py:198`, `protocol/framing.py:188`).

A winnowing similarity scan (MOSS-style fingerprints, docstrings and
comments stripped; reference corpus = fork `custom_components/loxone/**/*.py`
at `d266d8e` + `legacy/`) over library `main` at `9d89ead`:

| File | Exact copy (k = 20 tokens) | Renamed copy (k = 30, identifiers normalised) |
|---|---|---|
| `structure/firmware.py` | 19.7 % (32 lines) | 12.0 % |
| `structure/index.py` | 14.7 % (38 lines) | 14.8 % |
| `structure/units.py` | 7.3 % | 9.8 % |
| `controls/lighting.py` | 4.6 % (61 lines) | 4.6 % (100 lines) |
| `controls/inputs.py` | 3.4 % (68 lines) | 7.3 % (130 lines) |
| `structure/locks.py` | 0.9 % | 1.0 % |
| `errors.py`, `protocol/framing.py`, `structure/model.py`, `structure/parse.py`, `contract.py` | 0 % | 0.3–3.7 % (shape noise level) |
| `tests/structure/test_index.py` | 3.9 % | 9.9 % |

Textual overlap is modest because the agents "ported behaviour, not
structure". It is still the wrong yardstick: a port written while reading the
original is a derivative work even after renaming, and the docstrings
document the derivation. **Everything written by an agent that had the fork
open is in scope**, not only the files above.

Still to come if nothing changes: A.4 (crypto/auth, 30 porting references in
its prompt, in flight), A.10/A.11/A.12 (in flight), A.5–A.7, A.13–A.16, and
the integration packages B.5–B.29 and C.1–C.6, whose prompts also say "port
from the fork". The integration repo has no derived code yet (only B.1/B.2
bootstrap); its `NOTICE` names ported live-check entries (facts).

### 2.2 Why history matters

`main` has 144 commits; the root `8f896ae` and 87 more are PyLoxone history
(52 by JoDehli, 32 by the owner in the fork, 4 by other contributors),
filtered into `legacy/`. Deleting the folder in a commit still ships every
original file in every clone. Only a history rewrite removes it. The
repositories are private and two days old: this is the cheapest moment it
will ever be.

### 2.3 Legal frame (not legal advice; the owner may want a short check)

- Apache-2.0 §4 obliges attribution only for derivative works. Code written
  independently from a specification owes nothing.
- EU Software Directive 2009/24/EC art. 1(2) and art. 6, and CJEU C-406/10
  *SAS Institute v World Programming*: functionality, programming language,
  data-file formats and interfaces are not protected; reading behaviour to
  interoperate is allowed. That covers protocol behaviour, the `loxone`
  config-entry layout C.1 reads, and the service/event names C.6 shims.
- The risk is expression: code, comments and test code carried over, and
  code an AI model reproduces from memory (PyLoxone is public and likely in
  training data). The similarity gate (R.1) is the defence for that.
- The owner's own 32 fork commits are the owner's copyright, but they are
  modifications of upstream files; WP-R treats the whole fork as one tainted
  source rather than untangling authorship.

## 3. Method: two-team clean room with agents

| Role | May read | Writes | Must not |
|---|---|---|---|
| **Spec team** (one agent per phase R.2) | everything: fork, `legacy/`, Loxone PDFs, RE notes, live checks, research | prose behaviour specs + language-neutral test vectors (JSON) under `docs/spec/` | write Python, quote code, copy identifiers, docstrings or structure from the fork |
| **Implementation team** (agents in R.3) | `docs/spec/`, `docs/contract.md`, `docs/protocol/`, `docs/controls/`, `docs/rework/research/` (in-repo copies), Loxone PDFs, the RE notes allow-list, live-check documents, `schema/`, `tests/corpus/` | `src/`, `tests/` | open, grep, `git show` or `git log -p` anything under `legacy/`, `~/github/PyLoxone/` (except `docs/rework/research/`), any worktree of it under `~/github`, upstream on GitHub, or any installed `pyloxone*` package |
| **Gate** (reviewer, R.1 tooling) | both sides | `docs/provenance/` | merge an implementation that fails the scan |

Clean inputs (allow-list for implementers):

- Loxone documents in `~/Library/Caches/pyloxone/`:
  `CommunicatingWithMiniserver-v16.pdf`, `StructureFile-v16.pdf/.txt`,
  `StructureFile-v17.pdf/.txt` (cite page numbers, as the corpus already
  does).
- `~/github/loxone-mac/docs/pyloxone/` RE notes, **except**
  `pyloxone-gaps.md`, `upstream-proposal.md` and `HANDOFF.md`, which quote
  PyLoxone code locations; the spec team restates anything needed from them.
- `LIVE-MINISERVER-CHECKS` / `LIVE-CHECKS` entries (results are facts; the
  spec team rewrites any entry that quotes code).
- Loxone's own client `loxone/lxcommunicator` (reviewers already
  cross-check against it, e.g. `modules/BinaryEvent.js`): behaviour
  reference with the same rule as everything else — read, cite as [X], never
  transcribe. R.1 records its licence.
- The in-repo research copies `docs/rework/research/01..09`; R.2 strips their
  fork file:line citations into neutral references ("fork behaviour, see
  spec X") so they can be allow-listed whole.
- The A.2 contract (`docs/contract.md`, `schema/`, `src/aioloxone/contract.py`
  after R.1 clears it) and the corpus (`tests/corpus/`, all entries are
  `source: synthetic` from the Loxone PDFs or observations — R.1 verifies).

Enforcement for implementers (not trust) is **the guards, not a filtered
branch** (decided by WP-F.3, finding L-12, so `queue/RUN-R.3.md` and this
section say the same thing): R.3 lanes branch off `main`, `main` still carries
`legacy/`, and R.4 removes it from history — a branch that deleted it first
could not merge back without rewriting the lane's commits, which is exactly what
the review rules forbid. Instead, deny rules for the paths above live in
`.claude/settings.json`, `opencode.json` (`permission.read`),
`.opencode/plugins/guard.ts`, `scripts/guard/guard_paths.sh` and
`guard_bash.sh`: `legacy/`, `PyLoxone/custom_components` and `pyloxone_api` are
denied whatever the verb is, a git object read (`show`, `cat-file`, `log -p`,
`blame`, `archive`, `diff <rev>`, `restore --source=<rev>`) is allowed only for a
revision at or after the lane's own removal commit, and the lane's own derived
bodies — the paths in the worktree's `.r3-forbidden`, in any checkout — are
denied too. These edits touch protected files: the owner applies them as patches
02a/02b and 05–08 (R.0), and a lane's first action is the preflight in
`queue/RUN-R.3.md`, which refuses to work when they are not in force.

## 4. Phases

### R.0 Owner decisions and freeze (owner, ≈ 1 h)

Decide R-D2…R-D5 and the §5.5 logging question (§7), then:

1. Tell both orchestrators to stop dispatching packages with a "Port from"
   section; let in-flight runs finish or stop them (R-D2).
2. Apply the clean-room deny rules (§3) to both repos' protected agent files.
3. Merge R.1's amended prompts before any further A/B/C run.

### R.1 Provenance audit, gate tooling, prompt amendments (aioloxone, M)

- `scripts/provenance/similarity.py`: winnowing scan as in §2.1 (two passes:
  exact k = 20, shape k = 30; window 8; docstrings/comments stripped). The
  reference corpus is built at run time from a git ref the script takes as
  argument (fork `d266d8e`, upstream `master`), cached under the user cache
  dir, **never committed**. Threshold: 0 % exact and ≤ 1 % shape per file
  after allow-listing generic shapes (`__all__` lists, import blocks,
  dataclass boilerplate) by explicit fingerprint list with a reason each.
- `scripts/provenance/citations.py`: fails on `fork`, `d266d8e`,
  `pyloxone`, `PyLoxone`, `JoDehli`, `helpers.py:`, `connection.py:`, and
  fork file:line patterns in `src/` and `tests/` (docs may keep history).
- `docs/provenance/AUDIT.md`: every file in `src/`, `tests/`, `schema/`,
  `scripts/` classified **Ported** (prompt said port, or docstring says so,
  or scan hit), **Exposed** (written by an agent whose prompt listed fork
  inputs, no scan hit) or **Clean** (written from the allow-list only, e.g.
  bootstrap, corpus loader). Exposed counts as Ported unless R-D1 = "light".
- Amend the "Port from" section of every not-yet-merged A prompt
  (A.4–A.7, A.10–A.16) into "Specification sources" pointing at `docs/spec/`
  and the allow-list; move "differences from the fork" tables into the spec
  (as behaviour, not as code references). Same for `queue/RUN-*.md`.
- Tests: none for the scripts beyond a golden fixture pair (one copied
  snippet must be flagged, one independent snippet must pass — prove both).
- Amend `WP-A.6`, `A.7`, `A.13`–`A.16` and their `queue/RUN-*.md` first:
  these are the packages behind the A.5 owner gate, and the gate opens only
  after R.1 is merged.
- List for the contract gate: the §5.2 items and N3 (`{hash}` wildcard).
- Draft the AGENTS.md rule-4 wording (N5) and the guard fix (§7.2) as a
  patch file under `docs/provenance/owner-patches/` for the owner to apply;
  do not edit protected files.
- Wire both scripts into prek and CI as a required job, initially
  **report-only** (it fails until R.3 finishes); R.4 flips it to blocking.

### R.2 Behaviour specification (aioloxone, spec team, 2 × M)

One spec per layer, under `docs/spec/`, in the house prose voice with
evidence tags [D]/[O]/[R]/[X]/[I] and a source for every rule (Loxone PDF
page, live-check id, RE note, observed frame):

1. `protocol.md` — framing, header flags, tables, LL dialects, keepalive,
   timebase (largely exists in `docs/protocol/`; merge and complete).
2. `auth.md` — key exchange, hashing, token/JWT lifecycle, salts, secured
   commands, encryption, close codes, percent-encoding open question (F#8).
3. `structure.md` — parsing, firmware normalisation (`softwareVersion`
   string/list forms, non-numeric parts), index/uuid rules, units/`cfmt`
   formats, `jLocked`, diff.
4. `controls/*.md` — per control family: states, commands, value ranges,
   clamping rules (e.g. colour temperature clamped to the picker's
   `TWMin/TWMax`), the fork bugs **as behaviour to avoid** ("a non-`off`
   string such as `"0"` is not on").
5. `vectors/*.json` — language-neutral test vectors (input → expected) for
   every rule that has a crisp answer: crypto known-answer tests computed
   from the Loxone PDF examples or with a non-PyLoxone tool (`openssl`,
   Python `hashlib`/`hmac`), framing bytes, `cfmt` renderings, firmware
   strings.

Each spec ends with an "Improvements" section: the §5 items for its layer,
with the intended behaviour written out (not "fix the fork's bug" but "an
explicit 0 % is sent as 0 %").

Review gate for R.2: the reviewer checks no code, no fork identifiers or
structure, and that every rule has a non-code source. A spec rule whose only
source is "the fork did this" is labelled [I] and gets a live-check entry.

### R.3 Clean implementation (aioloxone, implementation team, 3–4 × M)

Fresh agents, clean-room rules enforced, one run per layer in dependency
order: `protocol/` (+ `errors.py`), auth/crypto, `structure/`, `controls/`.
Each run:

- implements from `docs/spec/` + allow-list only; docstrings cite spec
  sections and Loxone PDF pages, never the fork;
- **re-uses the public API and the contract unchanged** (names, signatures,
  dataclasses, error classes in `docs/contract.md` are interface, cleared by
  R.1); the integration and the in-flight packages keep compiling;
- rewrites the tests of its layer from the spec vectors (tests classified
  Ported/Exposed in AUDIT.md are replaced, Clean tests stay);
- passes the full verification (ruff, format, mypy --strict, pytest at
  100 % coverage, corpus replay) **and** both provenance scripts;
- works the §5 items for its layer and reports each as done / deferred /
  rejected with the reason; adds the property-based tests, the benchmark
  baseline (protocol layer) and the mutation-test baseline (protocol and
  auth);
- records in its report, per module: inputs read, scan result, and the
  non-vacuity proof for new tests as usual.

Packages that start after R.1 (A.5 onwards) are written clean from the
start and need no R.3 pass, only the gate.

### R.4 History cut-over (aioloxone, owner + one agent, S)

Only when AUDIT.md shows every file Clean and the gate is blocking-green:

1. Quiesce: no runs in flight; every open `wp/*` branch merged or listed.
2. In a fresh clone: `git filter-repo --invert-paths --path legacy/`
   (prunes the 88 legacy-only commits; all later hashes change). Also drop
   `docs/provenance/` scan caches if any slipped in.
3. Rebase or re-create open branches onto the new `main`; rewrite commit
   hashes cited in `docs/rework/reports/*.md` with the filter-repo commit map
   (`.git/filter-repo/commit-map`), committed as one docs commit.
4. Remove: `legacy/README.md` references, the `exclude`/`omit` entries for
   `legacy` in `pyproject.toml`, the "porting reference" text in AGENTS.md,
   skills and prompts README, and the README derivation sentence.
5. `NOTICE`: drop the "derived from PyLoxone" paragraph; per R-D4 keep or
   drop a courtesy line in README ("Thanks to the PyLoxone project by
   Joachim Dehli and contributors, whose years of protocol work informed the
   specification").
6. Owner force-pushes the rewritten `main` to the private
   `smarthomelabs/aioloxone` (the agent guards deny `git push`); every other
   clone and worktree is re-cloned, not pulled.

### R.5 Integration repository (ha-loxone-miniserver, S)

- Amend B.3–B.30 and C.1–C.9 prompts like R.1 did for the library: "Port
  from the fork" → "Specification sources". Entity behaviour the fork had
  (naming, attributes, unique-id shapes) becomes `docs/spec/entities/*.md`
  written by a spec agent, so implementers never open
  `custom_components/loxone`.
- C.1/C.3/C.6 (takeover, adoption, shims) read the legacy `loxone` domain's
  *data* (config entries, entity registry, service/event names): allowed as
  interoperability; implementers work from a spec of the storage layout and
  recorded fixtures, not from the fork's code.
- `LIVE-CHECKS.md` F# entries: restated as facts in the repo's own words
  with their evidence tag; NOTICE "Ported material" paragraph removed or,
  per R-D4, turned into a credit line.
- Add the R.1 scripts (same reference corpus) to this repo's CI.
- No history rewrite needed: the integration history contains no PyLoxone
  source (verified 2026-11-01, 36 commits, all by the owner).

### R.6 Close-out (aioloxone, S)

Final scan of both repos against fork `d266d8e` **and** current upstream
`master`, AUDIT.md marked complete, README/NOTICE final, the "derived"
sentence gone, a CHANGELOG entry under *Unreleased*, and a memo in
`docs/decisions/` recording the method and evidence (useful if anyone ever
asks).

## 5. Improvement mandate ("make it better", R-D1)

The rebuild is the moment to fix what the port carried over and what the
reviews of A.2–A.9 left open. Every R.2 spec and every R.3 run works this
list for its layer; each item ends as **done**, **deferred with reason**, or
**rejected with reason** in the run report.

### 5.1 Behaviour: stop inheriting fork defects

- The spec states the *intended* behaviour; a fork quirk is never a
  requirement. Ported bugs found so far, to fix in the rebuild:
  - an explicit brightness of 0 % falls through to the last level or 100 %
    because the chain uses `or` (`controls/lighting.py:518,550`, REVIEW-A.9
    finding 5; same in fork `colorpickers.py`). Use explicit `None` checks.
  - any similar truthiness shortcut on numeric or string states (`"0"`,
    `0.0`, `""`) — R.2 lists every such rule per control.
- Every rule whose only source is "the fork did it" becomes [I] with a
  live-check entry, or is dropped. R.2 reports the count per layer.

### 5.2 Contract and API (through the contract-review gate only)

Additive v1.x changes are allowed if the owner passes them at a contract
gate, as the A.2 review did; breaking changes are not part of WP-R.

- Async callbacks: type them as `Callable[[X], None | Awaitable[None]]`
  instead of "async by convention" (REVIEW-A.2 finding 3).
- `to_jsonable` rejects `set`/`frozenset` like `bytes`, so payloads are
  deterministic (REVIEW-A.2 finding 4).
- One redaction hook: personal fields (`serial_nr`, `project_name`,
  `location`, user names) are marked in the model, and one function produces
  a shareable payload (REVIEW-A.8 finding 3). This also serves A.15's
  recorder and the integration's diagnostics.

### 5.3 Single source of truth

- Anything stated twice is generated or pinned by a test: the corpus
  loader's expected types from `schema/corpus-v1.json` (REVIEW-A.2 finding
  2); control capability tables in `docs/controls/*.md` from code metadata or
  checked by a doc test, so docs cannot drift from code again (REVIEW-A.9
  findings 1–3: `.AI0` fallback, mood-name matching and 0/100 vs 0/1 claimed
  but not implemented).
- No dead code (REVIEW-A.9 finding 4) — ruff `F`/vulture-style check in the
  gate.

### 5.4 Tests that prove more

- Spec vectors (`docs/spec/vectors/*.json`) are language-neutral and shared
  with the Go client `loxstudio`, as decided with Python (one protocol
  truth, two implementations).
- Property-based tests (`hypothesis`, dev-only) for every decoder/encoder
  pair: framing headers, value/text/daytimer/weather tables, LL replies,
  `cfmt` rendering, firmware strings, uuid wire order — decode(encode(x)) == x
  and "never raises anything but `LoxoneProtocolError` on arbitrary bytes".
- Mutation testing (`mutmut`, dev-only) on `protocol/` and auth as a gate
  with a survival budget the owner sets after the first baseline; this
  automates the manual "reintroduce the defect" proof for the core layers
  (the manual proof stays for everything else).
- Tests that pass vacuously are fixed (REVIEW-A.8 finding 2 pattern: a log
  assertion that also passes with zero records).

### 5.5 Design and performance

- `protocol/` stays sans-I/O. Settle AGENTS.md rule 4 vs logging in
  `protocol/` (REVIEW-A.3 finding 2) one way: either protocol returns
  diagnostics as values and the transport logs them (preferred, keeps the
  layer pure and testable), or the rule names `getLogger(__name__)` as the
  one exception. Owner picks at R.0; default is the first.
- Binary tables decode from a `memoryview` without per-entry copies; a
  `pytest-benchmark` baseline on a synthetic large house (≥ 5,000 states)
  is recorded in R.3 and may not regress afterwards.
- Hygiene from the reviews: untrack `__pycache__` (REVIEW-A.2 finding 5),
  refresh AGENTS.md's repository map and the skill's API reference
  (finding 6), one commit-subject style for the whole repo (REVIEW-A.3
  finding 3).

### 5.6 What "better" does not mean

No new features, controls or platforms inside WP-R; they go to the normal
packages. No change to the integration-facing API beyond §5.2. If an
improvement needs more than its layer's run, it is split out as a follow-up
package with its own prompt rather than stretched into WP-R.

## 6. Out of scope

- Changing the contract, public API or behaviour. WP-R changes provenance,
  not features; behaviour differences found while specifying go to the
  normal backlog.
- The fork `alxzndr/PyLoxone` itself; it stays as it is and keeps its
  Apache-2.0 history.
- Contacting upstream. The owner decides whether and how to tell Joachim
  Dehli (R-D5).

## 7. Owner decisions

| ID | Question | Options | Recommendation |
|---|---|---|---|
| R-D1 | How strict? | strict (Ported + Exposed rebuilt) or light (only Ported) | **Decided 2026-11-01: rebuild everything that came from the port (Ported and Exposed), and make it better while doing so (§5).** |
| R-D2 | In-flight library runs | — | **Overtaken 2026-11-01:** the night run merged A.4, A.5 and A.9–A.12 before the decision. All of them are in R.3's scope. The library queue holds at the A.5 owner gate; the owner opens it only after R.1 is merged, so A.6 onwards are written under the clean-room rules. |
| R-D3 | History | `filter-repo` on the existing repo (keeps the project's own ~56 commits); or a fresh root commit at cut-over (simplest, loses project history) | **filter-repo** — keeps blame for the project's own work, repos are private so the force-push costs nothing yet |
| R-D4 | Credit | keep a courtesy acknowledgement in README; or none | **keep a one-line thanks** — it is free, true, and the community will know the lineage anyway |
| R-D5 | Telling upstream | before cut-over; after 1.0; not at all | **before going public**, in the same message as the "new project" note to Joachim and Dave; avoids it looking like quiet relabelling |

### 7.1 Decisions from the library night report (2026-11-01), folded into WP-R

The night report of 2026-11-01 (`docs/rework/reports/NIGHT-aioloxone-2026-11-01.md`)
raised seven questions. The owner's answers, and where WP-R carries them:

| # | Question | Decision | Carried by |
|---|---|---|---|
| N1 | Kit plugin pairing (`-p no:aioloxone` + root conftest) | Accept as is | — (no change) |
| N2 | B.3 harness: copy `tests/testing/harness.py` or ship one in the kit | **Ship it in `aioloxone.testing`**; the integration imports it, never copies it | R.3 (testing layer), R.5 amends WP-B.3 |
| N3 | Corpus `{hash}` wildcard command matching | Confirm as contract, through the contract gate | R.1 lists it for the gate; R.2 specifies it |
| N4 | `to_jsonable` leaks typed serial/project fields | Redaction hook, in the rebuild rather than A.15/A.16 | §5.2 |
| N5 | AGENTS.md rule 4 vs `getLogger` in `protocol/` | **No logging in `protocol/`**: it returns diagnostics, the transport logs them | §5.5; R.1 rewords rule 4 (owner applies, protected file) |
| N6 | WP-B.10 names `set_timer()`/`automatic()`; the library ships `command_timer`/`command_automatic` | Prompts follow the shipped names | R.5 |
| N7 | Brightness `or`-chain swallows an explicit 0.0 (fork-faithful, LC-A.9-2) | Fix: an explicit 0 % is sent as 0 % | §5.1, R.3 controls run |

Two related facts from the same report go into R.2/R.3: A.4's
known-answer tests were generated in the fork's virtualenv (§5.4 replaces
them with vectors from `openssl`/`hashlib`), and 41 `LC-A.*` plus 9 F#
live checks are drafted and none run — R.2 marks which spec rules depend on
them.

### 7.2 Guard gap found 2026-11-01 (owner, R.0)

`scripts/guard/guard_bash.sh` denies `git push` with
`(^|[;&|[:space:]])git[[:space:]]+push`, which a full path
(`/usr/bin/git push`) does not match; the integration orchestrator pushed
that way after its prompt told it to push `main`. Fix in both repositories
(protected file, owner applies):

- match `git` after `/` too, and `command git`, `env git`, `\git`;
- decide one push policy: either orchestrators may run exactly
  `git push origin main` (fast-forward, no `--force`, no other ref) and the
  guard allows only that, or nobody but the owner pushes and the
  orchestrator prompts say so. Recommendation: allow the exact
  fast-forward push of `main`, deny everything else.

### 7.3 Owner gate after R.2 (decided 2026-11-01)

- **Contract-gate list accepted** with the rulings recorded in
  `docs/provenance/contract-gate.md` § "Owner decisions": CG-1/2/4/6 as
  proposed; CG-3 with mandatory redaction for the A.15 recorder and the
  integration's diagnostics; CG-5 middle route — restate the mentions in
  `errors.py`, corpus `meta.json` and the two fixtures, rebuild the
  *implementation* of `contract.py` with every public signature kept.
- **lxcommunicator is MIT** (`Loxone/lxcommunicator`, checked on GitHub
  2026-11-01): reading it as [X] stays allowed; transcribing it would need
  an MIT notice, so the rule "read, cite, never transcribe" stands.
- **Evidence tags:** `[policy]` and `[S]` fold into `[P]` (this library's
  own decision) in R.6; until then all three are accepted.
- **Order from here:** R.2d (transport spec, testing-kit spec, CG-6
  annotations, the remaining reference maps moved out of the A.6+ prompts)
  → owner applies patch 02b and starts the orchestrator with
  `CLEAN_ROOM=1` → R.3 lanes (`queue/RUN-R.3.md`) → the A.5 owner gate is
  **open** for A.6 once R.3 lanes `protocol`, `auth` and `testing` are
  merged; A.6 onwards run in the same clean-room session.
- The drift list from the R.2 night (the `docs/protocol/auth.md` key-exchange
  claim, the N7 `plan_turn_on` pin, the Meter word exemption) is fixed by the
  R.3 lane that owns the layer.

## 8. Verification (whole WP)

```
uv run scripts/provenance/run_gate.sh --blocking   # refs: pinned fork commit + the reference's current main + legacy/
uv run python scripts/provenance/citations.py src tests
git log --all --oneline -- legacy | wc -l           # 0 after R.4
git log --all --format=%an | sort -u                 # no PyLoxone contributors after R.4
grep -rn -i 'derived from' README.md NOTICE          # nothing after R.4
```

plus every repository's normal gates (ruff, format, mypy --strict, pytest
100 %, integration HA matrix).

## 9. Report (per phase)

What changed and why; per module: classification before, inputs read,
scan result after; commits; non-vacuity evidence for new tests; open [I]
items with live-check ids; anything the spec team could not source except
from fork code (each such item is a decision for the owner: verify live, or
drop the behaviour).

Commit messages carry no AI attribution trailers and no agent-added
`Signed-off-by`, as AGENTS.md rule 11 says.
