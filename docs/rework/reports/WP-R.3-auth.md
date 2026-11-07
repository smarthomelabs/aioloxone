# WP-R.3 lane report — `auth`

Lane branch `wp/R.3-auth` in the lane checkout `~/r3-lanes/auth`. Row files:
`src/aioloxone/protocol/{auth,commands,crypto}.py` and
`tests/protocol/test_{auth,commands,crypto}.py` — exactly `LANE.json:targets`.

## 0. Verdict

| Check | Result |
|---|---|
| Lane tests | `293 passed, 3 skipped` (3 skips = foreign lane stubs, §9 below) |
| Coverage of the three row modules | **100.00 %** each, 0 missing lines, 0 partial branches |
| Interface snapshots | **PASS** — all committed members present, signatures match; all ten `docs/provenance/interface/aioloxone/protocol/*.pyi` hashes still equal `LANE.json`'s pinned SHA-256 |
| `@` citations in the six row files | **763 citations, 0 unresolved** against `docs/spec/auth.md` + `docs/spec/protocol.md` |
| Defect sweep (non-vacuity) | 37 defects seeded, **35 caught**, 1 equivalent, 1 anchor no longer present |
| Mutation testing | 1413 mutants: **1272 killed + 5 killed by timeout, 136 survived, 0 untested** |
| Provenance gate (`run_gate.sh`) | **BLOCKED — script absent from the lane checkout** (§7) |
| Integration smoke | **BLOCKED: integration smoke** (§8) |
| Working tree | only `.coverage`, `coverage.json`, `__pycache__/` untracked; none committed |

## 1. Preflight and clean-room compliance

```
$R3_REMOVAL (contents of .r3-removal) = a46acc88f170b70412535ef1a1555d3642e8420b
$R3_FORBIDDEN_SHA256                  = a62e42fd29396a99aee97883113cf77f69f3c842119280eff5d27c8e3a5649f4
sha256 of .r3-forbidden               = a62e42fd29396a99aee97883113cf77f69f3c842119280eff5d27c8e3a5649f4   -> MATCH (84 lines)
$R3_PREREWRITE                        = 7de6aed
LANE.json base_sha / base_ref          = 4f8feae40cfb73de8848c1c27667800af66b35c2 / main
```

* The branch holds **exactly the one removal commit `a46acc8` plus this lane's own
  work** and nothing else: `git log --oneline a46acc8..HEAD` lists the nine work
  commits of §2 plus the commit that adds this report, and
  `git diff --stat a46acc8 HEAD -- src tests` touches only the six row files.
* **The files named in `.r3-forbidden` were never opened** — not read, not grepped,
  not listed, not diffed. Everything in §3–§6 was written from `docs/spec/auth.md`,
  `docs/spec/protocol.md`, `docs/spec/vectors/*.json`, the committed interface
  snapshots and `AGENTS.md`.
* `CLEAN_ROOM=1` for the whole run; the guard's denial of `@R3_DENY_ROOT@` paths was
  treated as a stop signal, never as a thing to route around.
* The **pre-rewrite blobs (`$R3_PREREWRITE=7de6aed`) were not opened either**: that
  code is what `a46acc8` deleted and what the similarity gate compares against;
  reading it would be the contamination the gate exists to catch. Similarity numbers
  therefore belong to the gate (§7), not to this report.
* No secret appears in code, tests, docs or commit text. The `gitleaks` hook passes
  on all files (`Detect hardcoded secrets...Passed`); the JWT-shaped strings in the
  fixtures are the placeholder literals the spec's vectors use, and the one test that
  could echo a key asserts the key never reaches a `repr`.

## 2. Commits (nine work commits, no AI trailers, no `Signed-off-by`)

```
4650b35 tests: keep the close code that the policy is read from
3373122 tests: say what a stored token was stored as
4b87007 tests: name the code every failure came from, and the sentence with it
86936d6 tests: assert what a reloaded token carries besides its text
6420303 tests: pin the code a failure came from and the streak a streak clears
a71203a tests: pin the auth layer to its vectors, then to properties
7d01360 protocol: rebuild the auth state machine from the §4.10 table
61da964 protocol: rebuild the auth command builders and reply routing
2e8c954 protocol: read encrypted replies the way §7.7 reads them
```

Diff vs the removal commit: `+6699 / −124` over the six row files
(`auth.py` 1378, `commands.py` 661, `crypto.py` 609, `test_auth.py` 2750,
`test_commands.py` 629, `test_crypto.py` 796 changed lines). No other path is
touched — `LIVE-CHECKS.md` and `CHANGELOG.md` included: neither is a lane file in
`LANE.json`, so the CHANGELOG text is offered in §11 instead of committed here.

## 3. Spec coverage

Vectors are loaded **as data**, one parametrised case per `id`, none renamed away:

| Vector file | Cases | Driver |
|---|---|---|
| `docs/spec/vectors/crypto.json` | 23 | `test_crypto.py::test_crypto_vector` |
| `docs/spec/vectors/auth-commands.json` | 36 | `test_commands.py::test_command_vector` |
| `docs/spec/vectors/auth-machine.json` | 72 | `test_auth.py::test_transition_vector` |

* **§4.10 table cross-check**: `test_auth.py` parses the §4.10 transition table out of
  `docs/spec/auth.md`, maps every vector's `source` to a row id, and fails if a vector
  cites a row that does not exist or if a row id in the table is absent from the
  vectors. A new word in the vectors' `actions` vocabulary also fails: each entry kind
  (`send`, `retry_command_once`, `fail`, `emit`, `emit_if_token_text_changed`,
  `diagnostic`, `record_error`, `drop_token`, `discard_token`, `count_refresh_failure`,
  `count_public_key_failure`, `reset_refresh_failures`, `repair_hint`, …) needs a
  handler.
* **Property tests**: 8 `@given` tests — command-path/uuid round-trips and redaction
  (`test_commands.py`), padding acceptance and encrypt/decrypt round-trip
  (`test_crypto.py`), machine invariants (never a secret in `repr`, one `Send` per
  command, no exception escapes the machine, `refresh_delay` bounds) in `test_auth.py`.
* **Citations**: 763 `§` references in the six row files, 0 unresolved
  (`/tmp/cites.py`, re-run at HEAD): every one resolves to a numbered subsection of
  `auth.md` or `protocol.md`, or to the live-run record sections `§11`/`§12` that the
  spec itself cites. Fabricated anchors found in earlier drafts (`§3.3`, `§2.7`,
  `§7.3a`) were removed together with the behaviour they invented (§10).
* Evidence tags `[D] [O] [R] [X] [I]` are carried in the docstrings; every `[I]`
  claim names the helper it belongs to.

## 4. Gate commands, verbatim

The orchestrator's named list, with exactly what the lane sandbox produced.

```
$ uv run pytest tests/protocol/test_auth.py tests/protocol/test_commands.py tests/protocol/test_crypto.py -q
  → could not run: uv re-syncs and the lane checkout has no README.md, which
    pyproject.toml:14 names as the project readme:
      OSError: Readme file does not exist: README.md
      hint: This usually indicates a problem with the build environment.
    Same command with the project's documented --no-sync (and with a temporary
    README.md, since removed, to prove the verbatim line is only blocked by that
    file), after uv installed the project into .venv:
      293 passed, 3 skipped in 1.29s
      Coverage JSON written to file coverage.json
```

```
$ uv run prek run --all-files
  → error: Failed to run hook `end-of-file-fixer`
      caused by: failed to open file `LANE.json`: Permission denied (os error 13)
    LANE.json is orchestrator-owned (mode 0600) and not a lane file, so the hook
    cannot rewrite it here. Running every hook individually instead:
      check-yaml / check-json / check-toml / check-symlinks /
      check-added-large-files / detect-private-key / trailing-whitespace ... Passed
      gitleaks ................ Detect hardcoded secrets........................ Passed
      ruff-check  (on the six row files) ..................................... Passed
      ruff-format (on the six row files) ..................................... Passed
      protected-files ......... Protected files (owner list, licence, policy).. Passed
      guard-parity ............ scripts/guard/* against PARITY.sha256.......... Passed
      mypy .................... FAILED, 548 errors in 26 files (74 checked) — all in
                                foreign lane stub bodies; this row contributes the
                                single error of §8.5
      provenance-gate ......... FAILED to run:
                                  Failed to run '.../scripts/provenance/run_gate.sh'
                                  caused by: No such file or directory (os error 2)
      pytest-fast ............. FAILED at collection of tests/r3/test_build_lane_repo.py
                                (FileNotFoundError: orchestrator-side input absent)
```

```
$ uv run --no-sync ruff check .
  Found 3530 errors.            # every one outside this row (stub bodies, foreign tests)
$ uv run --no-sync ruff check src/aioloxone/protocol/{auth,commands,crypto}.py tests/protocol
  All checks passed!
$ uv run --no-sync ruff format --check src/aioloxone/protocol/{auth,commands,crypto}.py tests/protocol
  6 files already formatted
$ PYTHONPATH=src uv run --no-sync mypy
  src/aioloxone/protocol/auth.py:662: error: Variable "aioloxone.protocol.ll.ParsedReply"
      is not valid as a type  [valid-type]
  # the only error on a row file; cause and why it is not fixable in this row: §8.5
$ PYTHONPATH=src uv run --no-sync pytest           # whole repository, record only
  Interrupted: 11 errors during collection        # all outside the row: tests/r3/*
  need orchestrator-side files, tests/test_schema.py imports a stub body, and the
  stub modules of other lanes raise NotImplementedError on import
$ PYTHONPATH=src uv run --no-sync pytest tests/protocol -q
  293 passed, 3 skipped in 1.13s
$ git ls-files -- <the six row files>
  tests/protocol/test_auth.py
  tests/protocol/test_commands.py
  tests/protocol/test_crypto.py
  src/aioloxone/protocol/crypto.py
  src/aioloxone/protocol/commands.py
  src/aioloxone/protocol/auth.py
```

## 5. Coverage

```
$ PYTHONPATH=src uv run --no-sync python scripts/check_coverage.py coverage.json --min 95.0
 100.00 %  src/aioloxone/protocol/auth.py      (statements 531, missing 0)
 100.00 %  src/aioloxone/protocol/commands.py  (statements 148, missing 0)
 100.00 %  src/aioloxone/protocol/crypto.py    (statements 173, missing 0)
 ...
 check_coverage: FAIL - 34 module(s) at or below 95.00 %
```

The FAIL is entirely foreign: the 34 sub-floor modules are other lanes' stubs
(`contract.py` 79.19 %, `testing/corpus.py` 25.40 %, `testing/encoding.py` 0.00 %,
`transport/*`, `cli/*`, …). Branch coverage is asserted too: all three row modules
report `missing_branches = 0` and `num_partial_branches = 0`. Three defensive
guards carry `# pragma: no cover` with the reason in the comment (a state input no
legal transition can produce, §6.3); they are also the lines the mutation run
discusses in §6.4.

## 6. Mutation testing

`uv run mutmut run` **as named cannot run in the lane**: mutmut copies `tests/`,
`pyproject.toml`, `uv.lock` and `[tool.mutmut] also_copy = ["schema/"]` into its
sandbox, but not `docs/`, and the row's tests load `docs/spec/vectors/*.json`:

```
ERROR tests/protocol/test_auth.py - FileNotFoundError: docs/spec/vectors/auth-machine.json
failed to collect stats. runner returned 1
```

The same run was therefore executed in a **throwaway copy** (`/tmp/mut`, `git archive
HEAD` + the row tests) whose only config change was
`also_copy = ["schema/", "docs/"]` and whose mutation set was narrowed to the three
row modules (all 38 other files under `src/aioloxone` listed in `do_not_mutate`).
Nothing in the lane repository was edited to obtain these numbers.

```
1413 mutants      killed 1272      timeout-killed 5      survived 136      untested 0
```

* **0 untested** — every mutant in the three modules is executed by the suite, which
  is the stronger statement behind the 100 % line/branch number.
* Progression as the suite got sharper (each step is one of the commits of §2):
  241 → 206 → 182 → 136 survivors.
* Run-to-run variance is ±3 mutants: two property tests draw random payloads, so a
  size/length boundary can flip. `mutmut results` after the last run lists 134.

Survivor triage (135-survivor snapshot, classified from `mutmut show` for each):

| Count | Family | Disposition |
|---|---|---|
| 35 | error **message text** only — 27 detected by the "message changed, reason word and class untouched" rule plus 8 bare message literals that sat in the residual family | accepted: the reason word is the contract value (§8.4) and is asserted on every failure path; the sentence is asserted non-empty for every machine failure and every cipher refusal, so a dropped message is caught where the message is built in a variable — the rest is wording |
| 18 | semantically **equivalent**: `or True` / `or False` in a disjunction that already covers it (15), `encoding=None` where the constant is `"utf-8"` (3) | equivalent, no test can distinguish them |
| 31 | **initial field defaults** changed (`self._stale_retry_used = False → True`, `_diagnostics = () → None`, …) | equivalent-by-overwrite: every one of these fields is assigned by the door that reaches the state before it is read — the same defect seeded at the *assignment* instead of the default is **caught** (§7 line "every token command starts with its retry already spent") |
| 8 | clock/code argument dropped (`_store_new_token(..., now=None)`, `_request_key("refresh", None)`) | real but **only observable through key-age or refresh-point arithmetic**, which the transport owns; the observable face (`next_refresh`, `Send` of the retried command) is asserted — named here so the orchestrator can decide whether a `held-key age` accessor is worth adding |
| 4 | reason word lost on a path whose failure is only **recorded**, never surfaced (`recorded_error` reason `None`) | the recorded error's reason is asserted where the contract reads it (§4.7 `authwithtoken.477`); these four are on counted paths that publish nothing |
| 32 | expression/control changes, **of which 9 are `word in ("enc", "fenc")`** and the encrypted-reply branches | **lane sandbox**: `ll.py` is a foreign stub whose `parse_reply` raises, so an `EncryptedReply` object cannot be built in this lane — `grep -c EncryptedReply tests/protocol/*` is 0. These die in the integration smoke, which is §8 |
| 7 | residual: `__init__` annotation defaults and message literals in positional `LoxoneXError(...)` form | same families as above |

The families sum to the 135 classified survivors (35 + 18 + 4 + 8 + 31 + 32 + 7).

The three `# pragma: no cover` guards still get their mutants executed, and none of
their mutants is in the survivor list.

## 7. Non-vacuity evidence

Two independent mechanisms, both re-run at HEAD.

**(a) Defect sweep** (`/tmp/nonvac.py`: patch one defect into the source, run the
suite, restore — 37 defects, one per behaviour the spec names):

```
code: 37 defects -> caught 35, vacuous 1, not applied 1
```

Examples with the failing count each produced: `refresh delay ignores the 0.9
margin` (2 failed), `an unknown lifespan is not the named minimum` (5), `a fatal
close keeps the token and stays idle` (6), `the weak-password warning rides every
renewal` (1), `a tick before the refresh point renews anyway` (1), `a below-limit
refresh failure is reported to the consumer` (2), `the refresh failure limit never
trips` (1), `the dev route word comes from the wrong segment` (110), `the secured
hash segment leaks into the log` (1), `any 36-character segment is uuid-shaped` (1),
`the reply-side strip is zero bytes only` (3), `the pad is stripped as many times as
it appears` (1), `an undecodable fenc value becomes an empty success` (1), `the
rotation envelope stacks instead of replacing` (3), `a uuid-shaped first segment is
eaten as an envelope` (1), `a non-RSA public key is accepted` (1), `zero padding adds
a full block to an aligned plaintext` (3).

The two that are not a pass:

* `a stray reply is handled by the waiting state's handler` — **equivalent mutant**:
  `if expected is None or handler is None:` — no state awaits a word without a
  handler, so the second disjunct cannot be reached; the first disjunct *is* covered
  (the "a reply for another command is not handled here" test).
* `a credential is encoded twice on its way into the path` — the anchor text no
  longer exists (the double-encode it targeted was removed in `61da964`); the
  behaviour it would have caught is pinned by `auth-commands.json` cases whose
  expected command contains `%20`/`%3A`, so this is a stale anchor, not a hole.

**(b) Regression reintroduction** during the run, each watched failing before the fix
stayed in: the unsupported `hashAlg` escaping the machine as an exception (3 tests
failed), a protocol failure re-wrapped as a connection failure (3), `tokenRights` not
stored (1), a float `tokenRights` thrown away (1), a non-text `hashAlg` read as "none
given" (1), an acquisition reply with no token text accepted (4), a key-less `getkey`
yielding the empty key (2), a call in the wrong state silently ignored (1), the
ios-route uuid slot read by position (2), a truncated command running past its end in
the log (1).

**Gate line for the PR**: *Non-vacuous: reverting `SessionKey.aes_decrypt` to return
decoded text fails `tests/protocol/test_crypto.py::test_a_reply_that_is_not_text_after_decryption_is_unusable`
(it asserts the decryptor hands back raw bytes and the reader refuses them);
reinstating the invented "also drop a uuid-shaped first segment" in the §7.4 step 1
strip fails `test_a_leading_segment_that_only_looks_like_an_envelope_survives`;
reverting the `public-key-stale` reason for a `401` keyexchange refusal fails
`test_transition_vector[am-keyexchange.401]` and
`test_a_key_exchange_refusal_carries_the_code_that_refused_it`.*

## 8. BLOCKED items, with the exact command and cause

1. **BLOCKED: integration smoke.** The lane sandbox denies `@R3_DENY_ROOT@` and the
   guard denies `git worktree add`, so the WP-H.2 worktree smoke cannot be created
   here. It also covers what §6 flags as untestable in-lane: `enc`/`fenc` encrypted
   reply routing, and the transport's use of `Token.to_data()`. Needs the
   orchestrator's run; please paste the result into the merge record.
2. **BLOCKED: provenance gate.** `bash scripts/provenance/run_gate.sh --blocking
   --citations-spec docs/spec/auth.md --citations-spec docs/spec/protocol.md
   --prerewrite 7de6aed` — the script (and `scripts/provenance/` itself) is absent
   from the lane checkout: `No such file or directory (os error 2)`; the `prek`
   `provenance-gate` hook fails the same way. So exact/shape similarity numbers
   (0 % / ≤ 1 %) must come from the orchestrator. Substitutes run here: the citation
   audit (763/0), the interface-snapshot hash check against `LANE.json` (all ten
   match), and the clean-room statements of §1.
3. **BLOCKED: `docs/provenance/interface_check.py` is absent**, so the interface gate
   was run with an equivalent snapshot-driven renderer (`/tmp/ifc.py`: import the
   module, render each committed member with
   `inspect.signature(..., eval_str=True)` and compare against the `.pyi`):

   ```
   auth.py: snapshot=16 module=23        every committed member present with a matching signature
   commands.py: snapshot=19 module=32    every committed member present with a matching signature
     additions (notes): command_encryption_form, command_word_of_control, correlation_key,
                        encrypted_command, format_client_uuid, getkey, new_client_uuid
   crypto.py: snapshot=11 module=23      every committed member present with a matching signature
     additions (notes): credential_bytes, encryption_plaintext, percent_encode_component, rotate_now
   verdict: PASS
   ```

   No snapshot member was removed and no committed signature was changed; the twelve
   listed names are additions the spec's own sections require (they are notes, not
   removals). Earlier in the run the checker caught a real violation —
   `SessionKey.aes_decrypt` had drifted to `-> str` — and the production code was
   moved back to `-> bytes` with the decoding done in `decrypt_control` (commit
   `2e8c954`).
4. **BLOCKED: `uv run pytest …` and `uv run prek …` verbatim** — `uv` re-syncs the
   project and `pyproject.toml` names `README.md`, which the lane build did not copy
   (`OSError: Readme file does not exist: README.md`). Fixed on the builder's side or
   always invoked with `--no-sync` (AGENTS.md's documented form).
5. **`prek run --all-files` cannot complete in the lane**: `end-of-file-fixer` gets
   `Permission denied` on the 0600 `LANE.json` (§4).
6. **One mypy error on a row file, unfixable in this row**:
   `src/aioloxone/protocol/auth.py:662: Variable "aioloxone.protocol.ll.ParsedReply"
   is not valid as a type`. The foreign lane stub `src/aioloxone/protocol/ll.py` binds
   `ParsedReply` twice — as a module-level variable (`ParsedReply: object = None`) and
   as `type ParsedReply = LLResponse | BareJson | HtmlError` — so mypy resolves the
   imported name to the variable. `ll.py` is not in this row (its committed `.pyi` is
   pinned in `LANE.json`), and `warn_unused_ignores = true` rules out a `type: ignore`.
   In the real tree, where the stub's variable line does not exist, the annotation is
   valid and renders to exactly the snapshot's `aioloxone.protocol.ll.ParsedReply`.
7. **Three skipped tests, all foreign stubs** (`-rs`, verbatim):
   `const.py is still the lane stub for: CLIENT_INFO, CLIENT_UUID,
   JSON_WEB_MIN_FIRMWARE, MAX_REFRESH_DELAY, SALT_MAX_AGE_SECONDS, SALT_MAX_USE_COUNT,
   SECURED_COMMAND_TIMEOUT, TOKEN_PERMISSION, TOKEN_REFRESH_MAX_FAILURES`;
   `timebase.py is still the lane stub for: loxone_time_from_2009_epoch,
   loxone_time_to_2009_epoch`; `const.py … AES_KEY_SIZE, IV_BYTES, SALT_BYTES`. The
   tests that do run supply the §10 values through `setattr` placeholders and report
   which ones they supplied, so nothing silently passes on a stub value.
8. **Spec gap, §4.8 `token-expired`.** §4.8 names an ordinary re-authentication
   `token-expired`, but the word has no §4.10 row, no vector case and no §8.4 mapping,
   and §2's rules put "no clock, no timers" in this layer — the caller owns the expiry
   timer. The machine therefore surfaces nothing here, and inventing a reason word
   would be a `[I]` claim with no live check behind it. Recommend either a §4.10 row
   plus a vector, or dropping the word from §4.8's prose.
9. **Foreign stubs left untouched on purpose.** `const.py`, `framing.py`, `ll.py`,
   `messages.py`, `tables.py`, `timebase.py` were modified by tooling during the run
   and were reverted with `git checkout --`; the tests carry local stand-ins instead
   (§9's skips and the `_LaneReply`/`_LaneBareJson` subclasses that skip the stubs'
   missing `__post_init__`).

## 9. §5 / Improvements dispositions

**BLOCKED**: the improvement list lives in `docs/rework/…` and the per-module AUDIT
classes in `docs/provenance/AUDIT.md`; the lane build contains neither (`ls docs/` →
`contract.md corpus.md provenance spec`; `ls docs/provenance/` → `contract-gate.md
interface`). So no AUDIT-`F-n` id can be dispositioned here, and no AUDIT-class gate
number can be quoted "vs reference / vs pre-rewrite" — the pre-rewrite blobs were not
opened (§1). What follows is the same information expressed as behaviour the spec
supports, per module, each with the evidence that pinned it.

`crypto.py`

* Encrypted replies are read the way §7.7 reads them: decrypt → at-most-twice padding
  acceptance → UTF-8 decode, and an undecodable payload is `fenc-reply-unusable`, never
  an empty success. *(Sweep: "an undecodable fenc value becomes an empty success" —
  1 test fails; vector cases in `crypto.json`.)*
* `SessionKey.aes_decrypt` returns **bytes** (snapshot); the decode lives in
  `decrypt_control`. *(Interface gate caught the drift.)*
* The reply-side envelope strip is **only** the two envelopes of §7.4 step 1; the
  earlier draft also dropped a uuid-shaped first segment and invented
  `salt-prefix-malformed`. Both were **removed** — no spec section, no vector, no
  capture supported them, and the removal is now pinned by a test that feeds a
  uuid-shaped first segment and demands it survives.
* Non-RSA public keys are refused (`public-key-not-spki`), never accepted (§2.3).
* Salt rotation bounds and salt age/count are read from the §10 constants, with
  `rotate_now` as the documented union of the two bounds.

`commands.py`

* Reply routing is derived from the command, not from a fixed segment table:
  `command_word_of_control`, `correlation_key` and `command_encryption_form` share one
  classifier, so an `ios` route correlates by its uuid (`ios:<uuid>`) and the route word
  is the route word — two earlier expectations that read the *action* word were wrong
  and were corrected against §3.
* Nothing secret is logged: the secured hash segment and the salt envelopes are
  redacted by word, and a truncated command stops at its end instead of running past it.
* Credentials in path segments are percent-encoded exactly once, UTF-8 (§3.5); the
  `getjwt` client info goes through the same encoder.
* uuid-shaped segment acceptance is hex-plus-hyphen-count checked, in both hyphenation
  forms, instead of "36 characters long".

`auth.py`

* The machine is driven by the §4.10 table with one handler per row family, and it
  **never raises past itself**: an unsupported `hashAlg` is returned as `Fail`, a
  protocol failure keeps its class instead of being re-wrapped as a connection failure,
  and a wrong-state input is the diagnostic word `input-in-wrong-state`.
* A refresh failure below `TOKEN_REFRESH_MAX_FAILURES` is invisible to the consumer
  (token kept, next point recomputed, no action); at the limit it surfaces
  `token-refresh-failed` carrying the code of the refusal that finished the line.
* §4.4a's one key retry is a latch with one owner (`_stale_retry_used`); the dead
  write-only marker `_retry_next` (five writes, no reads) was removed, and the retry is
  asserted to be reissued **on the freshly fetched key**, not the one that just failed.
* A `423` on any token command is fatal and identical to close 4006 (§4.7/§8.4), with
  the token kept.
* What a stored token *is* is now pinned, not just that one exists: expiry, rights
  (absent ⇒ stand, `0` ⇒ `0`), the weak-password flag, the algorithm, and the key
  (`""` when the grant named none or named a non-text) — plus the same record's
  round trip through `TokenData` for a restart (§9.2), where `key` is deliberately empty
  so the restarted client asks for a fresh one.
* Failure identity is complete: reason word (§8.4), class, the answered `code` (or
  `None` when nothing answered), the `close_code` on an ordinary close, and a
  non-empty message.

## 10. Nothing upstream, nothing published

No push, tag, publish, issue, PR, comment or review reply was made. No file outside
the six row files was added, edited, deleted, staged or committed; `uv.lock`, the
specs, the interface snapshots, `pyproject.toml` and `legacy/` are untouched
(`git status --short` shows only `.coverage`, `coverage.json` and `__pycache__/`
untracked, and none of those was added to a commit). Two temporary files were used
and removed: a placeholder `README.md` (§8.4) and the `/tmp` tooling
(`/tmp/ifc.py`, `/tmp/cites.py`, `/tmp/nonvac.py`, `/tmp/mut`) — the mutation numbers
of §6 come from `/tmp/mut`, not from the lane.

## 11. Text for the merge (not applied in the lane)

`CHANGELOG.md` → `## Unreleased`, added features / fixed behaviour:

```markdown
- The authentication layer (`aioloxone.protocol.auth`, `.commands`, `.crypto`)
  is rebuilt against the behaviour specification: tokens, the one-time key
  retry, refresh cadence and the fatal close codes now follow one transition
  table, and encrypted replies are read the way the specification reads them.
  A refusal now carries the code the Miniserver answered — or no code at all
  when nothing answered — so an operator can tell "no credentials" from
  "no rights" from "not yet". A reply that could not be decoded is now a
  refusal instead of an empty success. (WP-R R.3, lane `auth`.)
```

PR description non-vacuity line: the §7 gate line, plus "AI assistance was used for
implementation and test authoring; a human reviewed every change and sends this PR."
