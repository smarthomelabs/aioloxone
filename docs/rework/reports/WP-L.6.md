# WP-L.6 — make the docs tell the truth (docs only)

Branch `wp/L.6-docs-truth`, stacked on `wp/P.1-provenance-zero`
(`caff962`), not rebased, not pushed. Nothing outside `docs/` plus the
one docstring named by m19 changed. No LAN, no reference projects, no
`legacy/`; `uv --frozen` everywhere.

Findings from `~/github/wt/P.0/reports/aioloxone-review.md` (read in
full before touching anything): M17, M18, m6, m19.

## Commits

|Commit|Item|
|---|---|
|`9c9dec2` docs: regenerate the auth protocol page from the spec|M17|
|`26cd70c` docs: regenerate the fake Miniserver page from the code|M18|
|`8a22510` docs: state the callback rule as session.py implements it|m6|
|`69f4228` contract: correct the hashability claim in the module docstring|m19|
|this report|—|

## M17 — `docs/protocol/auth.md`

Regenerated as a restatement of `docs/spec/auth.md` with each rule
carrying its spec section; the fork-comparison table and the fork-path
citations left with the claims they carried. Every corrected statement,
with its code line / spec section:

|Old page said|Truth, cited|
|---|---|
|`:22-24`, `:60` keyexchange RSA-OAEP, "sent with the static AES key `keyExchange`"|PKCS#1 v1.5 (`crypto.py:253-269`, `padding.PKCS1v15` at `:268`), payload `"{hex(key)}:{hex(iv)}"`, sent **plain**, base64 verbatim (`commands.py:187-200`; spec §2.1, §2.2, §2.4, §2.4a; the static key is named by spec §2.4 as appearing in no Loxone document)|
|`:26`, `:66` `checktoken` sent at start before `authwithtoken`|Not on the startup path: sent only on an authenticated socket (`auth.py:763-775` `request_check`, `commands.py:253-262`; spec §4.4; startup order `keyexchange → getkey → authwithtoken`, spec §1)|
|`:61` "salt is a nonce"|The salt is the user's `userSalt`, stable per user; the one-time value is the **key** (`auth.py` `KeySalt` docstring `:276-283`; spec §3.1)|
|`:68` `getvisusalt` "plain, like `getkey2`"|Both ride `fenc` (`commands.py:95-115` `COMMAND_ENCRYPTION_FORM`, owner decision 2026-11-03; spec §7.6, §3.1, §6.1)|
|`:65` `refreshtoken` "note the trailing slash"|No trailing slash, and nothing in the library sends it (`commands.py:273-286`; spec §4.9)|
|`:117` kill runs one `getkey2` first if the key is lost|Every token command rides **its own `getkey`**; the `getkey2` escape hatch is gone (`auth.py:1129-1152` `request_kill`/`_request_key`, `_send("getkey", command_builders.getkey())`); spec §4.4a, §4.8|
|`:39-49` seven states|Nine states incl. `TOKEN_KEY`, `ACQUIRING` (`auth.py:184-203`; spec §4.10)|
|`:53-54` bare-JSON `authwithtoken` reply tagged [O]|[I] variant, never recorded here, LC-F.6-1 (spec §4.5)|
|`:107-110` 401/477 always drops the token|First 401 → one fresh-key retry, token kept; second 401 or 477 → drop, never kill; 423 fatal `user-disabled`; other codes retryable (`auth.py:144-151`, spec §4.4a, §4.7)|
|`:107` `_TOKEN_DEAD_CODES`|Name no longer exists; the reading lives in the §4.7 table (spec §Improvements "one place per rule")|
|`:197-201` known-answer vectors pasted from the fork's pycryptodome environment|Replaced by `docs/spec/vectors/*.json` computed with system `openssl` + stdlib only; RSA step randomised, no KAV (spec §2.2, §Improvements "Vectors replace earlier known-answer tests")|
|refresh section|Delay `min(0.9×remaining, 1 day)`, unknown lifespan → 0.5 s minimum, own `getkey` first, per-session failure counter, never-kill (`auth.py:361-375` `refresh_delay`, `const.py:84,92,88`; spec §4.6)|

New page additionally carries the §5 salt rules (rotation **replaces**
the envelope, `rotate_now`/`Salt.needs_rotation`, `crypto.py:413-464`),
the §7 encryption forms incl. the [X] over-claim correction (WP-F.7
S-21), §7.7 `fenc` reply decryption, §9 secrecy and the marked-unknown
list. Spec section is cited inline for every rule.

### Code-vs-spec disagreements (left in the code, per the brief)

1. **`refreshtoken_legacy` still ships.** Spec §4.9 says the pre-JWT
   `refreshtoken` command "is **removed** from the builders";
   `commands.py:273-286` still defines it (documented "nothing in this
   library sends it… survives only as shipped interface", pinned by the
   interface snapshot) and `COMMAND_ENCRYPTION_FORM` still carries its
   wire-word alias `refreshtoken` (`commands.py:105-108`). The docs
   state the §4.9 semantics (no pre-JWT path, nothing sends it) and
   mention the shipped builder; the wording tension is for the spec
   owner to settle, the code was not touched.
2. Checked and **not** a disagreement: `const.CLIENT_UUID`
   (`const.py:131`) is documented as the shipped default only; the
   generate path exists (`commands.py:386-401` `new_client_uuid`) and
   the persistence mechanics are the open gate item CG-G10-10
   (spec §4.3). The docs say exactly that.

## M18 — `docs/testing/fake-miniserver.md`

Regenerated from `src/aioloxone/testing/server.py` (module docstring
and implementation) and `docs/spec/testing.md`. Corrections with cites:

|Old page said|Truth, cited|
|---|---|
|auth gate "off by default"|Default is `AuthMode.BASIC` (`server.py:450`; gate enforcement `server.py:1358-1362`, HTTP basic `:1875-1878`; `AuthMode` docstring `:217-228`)|
|usage example: raw ws `send_str("jdev/sps/io/…/on")` then assert the state|Answered `400` (io is not a pre-auth word, `server.py:207-209`) and changes nothing without an echo rule (`:920-922`). Replaced by a basic-auth HTTP write plus `echo(…)` — the exact path `server.py:1875-1880,1690-1691` executes|
|route table with `/jdev/cfg/api` XML, `/data/LoxAPP3.json`, `/data/LoxAPPversion3.json`, `/jdev/sps/home`, `/jdev/sps/io/listening`|`build_app()` registers exactly two routes — `/ws/rfc6455` and a catch-all (`server.py:1019-1025`). None of the five has a handler: an over-HTTP structure request is refused `401` (`:1863-1867`), the rest fall through the generic command answer `Code 200 "0"` (`:1451-1452`) or the HTML 404 (`:1370-1371`). New page gives the real dispatch (`_http_route` `:1847-1881`, `_execute` `:1335-1373`)|
|`REPLY_DELAY` "sleep seconds (default 0.05) before the next reply"|`seconds=` is **required** (`_REQUIRED_PARAMS` `:359-363`) and delays **each** websocket answer while armed; HTTP is answered regardless (`_write` `:1122-1124`)|
|`REFUSE_CONNECTIONS` "`503` the next `count` websocket upgrades"|Aborts the TCP transport of the next `count` connection attempts, HTTP included (`_refuse` `:1242-1249`)|
|`AUTH_TIMEOUT` "`420` on the next unauthenticated command, then close"|Forces the auth deadline: after it, `420` and close, **authenticated or not**, held until cleared (`inject` `:1009-1011`, `_arm_deadline`/`_deadline_due` `:1190-1205`, docstring `:292-293`)|
|fault table omissions|Adds `OVERSIZED_FRAME` (`:322`, `:1175-1177`), `LL_CODE_423` (`:324`), `HTTP_STATUS` (`:330`, `:1522-1531`)|
|`LL_CODE_*` "on the next command"|On the next **token or password** command without `route=` (`_TOKEN_WORDS` `:212`, `_fire_command_fault` `:1501-1508`)|
|`CHANGE_LAST_MODIFIED` "from the next structure request"|Moves the stamp immediately at `inject` (`:998-1001`)|
|"Encrypted reply carries the `salt/<hex>/` envelope" [O fork]|Replies carry no envelope in the kit; the *requests'* `salt/…`/`nextSalt/…` envelopes are tracked (`_decrypt` `:1270-1306`). Table row corrected|
|`checkuservisupwd` no-challenge → 401 attributed "item 5" only|Full shape verified: no challenge `401`, wrong `500`, right `200` (`_check_visu` `:1669-1673`)|
|corpus "commands.jsonl becomes the expectation"|The expectation is the `dir: "out"` **text frames** (`assert_sent_matches_corpus` `:1059-1082`); `commands.jsonl` records command calls (`corpus.py:150`). `{hash}` and the getjwt uuid/info slots `:1945-1957`|
|"tests/testing/harness.py, not shipped"|The harness ships at `src/aioloxone/testing/harness.py`, is lazily re-exported (`testing/__init__.py:86-100`) and binds a real `MiniserverClient` (`harness.py:1-132`); new page documents it and the `miniserver_harness`/`client_session` fixtures (`pytest_plugin.py:28-35`)|

Kept after verification: loopback/synthetic/no-pytest-import rules, the
seed determinism claim, the `{hash}` matching rule, the fault-parity
meta test, the plugin/conftest pairing (`conftest.py`, `pyproject.toml`
`addopts`).

## m6 — `docs/contract.md` callback rule

`session.py:1563-1567`: `_invoke` calls the callback and awaits the
**result** when `inspect.isawaitable(result)` — no `iscoroutinefunction`
check, and a sync callback returning an awaitable *is* awaited. Prose
rewritten to that (`docs/contract.md` §Callback rule, commit `8a22510`).

## m19 — `contract.py` hashability docstring

`hash()` raises `TypeError: unhashable type: 'dict'` on `Snapshot`
(frozen, but `states: Mapping`), on `structure.model.Structure` and on
`Control` — verified by running it (`uv run --frozen python -c …`, all
three raise; `StateValue`, `ConnectionChanged`, `StructureChanged`
hash fine). Module docstring (`contract.py:19-25`) now states
immutability, names which objects hash and which raise, and directs
consumers to key registries by uuid. Docstring only; no behaviour
change (commit `69f4228`).

## Gates (run in this session)

```
$ uv run --frozen prek run --all-files
… 18 hooks, all Passed (incl. ruff, ruff format, mypy --strict,
gitleaks, protected files, agent files, provenance gate,
pytest fast subset)                            478.33 s

$ uv run --frozen pytest -q -p no:cacheprovider
3824 passed in 468.37s (0:07:48)
```

The commit hooks reran the same suite per commit (each `Passed` line in
the hook output). Docs-specific tests: there is no `tests/docs` and no
`test_docs*`; the doc-adjacent checks that do exist —
`tests/provenance/test_citations.py` (evidence-tag lint, which names
`docs/protocol/auth.md`) and the `tests/meta/` hygiene tests — ran
inside the full pytest above and passed. Skipped and why: the standalone
`PROVENANCE_TARGETS=… run_gate.sh` and `scripts/check_coverage.py` are
not in this brief's gate list; the provenance gate already ran inside
`prek` (report mode, Passed) and no coverage-relevant code changed
(one docstring).

## Owner patches

None needed — every touched path is outside
`scripts/guard/protected-paths.txt`, so no `docs/provenance/proposed-patches/`
entry.

## Not done (deliberate)

- `docs/protocol/framing.md` and the `docs/controls/*` pages were not
  touched: the brief lists only M17/M18/m6/m19. Whether the framing page
  has drifted is a separate finding.
- No `CHANGELOG.md` entry: the brief restricts writes to `docs/` and the
  named docstring, and `CHANGELOG.md` is not under `docs/`.
- No code changed for the §4.9-vs-`refreshtoken_legacy` tension above
  (brief: report it instead).

## Questions

None.
