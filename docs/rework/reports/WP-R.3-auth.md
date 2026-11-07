# WP-R.3 lane report — `auth`

Lane branch `wp/R.3-auth` in the lane checkout `~/r3-lanes/auth`. Row files:
`src/aioloxone/protocol/{auth,commands,crypto}.py` and
`tests/protocol/test_{auth,commands,crypto}.py` — exactly `LANE.json:targets`.

## 0. Verdict

| Check | Result |
|---|---|
| Lane tests | `311 passed, 3 skipped` (3 skips = foreign lane stubs, §9 below); round 3 added 18 tests |
| Coverage of the three row modules | **100.00 %** each, 0 missing lines, 0 partial branches |
| Interface snapshots | **not judged by this lane** — `docs/provenance/interface_check.py` is absent here, so the lane has no standing to call this a PASS; §8.3 says what was measured with a substitute and §12.5 lists what the owner still has to update |
| `@` citations in the six row files | **831 citations, 0 unresolved** against `docs/spec/auth.md` + `docs/spec/protocol.md` |
| Defect sweep (non-vacuity) | 37 defects seeded (§7) plus 13 round-3 defects (§12.4): every one caught except the one equivalent mutant and the one stale anchor named in §7 |
| Mutation testing | 1413 mutants: **1272 killed + 5 killed by timeout, 136 survived, 0 untested** — measured before round 3 (§6, §12.4) |
| Provenance gate (`run_gate.sh`) | **BLOCKED — script absent from the lane checkout** (§7) |
| Integration smoke | **BLOCKED: integration smoke** (§8) |
| Working tree | only `.coverage`, `coverage.json`, `__pycache__/` untracked; none committed |
| Round 3 (orchestrator review `CHANGES`, 11 items) | all eleven answered, nine commits, numbers re-run (§12.2); **one ruling outstanding: `BLOCKED-spec`, §12.3** |

## 1. Preflight and clean-room compliance

```
$R3_REMOVAL (contents of .r3-removal) = a46acc88f170b70412535ef1a1555d3642e8420b
$R3_FORBIDDEN_SHA256                  = a62e42fd29396a99aee97883113cf77f69f3c842119280eff5d27c8e3a5649f4
sha256 of .r3-forbidden               = a62e42fd29396a99aee97883113cf77f69f3c842119280eff5d27c8e3a5649f4   -> MATCH (84 lines)
$R3_PREREWRITE                        = 7de6aed
LANE.json base_sha / base_ref          = 4f8feae40cfb73de8848c1c27667800af66b35c2 / main
```

* The branch holds **exactly the one removal commit `a46acc8` plus this lane's own
  work** and nothing else: `git log --oneline a46acc8..HEAD` lists the commits of §2
  — nine round-1 work commits, nine round-3 fix commits, and the commits that carry
  this report — and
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

## 2. Commits (as `git log` prints them; no AI trailers, no `Signed-off-by`)

Regenerated with `git log --format='%h %s' a46acc8..HEAD | tac` at the round-3 tip;
the commit that carries this updated report follows the list.

```
2e8c954 protocol: read encrypted replies the way §7.7 reads them
61da964 protocol: rebuild the auth command builders and reply routing
7d01360 protocol: rebuild the auth state machine from the §4.10 table
a71203a tests: pin the auth layer to its vectors, then to properties
6420303 tests: pin the code a failure came from and the streak a success clears
86936d6 tests: assert what a reloaded token carries besides its text
4b87007 tests: name the code every failure came from, and the sentence with it
3373122 tests: say what a stored token was stored as
4650b35 tests: keep the close code that the policy is read from
61fa24b docs: record the R.3 auth lane run, its gates and what the lane cannot run
9c8426c docs: count this report's own commit in the lane commit list
fcf60dd crypto: print a marker where a secret field belongs                      # item 7
d93d900 auth: render a Send's command line redacted                              # item 2
17f7686 auth: take the finished key-exchange command in start()                  # item 3
a25ad0e auth: fail an undecodable key, and stamp the key when it lands           # items 6, 9
c71ad9e auth: give the exhausted refresh line one reason, and count closes to it # item 8
ab95d69 commands: escape a text input in one pass                                # item 1
8929b72 commands: drop the redundant f-string in secured_details                 # item 11
c7f9899 tests: derive each fixture reply's dialect from its content              # item 4
ceb1b6f tests: stop pinning the client identity to the document's example        # item 5
949087a docs: answer the round-3 review of the auth lane
b0c8016 docs: correct the round-3 gate numbers in the lane report
```

The list is complete as of `b0c8016`: nine round-1 work commits, nine round-3 fix
commits — items 6 and 9 share a commit because both edit the `getkey` reply handler,
the rest are one per review item — and two commits carrying this report. Every commit
that later edits this report adds one to that total and cannot list itself, so count
with `git log --oneline a46acc8..HEAD | wc -l` rather than trusting a sentence that is
always one behind.

Diff vs the removal commit: `+7224 / −121` over the six row files (`auth.py`
1368/56, `commands.py` 636/31, `crypto.py` 590/34, `test_auth.py` 3105/0,
`test_commands.py` 673/0, `test_crypto.py` 852/0). No other path is
touched — `LIVE-CHECKS.md` and `CHANGELOG.md` included: neither is a lane file in
`LANE.json`, so the CHANGELOG text is offered in §11 instead of committed here.
Two commits in the round-3 series are not independently green; §12.6 says which,
why, and how to remove the blemish.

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
* **Citations**: 831 `§` references in the six row files, 0 unresolved
  (`/tmp/cites.py`, re-run at HEAD): every one resolves to a numbered subsection of
  `auth.md` or `protocol.md`, or to the live-run record sections `§11`/`§12` that the
  spec itself cites. Fabricated anchors found in earlier drafts (`§3.3`, `§2.7`,
  `§7.3a`) were removed together with the behaviour they invented (§10).
* Evidence tags `[D] [O] [R] [X] [I]` are carried in the docstrings; every `[I]`
  claim names the helper it belongs to.

## 4. Gate commands, verbatim

The orchestrator's named list, with exactly what the lane sandbox produced. The
counts below are the round-2 state; §12.2 restates every one of them at the round-3
tip. Nothing outside §12.2 changed in kind: the same commands, the same denials.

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
 100.00 %  src/aioloxone/protocol/auth.py      (statements 534, missing 0)
 100.00 %  src/aioloxone/protocol/commands.py  (statements 146, missing 0)
 100.00 %  src/aioloxone/protocol/crypto.py    (statements 178, missing 0)
 ...
 check_coverage: FAIL - 34 module(s) at or below 95.00 %
```

(Round-3 numbers, from the `coverage.json` the round-3 run wrote; round 2 read 531 /
148 / 173.)

The FAIL is entirely foreign: the 34 sub-floor modules are other lanes' stubs
(`contract.py` 79.19 %, `testing/corpus.py` 25.40 %, `testing/encoding.py` 0.00 %,
`transport/*`, `cli/*`, …). Branch coverage is asserted too: all three row modules
report `missing_branches = 0` and `num_partial_branches = 0`. Three defensive
guards carry `# pragma: no cover` with the reason in the comment (a state input no
legal transition can produce, §6.3); they are also the lines the mutation run
discusses in §6.4.

## 6. Mutation testing

**Status at the round-3 tip: these numbers describe the code as it stood at
`9c8426c`, before the round-3 fixes.** They were not re-run here; §12.4 says why and
what was run instead (a 13-mutation matrix over exactly the changed behaviour).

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

Two independent mechanisms, both re-run at HEAD (round-2 state; the round-3 sweep is
§12.4).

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
   could not be run at all in this lane. What was run instead is a **substitute**
   written for this lane (`/tmp/ifc.py`: render each committed member of the `.pyi`
   and compare names and `inspect.signature(..., eval_str=True)` renderings). Its
   verdict is **not** the gate's verdict and must not be read as one — it is a
   substitute over the same snapshots, and the orchestrator's `interface_check.py` is
   the authority. What the substitute reports at the round-3 tip:

   ```
   auth.py: snapshot=16 module=23      no removal, no signature change
     additions: AuthState.ACQUIRING, AuthState.TOKEN_KEY, AuthMachine.diagnostics,
       key_issued_at, on_close_code, on_timeout, password_logins,
       public_key_failures, public_key_repair_hint, recorded_error, request_check,
       stale_key_retry_used, weak_password, weak_password_reported
   commands.py: snapshot=19 module=32  no removal, no signature change
     additions: command_encryption_form, command_word_of_control, correlation_key,
                encrypted_command, format_client_uuid, getkey, new_client_uuid
   crypto.py: snapshot=11 module=23    no removal, no signature change
     additions: credential_bytes, encryption_plaintext, percent_encode_component,
                rotate_now, and the two secret-hiding __repr__ of item 7
   ```

   Twenty-five names the committed snapshots do not list. They are additions, not
   removals, so the snapshot file itself has to be regenerated by the owner before
   this branch can merge — see §12.5 for that list as an action for the owner. The
   round-3 change of item 7 exists partly *because* of this: it moved the code back
   onto the shape the snapshot pins (plain `SessionKey.key`/`iv`, plain `Salt.hex`).
   Earlier in the run the substitute caught a real violation —
   `SessionKey.aes_decrypt` had drifted to `-> str` — and the production code was
   moved back to `-> bytes` with the decoding done in `decrypt_control` (commit
   `2e8c954`).
4. **BLOCKED: `uv run pytest …` and `uv run prek …` verbatim** — `uv` re-syncs the
   project and `pyproject.toml` names `README.md`, which the lane build did not copy
   (`OSError: Readme file does not exist: README.md`). Fixed on the builder's side or
   always invoked with `--no-sync` (AGENTS.md's documented form).
5. **`prek run --all-files` cannot complete in the lane**: `end-of-file-fixer` gets
   `Permission denied` on the 0600 `LANE.json` (§4).
6. **One mypy error on a row file, unfixable in this row** (line 662 when this
   section was written, 685 at the round-3 tip, same single error):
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
10. **`BLOCKED-spec`: one round-3 behaviour the written rows do not carry** — a close
    during a refresh counts against `TOKEN_REFRESH_MAX_FAILURES`, and the exhausted line
    replaces the close's `connection-lost` with `token-refresh-failed`. §12.3 quotes the
    two rows, names the commit (`c71ad9e`) to revert if the rows are meant literally, and
    asks for the three-part ruling. It needs the owner before this merges.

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
the six row files and this report was added, edited, deleted, staged or committed;
`uv.lock`, the specs, the interface snapshots, `pyproject.toml` and `legacy/` are
untouched (`git status --short` shows only `.coverage`, `coverage.json` and
`__pycache__/` untracked, and none of those was added to a commit). Temporary files
used and left outside the repository: a placeholder `README.md` (§8.4), the `/tmp`
tooling (`/tmp/ifc.py`, `/tmp/cites.py`, `/tmp/nonvac.py`, `/tmp/split.py`) and the
throwaway mutation copies `/tmp/mut` (§6) and `/tmp/mut3` (§12.4) — the mutation
numbers come from those copies, never from the lane.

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

PR description non-vacuity line: the §7 gate line, plus §12.4's round-3 line
(*"Non-vacuous: reverting the one-pass escape table fails
`tests/protocol/test_commands.py::test_text_input_value_escapes_only_the_four_delimiters`;"*).

## 12. Round 3 — the eleven review items

The orchestrator's review of this branch came back `CHANGES` with eleven numbered
items. Every one is answered below and fixed in its own commit (the list is §2); the
review's own wording is quoted, not paraphrased. Nothing outside the six row files and
this report moved, no dependency changed, nothing was pushed, and no live device,
reference repository or `loxone` MCP tool was touched.

### 12.1 Item by item

**1 — "`text_input_value` re-expresses the escape rule as a chained replace; make it
one pass and load `ctl-in-008` from the vector file."**
Fixed in `ab95d69`. The rule is a per-character mapping over four characters with `%`
first, which is a translate table, so the function is now
`value.translate(_TEXT_INPUT_ESCAPES)` with the table spelled once
(`% → %25`, `/ → %2F`, `? → %3F`, `# → %23`). Chained `str.replace` could re-read an
escape it had just inserted (`/` → `%2F` → `%252F` if `%` were replaced afterwards);
one pass over a table cannot, so the ordering rule is now structural rather than a
comment. The test no longer retypes the values: `test_text_input_value_escapes_only_the_four_delimiters`
loads every `controls/inputs.md` case that mentions `text_input_value` out of
`docs/spec/vectors` (14 cases, `ctl-in-008` among them — asserted present) and checks
them against the shipped function. The hard-coded four stay as a *cross-check* that
the vector file has not drifted away from the rule, not as the source of the
expectation.

**2 — "`Send` carries unredacted `command` and its dataclass repr can leak a hash."**
Fixed in `d93d900`. A `Send` is the action a transport formats on every retry, and the
commands it carries hold a secret in slot one for `getjwt` (the login hash), every
token command (the token hash) and `ios` (the command hash) — so the generated
`repr` printed a 64-hex hash straight into a reconnect report, which §9.1 forbids.
`Send` now defines `__repr__` rendering `commands.command_for_log(self.command)`, the
one rule the log line already uses, so `repr(action)` and the log line cannot disagree.
`test_no_hash_survives_the_repr_of_a_send` builds those four commands and asserts no
16- or 64-hex word and no base64 blob survives in `repr(action)` or `str(action)`.

**3 — "`start(keyexchange=…)` prepends the route to text that already has it."**
Fixed in `17f7686`. `keyexchange(payload)` is what the transport owns — it holds the
Miniserver public key and does the RSA step — and the integration harness already hands
over the finished `jdev/sys/keyexchange/<b64>`. Prepending the route a second time put
the route inside the RSA payload *and* sent a command no Miniserver answers, on every
single authentication pass. `start()` now emits the text verbatim
(`self._send("keyexchange", keyexchange)`), and the docstring says so in the same words
the review used: the caller hands over the finished command.
`test_start_sends_the_key_exchange_command_it_was_handed` asserts the sent text is
byte-identical to what came in and that the route appears exactly once; the harness
constant `KEYEXCHANGE_COMMAND` is built with `commands.keyexchange(KEYEXCHANGE_B64)` so
the payload and the route cannot be confused again.

**4 — "Fixtures pick a reply dialect that the lane cannot build."**
Fixed in `c7f9899` (tests only). §6.5a makes a dialect one cell of *key spelling* times
*value type*; a fixture may not name one freely. `_dialect_name(route, value)` computes
the cell — `getkey`, `getkey2`, `getvisusalt` and `getjwt` answer lowercase `code`
(§4.4/§4.5), the rest uppercase `Code` — and the value type comes from the payload, so
`_reply_for(route, …)` now returns a `_LaneReply` in `upper_code_object` for every
object payload instead of forcing `upper_code_string`, and `_PLAIN_SUCCESS_VALUES` pins
the routes whose §4 success payload really is a bare string (`authwithtoken`, `checktoken`,
`refreshtoken`). `_spec_dialect(source)` reads the cell out of a vector's `source` and
`_apply_reply` checks it against the cell the case's own payload implies, so a vector
that cites one cell while carrying another fails the vector instead of quietly
selecting an envelope. `test_the_six_5a_table_is_what_the_fixtures_build` asserts all
four §6.5a cells exist and that none of them mixes `Code` and `code` in one envelope.
The `shape=` argument is gone from the helpers; nine call sites stopped naming a
dialect at all.

**5 — "Fixtures pin the client identity and description to documentation values."**
Fixed in `ceb1b6f`. §4.3 makes the identity 128 generated bits per installation; the
harness had installed the document's printed example as `CLIENT_UUID` and the string
`aioloxone client` as `CLIENT_INFO`. Both are out of the fixtures. What replaces them:
`test_a_client_identity_is_generated_and_shaped` asserts the 8-4-4-16 shape, that every
part is hex, that `CLIENT_UUID != "098802e1-02b4-603c-ffffeee000d80cfd"` (the §4.3
example, named in the test as exactly that and nothing else), and that the shipped
description is `aioloxone` — the owner's ruling, not a guess.
`test_a_generated_identity_is_never_the_documentations_example` (`test_commands.py`)
drives `new_client_uuid()` and `format_client_uuid`, including the 16-byte tail that
may not contain a hyphen, and asserts the generator cannot return that example. Command
fixtures use a locally named `FIXTURE_IDENTITY` (`00112233-4455-6677-8899aabbccddeeff`),
which is a fixture value and carries no claim.

**6 — "Non-hex `getkey` keys raise a bare `ValueError`."**
Fixed in `a25ad0e`. A key that does not decode is no usable key, exactly the way a bad
`getkey2` challenge is, so `_token_key_reply` now checks the text first and returns the
§8.4 protocol failure `salt-unusable` — a machine that raises nothing past itself (§4.10)
must not let `bytes.fromhex` throw past it. The helper `_is_hex` is deliberately
stricter than `bytes.fromhex`, which forgives embedded spaces and half a byte pair; the
parametrised test feeds `0`, `zz`, `3031...`, `30 31` (a space), `3` (odd length), the
empty string and `0x31`, and demands a refusal with a reason and a non-empty message in
every case. Uppercase hex still decodes, so the test is not merely asserting a rejection.

**7 — "`crypto` hides secrets with `field(repr=False)`, which is not the committed
shape."**
Fixed in `fcf60dd`. The interface snapshot pins `SessionKey.key`, `SessionKey.iv` and
`Salt.hex` as plain fields, so `repr=False` on them was an undocumented change to the
committed interface. The fields are plain again and the hiding moved to an explicit
`__repr__` on each class, printing the field name and the marker `<hidden>`. §9.1's
promise is unchanged and now carries its own test:
`test_the_secret_fields_are_plain_and_the_repr_hides_them` asserts the *shape* through
`dataclasses.fields()` (name, presence, no `repr` flag — so the next drift to
`repr=False` fails) and asserts the key bytes, the iv bytes and the salt hex appear in
neither `repr` nor `str`.

**8 — "Refresh exhaustion reports the wrong reason, and a close during a refresh is
not counted."**
Fixed in `c71ad9e`, and it is the one item that needs a ruling: §12.3. Two defects went.
A `TimeoutError` at the limit used to surface `LoxoneTimeoutError("timeout")`; §4.6
names one reason for the exhausted line — `token-refresh-failed` — "no matter which
failure filled the quota", because the transport maps that word to `RECONNECTING` and
must never map an exhausted refresh to `AUTH_REQUIRED`. Every exhausting failure now
leaves one helper, `_refresh_failed`, which reports that word and carries the code of
the refusal that finished the line (`None` for a timeout, since nothing answered).
Second, a close during a refresh was counted and never checked against the quota, so a
device that closes the socket inside every pass could be driven through an unbounded
number of passes (T-70); `_close` now checks the quota and, once it is full, ends the
attempt through the same helper. Three tests: `test_a_refresh_timeout_at_the_limit_reports_the_exhausted_reason`,
`test_a_close_that_ends_the_last_refresh_ends_the_attempt_with_the_refresh_reason`, and
`test_three_passes_that_each_close_during_a_refresh_end_the_attempt` (three passes, no
fourth — the loop the review described, run as data). Below the limit the ordinary close
still reports `connection-lost`, and the token commands' and key exchange's closes are
untouched.

**9 — "`key_issued_at` is stored when the key is requested, not when it arrives."**
Fixed in `a25ad0e`. Every row that stores `key_issued_at` is a `token-key.200-*` row —
the reply, not the request — so the stamp moved to `_token_key_reply`, the reply that
actually carries the key. `_request_key` no longer stores an instant (the `del now`
names the section so the omission is not read as an oversight) and the key-age /
salt-age arithmetic that reads the stamp is now measured from the arrival. The test
`test_the_key_stamp_is_the_instant_the_key_reply_arrived` fails if a request out there
stores an instant, pins the stamp to the instant passed with the reply, and fails if a
later request moves it.

**10 — "The report's own claims."** Fixed in the report commits (`949087a` and the
three that followed it, which corrected the numbers those fixes invalidated). §2's list is
regenerated from `git log` and now matches it; §0 and §8.3 no longer state an interface
`PASS` — the lane has no `interface_check.py`, so what the substitute measured is
reported as a substitute, with the additions listed for the owner in §12.5; the
suggested PR line about AI assistance is deleted from §11 (rule 11 puts that
disclosure in the human's hands, in the PR description, not in text the lane writes).

**11 — "`secured_details` builds its command through a redundant f-string."** Fixed in
`8929b72`: `f"{io(uuid, _SECURED_DETAILS_ACTION)}"` interpolated a call that is already
the entire value; it is the call now.

### 12.2 Gate numbers at the round-3 tip

Run again after the last commit, in the lane, with the same invocations §4 documents
(`uv run pytest …` and `uv run prek run --all-files` verbatim still fail for the round-2
reasons: the missing `README.md` that `pyproject.toml` names, and the 0600
orchestrator-owned `LANE.json` the end-of-file-fixer cannot open — §8.4, §8.5).

```
$ PYTHONPATH=src uv run --no-sync pytest tests/protocol -q
311 passed, 3 skipped, 1 warning in 0.67s
  # 293 -> 311: eighteen tests added or split in round 3; the three skips are the
  # foreign stub skips of §8.7; the warning is pytest-asyncio's
  # "asyncio_default_fixture_loop_scope is unset", a repo config item outside this row

$ PYTHONPATH=src uv run --no-sync ruff check <the six row files>
All checks passed!
$ PYTHONPATH=src uv run --no-sync ruff format --check <the six row files>
6 files already formatted

$ PYTHONPATH=src uv run --no-sync mypy
src/aioloxone/protocol/auth.py:685: error: Variable "aioloxone.protocol.ll.ParsedReply"
    is not valid as a type  [valid-type]
Found 548 errors in 26 files (checked 74 source files)
  # one error on a row file, the foreign `ll.py` stub of §8.6; 547 are elsewhere

$ PYTHONPATH=src uv run --no-sync python scripts/check_coverage.py coverage.json --min 95.0
 100.00 %  src/aioloxone/protocol/auth.py      (statements 534, missing 0)
 100.00 %  src/aioloxone/protocol/commands.py  (statements 146, missing 0)
 100.00 %  src/aioloxone/protocol/crypto.py    (statements 178, missing 0)
 check_coverage: FAIL - 12 module(s) at or below 95.00 %
 12 modules below the floor, all of them foreign: contract.py 79.19 %, errors.py
 94.00 %, the protocol stubs framing.py 70.91 %, ll.py 84.00 %, messages.py 88.89 %,
 tables.py 73.81 %, timebase.py 55.00 %, and testing/corpus.py 25.40 %,
 testing/pytest_plugin.py 50.00 %, testing/replay.py 20.51 %, testing/server.py
 73.47 %, testing/structures.py 87.50 %. None of the three row modules is in that
 list. (§5's 34 was measured over a wider selection than this run's `tests/protocol`;
 the row's three lines are identical in both.) Branch coverage is asserted too:
 missing_branches 0 and num_partial_branches 0 on auth.py, commands.py and crypto.py.
```

Citations re-audited: **831** `§` references across the six row files, **0** unresolved
(763 before round 3; the new ones are the §4.6, §6.5a, §4.3 and §9.1 anchors this round's
fixes cite).

### 12.3 `BLOCKED-spec` — one item 8 decision the written rows do not carry

The review directed this behaviour, and T-70 is the reason for it, but §4.6 and §4.10 do
not say it in as many words, so it goes on the record as a spec gap rather than as a
documented [D] fact:

* `auth.md` §4.6 says the exhausted line's `Fail` reason is `token-refresh-failed` "no
  matter which failure filled the quota" — read here as covering a *close* that fills
  the quota, and implemented so.
* `auth.md` §4.10's `connection-lost` row says "report `connection-lost`, go idle" with
  no quota check on it. The implementation now checks the quota when the close lands
  during a refresh, and in that one case emits the exhausted `Fail` **instead of** the
  `connection-lost` `Fail` (one action, not two, so the transport cannot map the pair to
  `AUTH_REQUIRED`). A close during `keyexchange` or a token command still reports
  `connection-lost` and keeps the token, unchanged.
* Nothing in §4.10's rows says that a close *counts* against
  `TOKEN_REFRESH_MAX_FAILURES`; only T-70's "a close during a refresh counts toward the
  refresh-failure limit" says it, and T-70 is a live-check item, not a table row.

Ruling asked for before merge: confirm (a) closes count, (b) the exhausted line
replaces the close's word rather than joining it, and (c) `TOKEN_REFRESH_MAX_FAILURES`
is the quota a close is measured against. If the rows are meant literally instead, the
commit to revert is `c71ad9e` and T-70 stays a hardware question.

### 12.4 Non-vacuity for round 3, and why §6 was not re-run

`/tmp/nonvac.py` (throwaway, nothing in the lane touched) was re-run at the round-3 tip:
each defect below was reintroduced into the committed file, the row suite run, and the
file restored. **13 of 13 caught**, each by the test named for it.

| Defect reintroduced | Caught by |
|---|---|
| escape map loses `%` | `test_text_input_value_escapes_only_the_four_delimiters` |
| `Send.__repr__` prints the raw command | `test_no_hash_survives_the_repr_of_a_send` |
| `start()` prepends the route again | `test_start_sends_the_key_exchange_command_it_was_handed` |
| `getkey` key reaches `bytes.fromhex` unchecked | `test_a_getkey_key_that_is_not_hex_is_no_usable_key` |
| `SessionKey.__repr__` prints the key | `test_the_secret_fields_are_plain_and_the_repr_hides_them` |
| `Salt.hex` marked `repr=False` again | same test (it asserts the field shape, not only the repr) |
| exhausted timeout keeps `timeout` | `test_a_refresh_timeout_at_the_limit_reports_the_exhausted_reason` |
| a close during a refresh stops counting | `test_three_passes_that_each_close_during_a_refresh_end_the_attempt` |
| key stamp taken at the request | `test_the_key_stamp_is_the_instant_the_key_reply_arrived` |
| fixtures force the uppercase dialect | `test_the_six_5a_table_is_what_the_fixtures_build` |
| shipped description changed | `test_a_client_identity_is_generated_and_shaped` |
| identity installed as the document's example | same test |
| `new_client_uuid()` returns that example | `test_a_generated_identity_is_never_the_documentations_example` |

PR line for this round: *Non-vacuous: reverting the one-pass escape table, the redacted
`Send` repr, the verbatim `keyexchange` send, the hex guard on the `getkey` key, the
plain `SessionKey`/`Salt` fields, the single exhausted reason with counted closes, the
reply-side key stamp, the derived fixture dialect or the generated identity fails the
test named for it in §12.4 — each was reintroduced at this tip and the named test failed.*

The full `mutmut` baseline of §6 was **not** re-run for round 3, for two reasons that are
both outside this row. `uv run mutmut run` still needs `[tool.mutmut] also_copy` to
include `docs/` (the row's tests load `docs/spec/vectors/*.json`), and `pyproject.toml`
is a protected file a lane may not edit. The throwaway-copy route that produced §6 now
fails its own sanity pass at this repository state for a foreign reason:
`tests/corpus/tables-text-alignment/` ships `frames.jsonl` and `expected.jsonl` but no
`meta.json` — it does not exist in the base commit `a46acc8` — so
`aioloxone.testing.corpus.load_all_corpora()` raises `CorpusError:
tables-text-alignment: meta.json is required` for any whole-suite run, which is also why
`tests/corpus/test_a3_framing_tables.py` errors in the lane (17 errors, pre-existing, not
this row). Please re-run the baseline on the imported branch, or fix that corpus folder in
the builder and say the word; the §6 numbers then stand as the pre-round-3 measurement of
code that has since changed in the three row modules.

### 12.5 For the owner: interface additions that need a snapshot update

The committed `.pyi` files list no member that this branch removed, and no committed
signature was changed (§8.3). Twenty-five names are *added* and the snapshots do not list
them — twenty-seven counting the two `__repr__` methods the substitute does not list —
so `interface_check.py`, which the lane does not have, has to be run by the owner
and, if the additions are accepted, `docs/provenance/interface/aioloxone/protocol/`
regenerated in a separate owner patch. `crypto.py`'s two entries are the round-3
`__repr__` methods of item 7; `auth.py`'s fourteen are the diagnostic surface §4.6 and
§4.7 describe (state names, counters, the repair hint, `on_close_code`, `on_timeout`,
`request_check`, `key_issued_at`); `commands.py`'s and `crypto.py`'s other entries are the
§3 routing and encoding helpers named in §9.

### 12.6 Two commits of this round are not independently green

Bisecting this branch would hit two red commits; the branch tip is green and the content
is identical either way, so this is disclosed rather than quietly repaired:

* `d93d900` (item 2) fails `test_no_hash_survives_the_repr_of_a_send` on its own: the
  fixture constant that test uses, `KEYEXCHANGE_COMMAND`, is introduced one commit later,
  in `17f7686`.
* `a25ad0e` (items 6 and 9) fails
  `test_the_key_stamp_is_the_instant_the_key_reply_arrived` on its own: the one line that
  stops `_request_key` from stamping the instant sits in a diff hunk dominated by the
  item-8 refresh code, so it travelled to `c71ad9e`.

Both are hunk-boundary artefacts of splitting one working tree into eleven answers. Say
the word and I will rebuild the same nine commits with those two hunks moved; that is a
rewrite of commits created in this round, so it was not done on this lane's own
authority. Squashing on merge removes the blemish too.

### 12.7 What round 3 still cannot show

Unchanged from §8: the **integration smoke** (§8.1 — lane sandbox; the orchestrator runs
it outside), the **provenance gate** (§8.2 — `scripts/provenance/` absent), the
**interface gate** (§8.3 — checker absent, substitute reported as a substitute), the
**mutation baseline** (§12.4), and the `enc`/`fenc` reply-routing paths that need a real
`ll.py` (§6's 32 survivor family). Round 3 added no dependency, touched no file outside
the six row files, and pushed, tagged and published nothing.
