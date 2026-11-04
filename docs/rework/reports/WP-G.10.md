# WP-G.10 — report: the contract gate list, spec precedence and the lane map R.3 can run

| | |
|---|---|
| Package | [WP-G.10](../prompts/WP-G.10-contract-gate-and-lanes.md) — contract gate list, spec precedence and the lane map |
| Branch | `wp/G.10-contract-gate-and-lanes`, off `main` at `df26724` |
| Worktree | `.wt/G.10` (the shared checkout and `.wt/main` were not touched) |
| Written | **two new files only**: `docs/spec/README.md`, `docs/spec/contract-pending.md`, plus this report |
| Not written | `docs/contract.md`, `docs/rework/queue/RUN-R.3.md`, `WP-R`, the four pre-spec documents, `LIVE-CHECKS.md`, `docs/provenance/**`, any spec file owned by G.11–G.14, any `src/` or `tests/` file, `uv.lock` — **proposed text for all of those lives in this report** |
| Owner patches | none: nothing this package changes is a protected-file patch. The stale-document and queue edits are owner prose edits, delivered here as paste-ready text |
| Gate ids | `CG-G10-1` … `CG-G10-14`, exactly as named in the package prompt; **no id was renamed, renumbered or added** |
| CHANGELOG | no line: no shipped behaviour and no shipped name changed (spec prose and this report only) |

---

## CG-G10 id deviations

**None.** Every id named in the package prompt (`CG-G10-1` bootstrap,
`CG-G10-2` ordering guarantee 1, `CG-G10-3` structure read + store seam,
`CG-G10-4` secured write, `CG-G10-5` credentials, `CG-G10-6` `PERSONAL_FIELDS`,
`CG-G10-7` token/auth mapping, `CG-G10-8` refusal words, `CG-G10-9`
`token_rights`, `CG-G10-10` `client_uuid`, `CG-G10-11` carried items,
`CG-G10-12` interface conflicts, `CG-G10-13` resolved target, `CG-G10-14` the
"2 or 4" sentence) exists in `docs/spec/contract-pending.md` under the same
number with the same subject. The ids cited by the parallel packages —
G.11 → `CG-G10-7`, `CG-G10-10`; G.12 → `CG-G10-1`, `-3`, `-4`, `-8`; G.13 →
`CG-G10-5`, `-6`, `-12`; G.14 → `CG-G10-4`, `-5`, `-8`, `-13` — all resolve to
the section their prompt expects. Two **content** notes the orchestrator
should know about, neither an id change:

1. `CG-G10-9` also carries **T-32** (the false "no document names the bits"
   claim and the `acquire.200` non-store), because T-32 is the same field and
   splitting it across two ids would give the two parallel lanes two answers.
2. `CG-G10-11` is one section carrying four items, exactly as the prompt's
   "CG-F12-3, -5, -6 and -11 carried over unchanged" asked; its sub-rows are
   keyed by the old ids in a table that names this file on every line.

---

## 1. Audience table 1 — the owner: the gate list

One table in the `docs/provenance/contract-gate.md` shape. **A** = additive
under contract §Versioning (MINOR); **M** = changes a meaning (MAJOR unless
contract v1 is ruled unreleased); **P** = contract prose only. *Add* means the
change only adds; *rule* means the change decides what an existing sentence
means. Full proposed wording is in
[`docs/spec/contract-pending.md`](../../spec/contract-pending.md); the target
column says where the text goes **when the owner rules**, and no agent pastes
it.

| id | proposal | target (on acceptance) | A/M/P | lane that builds it now |
|---|---|---|---|---|
| CG-G10-1 | `connect()` then `start_updates()`; `CONNECTING` between them; first-pass failure edges | `docs/contract.md` §Lifecycle first bullet → two bullets + diagram edges; `MiniserverSession` gains `start_updates()` | **M** — `connect()`'s documented effect shrinks | build the split; `run()` keeps the single call |
| CG-G10-2 | first `CONNECTED` waits for **value + text** only, inside `INITIAL_TABLES_WINDOW` | `docs/contract.md` §Ordering guarantees 1 | **M** — narrows what a consumer may rely on (4 tables → 2) and adds a window that can expire | two tables, one predicate, one window |
| CG-G10-3 | `session.structure` readable after `connect()`; apply → emit → dispatch; `StructureStore.load() -> tuple[bytes, str] \| None`, `save(body, last_modified)` | `docs/contract.md` §Lifecycle construction bullet + `StructureStore` | A (+ one clarifying sentence) | bytes + marker, one shape, both sides |
| CG-G10-4 | `secured_command(cmd, code)` is the only secured write; `command()` on an `isSecured` control raises `LoxoneUnsupportedError(reason="secured-control")` before sending; `LoxoneTimeoutError` row widened to secured-queue expiry | `docs/contract.md` operations table + §Errors two rows | A | refuse before sending, never downgrade |
| CG-G10-5 | five withheld credential names (`lastcode`, `lasttag`, `events`, `nfcLearnResult`, `lastid`); **one** delivery ruling: element-wise `[redacted]`, never raw, `TextStateEvent` included | `docs/contract.md` §Ordering guarantees 5 | A (narrows a leak) | marker, never raw |
| CG-G10-6 | `PERSONAL_FIELDS` **is** SR-7.5's set; `Structure.raw` never serialised; the two always-redact consumers named | `docs/contract.md` §Serialisation | A | SR-7.5 is the set |
| CG-G10-7 | the auth reason→(error, `AuthRequired` reason) table, mirrored from `auth.md` §8.4 (WP-G.11's); `LoxoneTokenError` recorded by the machine, raised only on the token-without-fallback branches | `docs/contract.md` §Errors `LoxoneTokenError` row + §Events `AuthRequired` row | A (clarification; class stays public) | the table, no invented mapping; two rows ⚠ (§9) |
| CG-G10-8 | refusal-word classes: new `LoxoneArgumentError(LoxoneCommandError, ValueError)` for `argument_out_of_range` / `no_such_command`; `not_xml` / `not_an_object` on `LoxoneProtocolError`; configuration word on `LoxoneConnectionError`; `LoxoneUnsupportedError` gains `reason=` keyword | `docs/contract.md` §Errors one row + two clauses | A | the word→class table |
| CG-G10-9 | `token_rights: int \| None`, raw, undecoded, **stored** on the acquire and refresh success rows | `docs/contract.md` §"`TokenData`"; `schema/contract-v1.json` optional property | A | `int \| None`, stored per token |
| CG-G10-10 | `TokenData.client_uuid: str \| None = None`, persisted and round-tripped (alternative: rule it a library constant and strike the field) | `docs/contract.md` §"`TokenData`"; schema optional property | A | persist + round-trip; read through the session, not the constant |
| CG-G10-11 | carried: `fetch_file`, `sys_info`, `MAX_FETCH_BYTES`; `https_status`; minimum-firmware check named (**tuple of integers**, not "dot-separated version tuple"); opt-in `structure_check_interval` **on hold** | `docs/contract.md` operations table + §Lifecycle | A; the last is built by nobody | as carried, `LC-F.12-5` gate stays |
| CG-G10-12 | eleven interface conflicts, one ruling each, default "deprecate, don't remove, in v1" | `docs/provenance/interface/**` regeneration + the contract rows named per line | **mixed**: `analog_value` return type and the mood-id read type are **M**; the rest are A | build the ruling column |
| CG-G10-13 | `session.target` — resolved `host`, `port`, `serial`, `cloud_domain`, frozen, credential-free, personal-data-flagged | `docs/contract.md` §Lifecycle construction bullet | A | build no device hostname from fragments |
| CG-G10-14 | delete the "permission 2 … or 4 … belongs to A.4/A.7" sentence (D7 decided it) | `docs/contract.md` §"`TokenData`" last two sentences | **P** | no code consequence: permission 4, no field |

**Two decisions only the owner can make, surfaced plainly:**

1. Is **contract v1 released**? CG-G10-1, CG-G10-2 and two rows of CG-G10-12
   are MAJOR if yes and merely "the contract catching up with the spec" if no.
   `docs/contract.md`'s own Status line still says *"Nothing in this file is
   implemented yet"*, which is no longer true of the tree — the ruling should
   fix that sentence too (proposed text in §4).
2. Does a credential-bearing uuid deliver **the `[redacted]` marker** or
   **nothing**? CG-G10-5 builds the marker today because it preserves shape
   and arrival order; "nothing at all" is a new event-delivery policy and has
   to be said out loud.

**A third, cheap one:** `CG-G10-9`'s `int | None` should be ruled together
with G.11's `auth.md` §4.1/§4.10 wording fix (the "no document names the bits"
sentence and the two acquire/refresh rows that never store the value). The
contract half and the spec half are one fact.

**Two more, from review round 1 (both inside CG-G10-7, both ⚠ in its
table):** (a) the surface of a dead token whose §4.7 fallback login **failed
or could not run** — `LoxoneTokenError` + `AuthRequired(token-invalid)`
(`auth.md` §8.4, built) vs a connection error with no prompt (this package's
round 0) or the password error word (auth.md §4.7's own bullet, for the
refused branch only); (b) the raised class for `hash-alg-unsupported` —
`LoxoneUnsupportedError` (§8.4, built) vs `LoxoneAuthError` (round 0). Each
interim build and both candidates are stated in the section; §9 has the
side-by-side.

---

## 2. Audience table 2 — the R.3 queue: lane-map corrections, ready to paste

`docs/rework/queue/RUN-R.3.md` is not edited by this package (binding
out-of-scope). These are its rows as they should read. Anchors are content,
not line numbers, so they survive WP-G.1's rebase (G-QUEUE: "RUN-R.3.md is
edited by G.1 and G.10 — run G.10 first, G.1 rebases"; G.1's dispatch-script
work is disjoint from these cells).

### 2.1 A new wave-2 row: `transport` (T-1, closes WP-F.12's Q1)

```
| 2 | `transport` | `src/aioloxone/transport/*` (session, supervisor, addresses, liveness, secured queue) | `tests/transport/*` | `transport.md` (all), `contract.md` §Lifecycle/§Errors, vectors `transport`; implements CG-G10-1/-2/-3/-4/-13 and the §5.7 reads; the `contract` lane (wave 1) owns the protocol/schema half of those names |
```

Wave, not wave 1: it consumes `contract.py`'s protocol and `protocol/auth.py`,
both wave-1 products. Its files are Clean today (`AUDIT.md`:
`src/aioloxone/transport/__init__.py`, Clean, A.6/A.7), so the row is an
**assignment**, not a rebuild: the lane writes new code and the gate measures
`prerewrite` against the tree before R.3, which has none.

### 2.2 Cell edits to existing rows

| row | cell | now reads |
|---|---|---|
| wave 1 `protocol` | *Specs, vectors and notes* | `protocol.md`, vectors `framing`, `tables`, `ll`, `timebase`, `messages` *(the last file lands with WP-G.11's spec commit — do not dispatch before it exists)*. Also: decode from a buffer view without per-entry copies plus the `pytest-benchmark` baseline (§5.5) |
| wave 1 `auth` | *Specs, vectors and notes* | `auth.md`, vectors `crypto`, `auth-commands`, `auth-machine` |
| wave 2 `testing` | *Specs, vectors and notes*, appended | … its replacement is written from the spec: the integration imports it, never copies it. **Dispatch after the `transport` row merges**: `run_harness(client_session=…)` (`testing.md` §8.2/§8.4) needs the rebuilt client session, which no wave-2 row but `transport` builds |
| wave 2 `controls-lighting` | *Specs, vectors and notes*, prepended | `controls/README.md` (shared conventions), then `controls/lighting.md`, `inputs.md`, vectors `controls-lighting-inputs`. … |
| wave 2 `controls-climate` | same position | `controls/README.md`, then `controls/climate.md`, `ventilation.md`, `daytimer.md`, vectors `controls-climate` |
| wave 2 `controls-shading` | same position | `controls/README.md`, then `controls/shading.md`, `access-security.md`, `intercom.md`, `irrigation.md`, vectors `controls-shading-security-intercom`, `controls-irrigation` |
| wave 2 `controls-energy` | same position | `controls/README.md`, then `controls/energy.md`, `audio.md`, `weather.md`, `system.md`, vectors `controls-energy-audio-weather-system` |

### 2.3 Two queue lines that follow from 2.1

* the lane-name list under "Lane setup" (`LANE=<lane>  # fixtures | protocol | auth | …`)
  gains `transport`;
* `docs/spec/README.md` §2 is now the file that says which vector pins which
  module, so the runbook's "Specs, vectors and notes" cells and README §2 must
  be changed together — the orphan check in README §2.3 is the mechanical
  proof that they still agree.

`tests/provenance/test_r3_lanes.py` (the Ported/Exposed single-owner test,
finding L-4) is unaffected — measured, not assumed: `uv run --no-sync pytest
tests/provenance/test_r3_lanes.py -q` → **4 passed** on this branch, because
`src/aioloxone/transport/*` is Clean, `controls/README.md` and
`controls/irrigation.md` are prose, and `controls-irrigation.json` is a
vector, not a source path. **A reviewer must re-run it after pasting the
rows** — it is the guard against a second row claiming the same file, and
`controls/README.md` is then named by five rows deliberately (it is a spec,
not an owned path).

### 2.4 Alternative if the owner prefers no new row

Say so in one line in the runbook and give `src/aioloxone/transport/` to the
wave-3 continuation of A.6/A.7; then every CG item whose "lane that builds it
now" cell says `transport` needs a named owner, and `testing` cannot dispatch
at all in wave 2 (there would be no client session for the harness). The
proposed row is the cheaper of the two.

---

## 3. Audience table 3 — the owner: taking the pre-spec documents off the allow-list

`docs/protocol/`, `docs/controls/`, `docs/structure.md` and
`docs/testing/fake-miniserver.md` still teach bugs the spec fixed and still
carry old-project citations, including a derived formula quoted **with its
source path** (`docs/protocol/framing.md:98`). Examples re-read on this
branch: `framing.md:139` "Text messages carry no header"; `climate.md:31-34`
the 112 split with a fork label; `shading.md:25` `AWNING` in the `CoverKind`
list; `inputs.md:15-16` the −1 sentinel as a general rule;
`fake-miniserver.md:71-85` the structure served over HTTP.

Four steps, in this order. None of them is an owner patch under
`docs/provenance/owner-patches/` (these are ordinary prose files, not
protected ones), and none is applied by this package.

| # | step | exact text |
|---|---|---|
| 1 | **WP-R §3, the implementation row** (`docs/rework/prompts/WP-R-clean-room-rewrite.md:108`): drop the two pre-spec directories, add the two new spec files | the "May read" cell becomes: ``docs/spec/` (all of it, including `docs/spec/README.md` and `docs/spec/contract-pending.md`), `docs/contract.md`, `docs/rework/research/` (in-repo copies), Loxone PDFs, the RE notes allow-list, live-check documents, `schema/`, `tests/corpus/`` — i.e. delete ``docs/protocol/``, `docs/controls/` from that cell. `docs/structure.md` and `docs/testing/` were never in the cell and need no removal; they are covered by step 2's banner and by `docs/spec/README.md` P-3. |
| 2 | **Banner each of the four sets, in place** (owner commit, one message, no file moves in this step) | first lines under each title: `> **Non-normative history (2026-11-03, WP-G.10).** Superseded by \`docs/spec/\` — see \`docs/spec/README.md\` §1 P-3. It states defects the spec fixes and cites a source a clean-room implementer must not read. An implementer takes no rule from this file.` Apply to: `docs/protocol/framing.md`, `docs/protocol/auth.md`, every `docs/controls/*.md`, `docs/structure.md`, `docs/testing/fake-miniserver.md`. |
| 3 | **Fix the one live contract link to them** (`docs/contract.md:25`) | `(`aioloxone.structure.Structure`, delivered by A.8 — see` → `docs/spec/structure.md`, SR-1 and SR-3)` — the target exists; nothing else in the sentence changes. |
| 4 | **Only after every R.3 lane that could still be told to read them has merged: move them** `docs/history/pre-spec/`, and let the moving commit's message name the reason (contradictions + citations). Moving them re-points `fake-miniserver.md`'s doc-test sync target (`testing.md` §10) — that is a `testing` lane decision in R.4, not a step to take before the lanes run. |

Why banner-in-place first and the move last: the allow-list is **prose**
(not a guard rule — verified: `grep` over `scripts/guard/`,
`.claude/settings.json`, `opencode.json`, `.opencode/plugins/guard.ts` finds
no rule naming any of these four paths), so a path move before the lanes run
buys nothing and breaks one doc-test sync; the banner plus step 1 is what
actually removes the instruction.

---

## 4. Other proposed text outside `docs/spec/` (proposals only, nothing applied)

**`docs/contract.md` Status line** (`docs/contract.md:10-12`) — the sentence
"Nothing in this file is implemented yet: implementations arrive with A.3–A.7"
is now false of the tree and is the premise of two MAJOR/additive rulings:

```
Status: **contract v1** (`aioloxone.contract.CONTRACT_VERSION == 1`), written
by work package [A.2](../rework/prompts/WP-A.2-session-contract.md). The
implementation packages A.3–A.8 have since landed, so the shapes below are
implemented; the open contract questions are listed as interim rules in
[`docs/spec/contract-pending.md`](spec/contract-pending.md), which binds an
implementer until the owner rules (see `docs/spec/README.md` §1). Whether
contract **v1 counts as released** is an owner ruling: it decides whether the
items marked "meaning change" there are MAJOR or corrections.
```

**`docs/contract.md` pointer to the gate list** — one sentence appended to the
§Decisions heading, so the file admits it has open items: `Two later gate
lists are pending this owner's ruling: the CG list in`
`docs/provenance/contract-gate.md` *(ruled 2026-11-01)* `and`
`docs/spec/contract-pending.md` *(CG-G10-1 … -14, unruled)*.

**Interface snapshot regeneration** — after the CG-G10-12 ruling, in
`.wt/main`, by the owner:

```bash
uv run python scripts/provenance/interface_snapshot.py --write
git diff -- docs/provenance/interface          # this diff IS the review of the ruling
uv run python scripts/provenance/interface_snapshot.py --check   # must then say current
```

Regenerating before the ruling is the failure mode RUN-R.3 step 4 is written
to catch (`--check` drift = "a public signature moved without a contract
ruling"). A **lane never regenerates the snapshot**; the naming of that rule is
in `docs/spec/README.md` P-4 and CG-G10-12's interim rule.

**`docs/provenance/contract-gate.md`** — when the owner rules, the CG-G10
table in §1 is the shape to append under "Owner decisions", with the same
two-column ruling style as CG-1…CG-6.

**`LIVE-CHECKS.md`** — nothing appended, per this package's rules: it adds no
protocol claim about a device. The live checks its items lean on already exist
(`LC-F.12-5` for the CG-G10-11 device-file reads, `LC-F.12-4` for the
on-hold interval, `LC-A.5-2` for CG-G10-2's window, `LC-A.2-1` for the 477
member in CG-G10-7's table).

---

## 5. Findings: disposition

| finding | disposition | where it lives |
|---|---|---|
| T-1, T-2, T-3 (lane gaps: no `transport` row; `auth-machine` unowned; irrigation and `controls/README.md` unowned; harness needs a session no lane builds) | §2.1 adds the `transport` row, §2.2 fixes the five cells, README §2 records the same mapping normatively | §2, `docs/spec/README.md` §2 |
| T-4 (interface snapshot vs spec, and `interface_check.py` failing on it) | CG-G10-12: one ruling per name, each stated to *be* the snapshot-regeneration ruling; regeneration steps for the owner in §4 | `contract-pending.md` CG-G10-12, §4 |
| T-5 (pre-spec documents on the allow-list, contradictions + old-project citations) | `README.md` P-3 (non-normative, never a rule source) + the four de-listing steps | `README.md` P-3, §3 |
| T-8, T-9, T-10, T-12 (CG-F12-1/-10/-7/-2 unapplied and contradicting the contract; -7's seam shape vs `transport.md` §3.4) | CG-G10-1, -2, -3, -4. The seam has **one** shape (`tuple[bytes, str] | None`), matching `transport.md` §3.4; CG-F12-1 is marked a meaning change, not additive | `contract-pending.md` §CG-G10-1…-4 |
| T-11, T-45 (credential lists of five/three/four; "never leaves" vs "redacted value"; `PERSONAL_FIELDS` narrower than SR-7.5) | CG-G10-5 (five names, one delivery ruling incl. `TextStateEvent`), CG-G10-6 (`PERSONAL_FIELDS` **is** SR-7.5; `Structure.raw` never serialised; two always-redact consumers) | `contract-pending.md` §CG-G10-5, -6 |
| T-13 (no class for refusal words or configuration errors) | CG-G10-8: one word→class table, `LoxoneArgumentError` additive, `LoxoneUnsupportedError` gains `reason=`, protocol/configuration words get their existing class | `contract-pending.md` §CG-G10-8 |
| T-14 (`LoxoneTokenError` → reauth vs internal token death; unmapped auth reasons) | CG-G10-7: internal/diagnostic only, `AUTH_REQUIRED` closed at three reasons, the full reason→(error, reason) table over `auth.md` §4.10's words | `contract-pending.md` §CG-G10-7 |
| T-21 (spec pointers to `CG-F12-n` text a lane may not read) | the Old-id map inside `contract-pending.md`, every line naming that file; and the pointer hand-off for G.11–G.14 in §6 | `contract-pending.md` §"Old-id map", §6 |
| T-32 (`tokenRights`: bits *are* named as a bitmap; type; `acquire.200` never stores it) | carried by CG-G10-9 (type `int | None`, [D] citation corrected, "stored on the acquire and refresh success rows"); the `auth.md` wording half is handed to G.11 | `contract-pending.md` §CG-G10-9, §6 |
| T-33 (client uuid persisted per `auth.md`, no field, `additionalProperties: false`) | CG-G10-10 with the stated alternative ("rule it a library constant") and the reason the field is the reversible choice | `contract-pending.md` §CG-G10-10 |
| T-50 (intercom stream host built with `.com` while the transport adopts `.cn`) | CG-G10-13 `session.target` + "build no device hostname from fragments"; G.14 wires the builder and the `.cn` vector | `contract-pending.md` §CG-G10-13 |
| T-71 (contract.md:147-148's stale "2 or 4") | CG-G10-14, prose-only, proposed replacement text | `contract-pending.md` §CG-G10-14 |
| T-75 (bootstrap diagram has no first-pass failure edges) | CG-G10-1's proposed bullets state both edges; interim rule 4 | `contract-pending.md` §CG-G10-1 |
| T-80 (vector failure conventions) | `README.md` §3: one failure shape, `errors` inside `expect`, `current` is prose and retired after R.3, language-neutral words | `README.md` §3 |

**Not in scope here, and where it went instead:** T-34…T-44, T-46…T-49,
T-51…T-70, T-72…T-74, T-76…T-79 belong to G.11/G.12/G.13/G.14's spec files;
this package touched none of those files.

---

## 6. Cross-package hand-offs (files this package may not edit)

**Pointer rewrite, one rule for all four packages.** In `docs/spec/**`, write
a pending-contract pointer as:

```
contract pending gate item CG-G10-<n> — see docs/spec/contract-pending.md
```

`grep -rn 'CG-F12' docs/spec` must then print only lines that also name
`docs/spec/contract-pending.md`. The residual this package found, and the
item each becomes:

| file:line | old pointer | becomes | owner |
|---|---|---|---|
| `docs/spec/transport.md:317` | `gate item CG-F12-7` | `CG-G10-3` (seam shape: `tuple[bytes, str] | None`) | G.12 |
| `docs/spec/transport.md:372` | `gate item CG-F12-10` | `CG-G10-2` | G.12 |
| `docs/spec/transport.md:438` | `pending gate item CG-F12-1` | `CG-G10-1` | G.12 |
| `docs/spec/transport.md:531-532` | `gate items CG-F12-2 … CG-F12-6` | `CG-G10-4` (`secured_command`), `CG-G10-11` (the four carried reads/values) | G.12 |
| `docs/spec/transport.md:547-548` | `that list is CG-F12-2 … beyond CG-F12-3/4/5` | `CG-G10-4` and `CG-G10-11` | G.12 |
| `docs/spec/transport.md:708` | `CG-F12-11` | `CG-G10-11` (on hold) | G.12 |
| `docs/spec/transport.md:764` | `CG-F12-10 by WP-F.12` | `CG-G10-2` | G.12 |
| `docs/spec/structure.md:868` | `gate item CG-F12-8` | `CG-G10-5` — and the sentence's four-name list must become five (`nfcLearnResult`) | G.13 |
| `docs/spec/structure.md:900` | `gate item CG-F12-9` | `CG-G10-6` | G.13 |
| `docs/spec/vectors/*.json` (`note` fields naming the old round) | no action | leave as provenance; a `note` is not a pointer | — |

**Spec content half-items this package deliberately left in another file's
hands** (each is a *rule* in a file it does not own):

* **G.11** — `auth.md` §4.1/§4.10: replace "no document names the bits" with
  the [D] bitmap citation and store `tokenRights` in `acquire.200` /
  `refreshing.200` (CG-G10-9); the client-identity wording that says the
  identity is "persisted next to the token record" must agree with
  CG-G10-10's field; add `vectors/messages.json` and README §2.1's new group
  row in the same commit.
* **G.12** — `transport.md` §3.4's store seam already matches CG-G10-3;
  §3.7 must say who starts the supervisor (CG-G10-1) and §4/§5 must make
  `secured_command` the only secured write with `command()` refusing
  (CG-G10-4); configuration words name CG-G10-8's class.
* **G.13** — `structure.md` SR-7.1's five-name list and SR-7.2's `[redacted]`
  marker (CG-G10-5), SR-7.5 as the single `PERSONAL_FIELDS` and the
  `Structure.raw` non-serialisation rule (CG-G10-6), `default_rating` kept and
  `user_rights: int | tuple[str, ...]` (CG-G10-12), and the `structure-*`
  vector edits for `MiniserverType.UNKNOWN`.
* **G.14** — `controls/README.md`: the refusal-word table per CG-G10-8, the
  secured-write refusal per CG-G10-4, and the intercom stream URL built from
  `session.target` + `transport.md` §2.6's `dyndns_hostname` with the adopted
  domain (CG-G10-13) plus a `.cn` vector.

**Merge note for the orchestrator.** All four parallel packages were told
CG-G10-1…-14 exist with these subjects (their prompts cite them). If G.11–G.14
cite a `CG-G10-*` id whose *subject* does not match §1 of this report, that is
a divergence to reconcile at merge, not a rename: the ids are stable, the
sections are the ones G.10's prompt named.

---

## 7. Verification

Every command run in `.wt/G.10` (own worktree), with `uv.lock` restored before
each status check and never committed; `prek install` deliberately not run
(shared hooks directory).

| check | command | result |
|---|---|---|
| citation lint over `docs/spec` | `uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only` | `citations: 0 hit(s) in 0 file(s) under docs/spec` / `no citations found`, exit 0. The `0 file(s)` is the script's **hit**-file count, not a scan count — proven non-vacuous: a temporary `docs/spec/.probe-tmp.md` containing `see helpers.py:392 and the fork` produced `2 hit(s) in 1 file(s)` from the same command, and was deleted (mirrors WP-F.12 §8's identical reading) |
| every vector file in the module map, exactly once | the §2.3 one-liner of `docs/spec/README.md` | `files named in 2.1: 20` · `vectors on disk: 20` · `unmapped: []` · `named but absent: []` · `named twice: []` |
| old gate ids resolve | `grep -rn 'CG-F12' docs/spec \| grep -v 'contract-pending\.md'` | 11 lines, all in `docs/spec/transport.md` and `docs/spec/structure.md` — the pointers G.12/G.13 own (§6). The two files this package wrote are **clean of the filter**: `grep -rn 'CG-F12' docs/spec/README.md docs/spec/contract-pending.md \| grep -v 'contract-pending\.md'` prints nothing (exit 1), i.e. every old-id mention in them names `docs/spec/contract-pending.md` on the same line — including the header line of CG-G10-1, which wraps but carries the file name on the grep line itself |
| each interim rule names one behaviour | read-through check of all 14 sections | pass: every "Interim rule (binding today)" is a numbered list of single-behaviour statements; the three places with a genuine owner choice (CG-G10-5 marker-vs-nothing, CG-G10-10 field-vs-constant, CG-G10-12 per-name ruling) state which one to **build** today and which one the owner may strike |
| nothing outside the two new spec files changed | `git diff main --stat -- docs/contract.md docs/rework docs/provenance` | **empty** (exit 0) — measured with this report written but **before** its own commit; after committing the report the only paths in that range are `docs/rework/reports/WP-G.10.md` (this file, a permitted deliverable) and nothing else: `git diff main --name-only -- docs/contract.md docs/provenance` stays empty and `… -- docs/rework` lists exactly `docs/rework/reports/WP-G.10.md` |
| write scope | `git diff main --name-only` | `docs/spec/README.md`, `docs/spec/contract-pending.md`, `docs/rework/reports/WP-G.10.md` |
| suite | `uv run --no-sync pytest` | **1828 passed** on the final tip (every run on this branch printed 1828; durations 34.98 s / 39.70 s / 39.84 s / 37.61 s across the runs) — the count `main` carries (WP-F.5's +16 over the 1812 of the WP-F.12 round); this branch adds no test and removes no behaviour, so there is no drift to explain |
| lane-coverage test the new rows could have disturbed | `uv run --no-sync pytest tests/provenance/test_r3_lanes.py -q` | **4 passed in 1.03 s** |
| hooks | `uv run --no-sync prek run --all-files` | **all 17 hooks Passed** (yaml/json/toml, symlinks, large files, private key, EOF, whitespace, ruff check, ruff format, gitleaks, mypy --strict, protected files, agent-file sync, agent meta test, provenance gate report-only, fast pytest) |
| commit hygiene | `git log main..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | **empty** |
| `uv.lock` | `git checkout -- uv.lock` before every status check; `uv sync` run once at dispatch, everything after with `--no-sync` | `uv.lock` in no commit of this branch; `git status --short` prints **nothing** on the final tip |
| provenance gate, branch-scoped (the form a reviewer measures) | `git ls-files -- docs/spec/README.md docs/spec/contract-pending.md > .r3-targets && PROVENANCE_JSON_DIR="$TMPDIR/gate-g10" uv run --no-sync scripts/provenance/run_gate.sh --blocking --targets-file .r3-targets` | exit 0, summary verbatim: `scan similarity: skipped, flagged -` / `scan citations: ran, flagged 0` (no `prerewrite` line: `--prerewrite <rev>` was not passed, this branch rewrites nothing). Stated plainly, WP-F.12's precedent: a skip is not a pass — the target list holds no Python file, so the token scan had nothing to judge; the scan that means something here (citations over the two prose files) **ran** with 0 hits |

---

## 8. Reviewer: how to falsify this package

* **Precedence is real, not decorative.** Revert `README.md` P-3's "never
  takes a rule from them" and `docs/protocol/framing.md:139` ("Text messages
  carry no header") is again a rule a lane can quote against
  `protocol.md` §3.2 — that contradiction is the defect.
* **The orphan check bites.** Add `docs/spec/vectors/zzz.json` and run README
  §2.3's one-liner: it prints `unmapped: ['zzz.json']`. Add the same file to
  two §2.1 rows and it prints `named twice: ['zzz.json']`.
* **The gate list is not a copy of the old draft.** `CG-G10-9` disagrees with
  the previous round on the *type* (`int | None`, not `str | None`) and on the
  [D] citation; `CG-G10-3` disagrees on the **seam shape**
  (`tuple[bytes, str] | None`, not `str`) against `transport.md` §3.4;
  `CG-G10-5` adds the fifth name; `CG-G10-1`/`-2` are marked **meaning
  changes** where the draft claimed MINOR. Reverting any of those four
  re-creates a contradiction the review listed (T-9, T-10, T-11, T-8).
* **Scope discipline.** `git diff main -- docs/contract.md docs/provenance`
  must be empty and `-- docs/rework` must list exactly one file: this report.
* **Ids are stable.** Every `CG-G10-<n>` a parallel package cites resolves to
  the section its prompt expected (§"CG-G10 id deviations" at the top).

---

## 9. Review round 1 (REVIEW-G.10 at `68720e1`, verdict MERGE-CANDIDATE)

Fixed as one delta commit on top of `f7d1176`; no existing commit rewritten.
Scope stayed exactly the three permitted files.

### R-1 — CG-G10-7 vs G.11's `auth.md` §8.4 (the content clash)

Resolution: **`auth.md` §8.4 is the owning mapping** (it is T-14's deliverable
and says the gate may adopt it verbatim); `contract-pending.md` CG-G10-7 is
rewritten as the contract-side mirror and now answers every row the same way.
`auth.md` is G.11's file and was **not touched** by this package (still
byte-identical to `main`). Where §8.4 and this package's round-0 draft
genuinely conflict, the row states **one** interim behaviour — the more
defensive one (never a reauth prompt for a device/network fact; never a dead
session with no prompt when a credential is really needed) — marked **⚠
awaiting owner ruling — final class/reason may change under CG-G10-7**,
naming both candidates. Tie-break rule, stated in the section: never a
reauthentication prompt for a fact about the device or the network, and never
a dead session with no prompt at all when a credential really is needed.

Row by row — G.11 §8.4 (branch `wp/G.11-protocol-and-auth` at `ffde9cf`) vs
the final CG-G10-7 interim table:

| machine reason | `auth.md` §8.4 (G.11, owning) | CG-G10-7 interim (built) | state |
|---|---|---|---|
| `credentials-rejected` | `LoxoneInvalidCredentialsError` / `invalid-credentials` | same + `reason=` keyword (CG-G10-8's widening) | agree |
| `token-invalid` | success → nothing; **failed or absent** → `LoxoneTokenError` / `token-invalid` | four-branch fallback table, same surface; refused and could-not-run branches each **⚠** (candidates: round-0 no-prompt connection error; §4.7's own password word for the refused branch) | ⚠ surface identical to §8.4, word/class of the refused branch awaits the owner |
| `user-blocked` (4003) | `LoxoneUserBlockedError` / `user-blocked` | same | agree |
| `user-disabled` (4006; LL 423, T-31) | `LoxoneUserDisabledError` / `user-disabled` | same | agree |
| `token-rights-denied` (403 `getjwt`) | `LoxoneAuthError` / **none** | same + `reason=` | agree |
| `hash-alg-unsupported` | `LoxoneUnsupportedError` / **none** | same + `reason=` **⚠** (round 0 said `LoxoneAuthError`) | ⚠ built as §8.4; raised class awaits the owner |
| `public-key-stale` | `LoxoneConnectionError` per pass; repair flow at `PUBLIC_KEY_FAILURE_LIMIT` / **none** | same / **none**; transient note: merged §4.10 + vector `am-keyexchange.401` still tag `auth` until G.11 merges (its tree already says `connection`) | agree with §8.4 (transient vs *merged* tree, documented, cannot fork a lane) |
| `keyexchange-rejected`, `key-request-rejected`, `token-command-refused`, `token-acquisition-refused`, `auth-deadline` | `LoxoneConnectionError` / **none** | same + `reason=` | agree |
| `token-refresh-failed` (connection kind) | `LoxoneConnectionError`, `RECONNECTING` / **none** | same + `reason=` | agree |
| `timeout` | `LoxoneTimeoutError` / **none** | same | agree |
| `connection-lost` | `LoxoneConnectionError` / **none** | same | agree |
| `reply-in-wrong-state` | nothing raised, diagnostic only / **none** | same | agree |
| `salt-rejected`, `salt-unusable` | `LoxoneCommandRejected` on the entry's future / **none** | same | agree |
| wrong visualisation password (500 on `ios`) | `LoxoneSecuredCodeError` / **none** | same | agree |

The `AuthRequired` vocabulary stays contract v1's four values; "close it at
three" is recorded as **owner option B** in the section (the schema field is
a free string with a described vocabulary, so it is prose, not a schema
break). `AGENTS.md`'s never-kill rule restated unchanged. No CG id renamed,
renumbered or added.

### R-3…R-6 — cheap correctness fixes (all applied)

| finding | disposition |
|---|---|
| R-3 (V-2 "six cases") | `docs/spec/README.md` §3's V-2 now says **seven**: six top-level `error` (`ctl-cl-019`, `ctl-en-008`, `ctl-au-008`, `ctl-sy-010`, `ctl-sy-012`, `ctl-lt-025`) plus `ctl-ir-007`'s top-level `errors` **beside** `expect` — recount verified by script over `docs/spec/vectors/*.json` |
| R-4 (Old-id map scope claim false) | the scope sentence now says the old ids appear "only in this subsection **and in lines that name this file**", and the CG-G10-1 header no longer cites a bare old id (it points to the map's first row); `grep -n 'CG-F12' docs/spec/contract-pending.md \| grep -v 'contract-pending\.md'` prints nothing |
| R-5 (wrong anchor on `public-key-stale`) | the anchor is `auth.md` §2.5–§2.6, verified against both trees (main has §2.6 at :150; G.11's re-fetch/limit discussion is §2.6); §4.4a appears in the section **only** as the explicit "unrelated rule" contrast — the re-fetch-next-pass claim was never §4.4a's |
| R-6 (CG-G10-6 says CG-3 "created" the module) | reworded: CG-3 **accepted** 2026-11-01 and named the module; the module is **not built** — `git grep -n 'PERSONAL_FIELDS' main -- src` is empty — the R.3 `contract` lane creates it (`RUN-R.3.md` contract row; README §2.2 marks it *(new)*) |

### R-2, R-7, R-8 — deferred (not this package's files)

* **R-2** — G.11 ships `docs/spec/vectors/messages.json` with no
  `docs/spec/README.md` §2.1 row, so the **merged** orphan check prints
  `unmapped: ['messages.json']`. Deferred to the orchestrator's merge
  follow-up; G.11's §2.1 row is exactly the hand-off §6 already demands of
  G.11 ("add `vectors/messages.json` and README §2.1's new group row in the
  same commit").
* **R-7** — `docs/spec/controls/README.md`'s §Vectors still teaches the
  top-level `error` spelling that README §3 retires. G.14's file; queued
  with the §6 G.14 hand-off.
* **R-8** — this report's "CG-G10 id deviations" list omitted G.11's
  `CG-G10-9` citation (`auth.md` §9.2 cites the gate for `token_rights`).
  Record-only here; the deviation list belongs to this package's own
  deliverable round and G.11's citation matches §1's subject, so nothing
  diverges. Folded into G.14/merge-follow-up reporting.

### Round-1 verification

All run in `.wt/G.10` after the delta commit, `uv.lock` restored before each
status check (`git checkout -- uv.lock`), everything under `uv run --no-sync`:

| check | command | exact result |
|---|---|---|
| citation lint | `uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only` | `citations: 0 hit(s) in 0 file(s) under docs/spec` / `no citations found`, exit 0 (an earlier draft of the new note tripped this on the term `fork`; the heading now reads "cannot split the lanes") |
| orphan check | README §2.3 one-liner, verbatim | `files named in 2.1: 20` · `vectors on disk: 20` · `unmapped: []` · `named but absent: []` · `named twice: []` |
| write scope | `git diff df26724..HEAD --name-only` | exactly `docs/rework/reports/WP-G.10.md`, `docs/spec/README.md`, `docs/spec/contract-pending.md` |
| protected paths | `git diff df26724..HEAD -- docs/contract.md docs/provenance` | empty |
| old-id filter | `grep -n 'CG-F12' docs/spec/contract-pending.md \| grep -v 'contract-pending\.md'` | nothing (exit 1) — R-4 holds |
| table cross-check | script over the two §8.4/CG-G10-7 tables | 14 rows ↔ 14 rows, reason-key lists **identical** (`True`); raised-error and `AuthRequired` columns agree on all 13 concrete rows; the only differing row is `token-invalid`, which defers to the branch table — whose surface (`failed or absent` → `LoxoneTokenError` + `token-invalid`) is §8.4's verbatim |
| suite | `uv run --no-sync pytest -q` | **1828 passed in 35.32s** |
| hooks | `uv run --no-sync prek run --all-files` | **all 17 hooks Passed** |
| trailers | `git log df26724..HEAD --format=%B \| grep -iE 'co-authored-by\|assisted-by\|signed-off-by'` | empty (exit 1) |
| worktree | `git status --short` after `git checkout -- uv.lock` | clean |

Not merged, per the package rules: `wp/G.10-contract-gate-and-lanes` is left
for review with `docs/rework/queue/REVIEW-template.md`.
