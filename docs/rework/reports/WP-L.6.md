# WP-L.6 — make the docs tell the truth (docs only)

Branch `wp/L.6-docs-truth`, stacked on `wp/P.1-provenance-zero`
(`caff962`), not rebased, not pushed. Nothing outside `docs/` plus the
one docstring named by m19 changed. No LAN, no reference projects, no
`legacy/`; `uv --frozen` everywhere.

Findings from `~/github/wt/P.0/reports/aioloxone-review.md` (read in
full before touching anything): M17, M18, m6, m19.
Fix round: `~/github/wt/P.0/reports/L.6-review.md` — items 1–16, see
"L.6b" at the end. Second fix round:
`~/github/wt/P.0/reports/L.6b-review.md` — items 1–13, see "L.6c" at the
end.

## Commits

|Commit|Item|
|---|---|
|`9c9dec2` docs: regenerate the auth protocol page from the spec|M17|
|`26cd70c` docs: regenerate the fake Miniserver page from the code|M18|
|`8a22510` docs: state the callback rule as session.py implements it|m6|
|`69f4228` contract: correct the hashability claim in the module docstring|m19|
|`cb712d2` docs: record the L.6 docs-truth round in the report|report|
|`6b44b81` docs: add the 423 fatal branch to the auth page|L.6b 1|
|`142705b` docs: describe both fenc reply shapes on the auth page|L.6b 2|
|`d5fffde` docs: name the TokenChanged persistence exception|L.6b 3|
|`42ecee0` docs: mark the single-extractor claim as the spec requirement|L.6b 5|
|`e3446c2` docs: state the key fetch target and the loader's accepted shapes|L.6b 6|
|`33919cf` docs: state the expiry overwrite for an object reply without validUntil|L.6b 7|
|`de5b71d` docs: name the accepted hash algorithms and the NUL switch's owner|L.6b 11|
|`2bf3a43` docs: scope the plain forms, the close paths and the kill order|L.6b 12|
|`db03a2e` docs: separate the live-check records from the spec's claims|L.6b 10|
|`dd394ba` docs: state where the fault paths are narrower than testing §4.1a|L.6b 8|
|`ec39c2e` docs: make the fake's example usable by a consumer|L.6b 9|
|`f24056d` docs: tighten the fake page's boundaries to what the code does|L.6b 13|
|`379f38a` docs: record the three stale testing-spec entries|L.6b 14|
|`adbc535` docs: state the callback logging as _invoke does it|L.6b 16|
|`5245719` docs: say what each page does when the code and the spec differ|L.6b framing|
|`3916bd4` docs: rebuild the report's citations and its code-vs-spec list|L.6b 4, 15|
|`44cf083` docs: record the L.6b round in the report|L.6b mapping|

Every path below is inside this repository. Line numbers are the ones in
the tree at the commit named, not at `caff962`.

## M17 — `docs/protocol/auth.md`

Regenerated as a restatement of `docs/spec/auth.md` with each rule
carrying its spec section; the fork-comparison table and the fork-path
citations left with the claims they carried. Every corrected statement,
with its code line / spec section:

|Old page said|Truth, cited|
|---|---|
|`:22-24`, `:60` keyexchange RSA-OAEP, "sent with the static AES key `keyExchange`"|PKCS#1 v1.5 (`protocol/crypto.py:253-269`, `padding.PKCS1v15()` at `:268`), payload `"{hex(key)}:{hex(iv)}"`, sent **plain**, base64 verbatim (`protocol/commands.py:187-200`; spec §2.1, §2.2, §2.4, §2.4a)|
|`:26`, `:66` `checktoken` sent at start before `authwithtoken`|Not on the startup path: sent only on an authenticated socket (`protocol/auth.py:763` `request_check`, which returns `input-in-wrong-state` off `AUTHENTICATED`, and `:1129` `_request_key` with purpose `check`; `protocol/commands.py:253-262`; spec §4.4; startup order `keyexchange → getkey → authwithtoken`, spec §1)|
|`:61` "salt is a nonce"|The salt is the user's `userSalt`, stable per user; the one-time value is the **key** (`protocol/auth.py:276` `KeySalt`; spec §3.1)|
|`:68` `getvisusalt` "plain, like `getkey2`"|Both ride `fenc` (`protocol/commands.py:93-114` `COMMAND_ENCRYPTION_FORM`, owner decision 2026-11-03; spec §7.6, §3.1, §6.1)|
|`:65` `refreshtoken` "note the trailing slash"|No trailing slash, and nothing in the library sends it (`protocol/commands.py:273-286`; spec §4.9)|
|`:117` kill runs one `getkey2` first if the key is lost|Every token command rides **its own `getkey`**: `protocol/auth.py:777` `request_kill` → `:1129` `_request_key` (purpose `kill`) → the `getkey` `Send`, whose reply issues the kill at `:841-852`; the `getkey2` escape hatch is gone. Spec §4.4a, §4.8|
|`:39-49` seven states|Nine states incl. `TOKEN_KEY`, `ACQUIRING` (`protocol/auth.py:184-203`; spec §4.10)|
|`:53-54` bare-JSON `authwithtoken` reply tagged [O]|[I] variant, never recorded here, LC-F.6-1 (spec §4.5)|
|`:107-110` 401/477 always drops the token|First 401 → one fresh-key retry, token kept; second 401 or 477 → drop, never kill; 423 fatal `user-disabled`; other codes retryable (`protocol/auth.py:997-1018` `_token_command_failure`, `:1020` `_drop_token_and_login`; spec §4.4a, §4.7)|
|`:107` `_TOKEN_DEAD_CODES`|Name no longer exists; the reading lives in the §4.7 table (spec §Improvements "one place per rule")|
|`:197-201` known-answer vectors pasted from the fork's pycryptodome environment|Replaced by `docs/spec/vectors/*.json` computed with system `openssl` + stdlib only; RSA step randomised, no KAV (spec §2.2, §Improvements "Vectors replace earlier known-answer tests")|
|refresh section|Delay `min(0.9×remaining, 1 day)`, unknown lifespan → 0.5 s minimum, own `getkey` first, per-session failure counter, never-kill (`protocol/auth.py:361-377` `refresh_delay`, `:92` `TOKEN_REFRESH_MIN_DELAY`, `protocol/const.py:84` `MAX_REFRESH_DELAY`, `:88` `TOKEN_REFRESH_MAX_FAILURES`; spec §4.6)|

New page additionally carries the §5 salt rules (rotation **replaces**
the envelope: `protocol/crypto.py:464-485` `rotate_now`,
`Salt.needs_rotation` and `:494-521` `encryption_plaintext`, whose
`:516-518` branches build `salt/…` or `nextSalt/…`, never both),
the §7 encryption forms incl. the [X] over-claim correction (WP-F.7
S-21), §7.7 `fenc` reply decryption, §9 secrecy and the marked-unknown
list. Spec section is cited inline for every rule.

### m17 states "the single extractor"

The §4.10 paragraph and §7.4 both said `command_word_of_control` is the
only extraction point. It is not — see row 8 of "code vs spec" below.
`docs/protocol/auth.md` now states it as the spec's requirement and names
the drift.

## M18 — `docs/testing/fake-miniserver.md`

Regenerated from `src/aioloxone/testing/server.py` (module docstring
and implementation) and `docs/spec/testing.md`. Corrections with cites:

|Old page said|Truth, cited|
|---|---|
|auth gate "off by default"|Default is `AuthMode.BASIC` (`testing/server.py:450`; gate enforcement `:1358-1362`, HTTP basic `:1875-1878`; `AuthMode` docstring `:217-228`)|
|usage example: raw ws `send_str("jdev/sps/io/…/on")` then assert the state|Answered `400` (io is not a pre-auth word, `testing/server.py:207-209`) and changes nothing without an echo rule (`:1675-1693`, `_apply_echo` `:1702-1710`). Replaced by a basic-auth HTTP write plus `echo(…)` — the exact path `:1847-1881,1675-1693,1702-1710` executes|
|route table with `/jdev/cfg/api` XML, `/data/LoxAPP3.json`, `/data/LoxAPPversion3.json`, `/jdev/sps/home`, `/jdev/sps/io/listening`|`build_app()` registers exactly two routes — `/ws/rfc6455` and a catch-all (`testing/server.py:1019-1027`). None of the five has a handler: an over-HTTP structure request is refused `401` (`:1863-1867`), the rest fall through the generic command answer `Code 200 "0"` (`:1451-1452`) or the HTML 404 (`:1370-1372`). New page gives the real dispatch (`_http_route` `:1847-1881`, `_execute` `:1335-1373`)|
|`REPLY_DELAY` "sleep seconds (default 0.05) before the next reply"|`seconds=` is **required** (`_REQUIRED_PARAMS` `:359-363`) and delays **each** websocket answer while armed; HTTP is answered regardless (`_write` `:1110-1133`, the delay at `:1122-1124`)|
|`REFUSE_CONNECTIONS` "`503` the next `count` websocket upgrades"|Aborts the TCP transport of the next `count` connection attempts, HTTP included (`_refuse` `:1242-1249`, called from `_http` `:1822` and `_websocket` `:1210`)|
|`AUTH_TIMEOUT` "`420` on the next unauthenticated command, then close"|Forces the auth deadline: after it, `420` and close, **authenticated or not** (`inject` `:1009-1011`, `_arm_deadline` `:1190-1195`, `_deadline_due` `:1197-1201`, `_deadline_close` `:1203-1205`; docstring `:292-293`). The earlier "held until cleared" wording is wrong for a socket already holding a deadline — `clear_faults()` only empties `_faults` (`:1013-1015`)|
|fault table omissions|Adds `OVERSIZED_FRAME` (`:322`, `:1175-1177`), `LL_CODE_423` (`:324`), `HTTP_STATUS` (`:330`, `:1522-1531`)|
|`LL_CODE_*` "on the next command"|On the next **token or password** command without `route=` (`_TOKEN_WORDS` `:212`, `_fire_command_fault` `:1501-1508`); a routed socket fault is websocket-only (`:1509-1511`)|
|`CHANGE_LAST_MODIFIED` "from the next structure request"|Moves the stamp immediately at `inject` (`testing/server.py:998-1000`); the default is the current stamp with the literal `+1` appended (`:999`)|
|"Encrypted reply carries the `salt/<hex>/` envelope" [O fork]|Replies carry no envelope in the kit; the *requests'* `salt/…`/`nextSalt/…` envelopes are tracked (`_decrypt` `:1270-1289`, `_use_salt` `:1291-1310`). Table row corrected|
|`checkuservisupwd` no-challenge → 401 attributed "item 5" only|Full shape verified: no challenge `401`, wrong `500`, right `200` (`_check_visu` `:1669-1674`)|
|corpus "commands.jsonl becomes the expectation"|The expectation is the `dir: "out"` **text frames** (`assert_sent_matches_corpus` `:1059-1082`); `commands.jsonl` records command calls (`testing/corpus.py:150` region). `{hash}` and the getjwt uuid/info slots: `_matches` `:1945-1957`, the wildcard and login-slot exception at `:1953`, the comparison result at `:1956-1957`|
|"tests/testing/harness.py, not shipped"|The harness ships at `src/aioloxone/testing/harness.py` (`class MiniserverHarness` `:36`, `run_harness` `:92`), is lazily re-exported (`testing/__init__.py:90-100`) and binds a real `MiniserverClient`; new page documents it and the `miniserver_harness`/`client_session` fixtures (`pytest_plugin.py:39,67,85,97`)|

Kept after verification: loopback/synthetic/no-pytest-import rules, the
seed determinism claim, the `{hash}` matching rule, the fault-parity
meta test, the plugin/conftest pairing (`conftest.py`,
`pyproject.toml` `addopts`).

## m6 — `docs/contract.md` callback rule

`session.py:1563-1573`: `_invoke` calls the callback and awaits the
**result** when `inspect.isawaitable(result)` — no `iscoroutinefunction`
check, and a sync callback returning an awaitable *is* awaited. The
same branch (`:1569-1572`) logs a fixed message once per callback id with
`exc_info=True` and applies no redaction to the exception text; the
paragraph now says that ("L.6b 16", commit `adbc535`).

## m19 — `contract.py` hashability docstring

`hash()` raises `TypeError: unhashable type: 'dict'` on `Snapshot`
(frozen, but `states: Mapping`), on `structure.model.Structure` and on
`Control` — verified by running it (`uv run --frozen python -c …`, all
three raise; `StateValue`, `ConnectionChanged`, `StructureChanged`
hash fine). Module docstring (`contract.py:19-25`) now states
immutability, names which objects hash and which raise, and directs
consumers to key registries by uuid. Docstring only; no behaviour
change (commit `69f4228`).

## code vs spec — the differences this round documents

The spec stays normatively the source; where the shipped code does
something else, `docs/protocol/auth.md` and
`docs/testing/fake-miniserver.md` describe **the code's behaviour and
name the disagreement**, and this section is the list. Each row was
opened in the code and in the spec in this session; where a claim could
be run without I/O, it was run and the measured value is in the row.

|#|Spec says|Code does|Where|
|---|---|---|---|
|1|§4.9: the pre-JWT `refreshtoken` command "is **removed** from the builders"|`commands.refreshtoken_legacy` still ships and `COMMAND_ENCRYPTION_FORM` still carries its wire word|`protocol/commands.py:273-286`, `:105-108`|
|2|§2.4: "**LC-R.2a-3** observes on firmware 17 that a plain `keyexchange` is accepted"|the library sends the documented plain form; the live check's own record reads "**Result:** open" — nothing observed|`LIVE-CHECKS.md` `LC-R.2a-3`; `protocol/commands.py:187-200`|
|3|§2.6: the public key "is fetched over plain HTTP from the configured host on every bootstrap pass"|fetched on the **adopted dial target**, which can be `https` after a redirect, a CloudDNS answer or a no-choice TLS upgrade|`transport/session.py:837-871` (`_http_phase`, `HttpApi(self._http, dial, …).get_public_key()` at `:871`), `transport/rules.py:173-188` `plan_dial`|
|4|§2.3: the loader "imports SPKI; it rejects anything that is not SPKI … a PKCS#1 wrapper takes the same door"|`load_der_public_key` also imports a **PKCS#1** `RSAPublicKey`. Measured here with a generated 1024-bit key: SPKI → accepted, PKCS#1 → accepted. The loader's own docstring makes the spec's claim too|`protocol/crypto.py:206-240` (`load_miniserver_public_key`)|
|5|§9.1: tokens never appear "in a subscriber callback"|the transport forwards the machine's `TokenChanged` — `TokenData` **with the raw token** — to `subscribe_events`, which is what the persistence contract requires|`transport/session.py:1204-1215` (`_on_auth_event`), `docs/contract.md` event table, `contract.py:262-300` `TokenData`|
|6|§9.2: "The contract's `TokenData` does not yet carry the field: that additive surface is gate item **CG-G10-9**"|`TokenData` ships `token_rights: int \| None` **and** `client_uuid: str \| None` today|`contract.py:262-300`|
|7|§4.3 + CG-G10-10: the identity is "written once, next to the token record", with the mechanics left to the gate|the session resolves `client_uuid` → `TokenData.client_uuid` → a fresh `new_client_uuid()`, and writes it into every `TokenChanged`; `const.CLIENT_UUID` is only the `AuthMachine` default|`transport/session.py:247-248`, `:1207-1209`; `protocol/auth.py:511`; `protocol/commands.py:386-401`|
|8|§7.4 + §Improvements: `command_word_of_control` is "the single extraction point", the correlation key "derived from the same call"|two extractors (`ll._command_word`; `commands.command_word_of_control` over `_route_segments`) and one inline re-derivation (`commands.correlation_key`). The walks agree on every documented form (measured), so routing of a well-formed echo is deterministic; a malformed echo splits them, because `_command_word` drops empty segments and `_route_segments` keeps them (measured: `/dev/sys/getkey2` → `getkey2` and an empty word; `dev//getkey2` → `dev` and `getkey2`)|`protocol/ll.py:438-456`, `protocol/commands.py:451-487`, `:489-517`; `transport/websocket.py:150-151`|
|9|§7.2: the terminator switch is "`encrypted_command(..., nul_terminated=False)`"|`commands.encrypted_command(ciphertext_b64, *, form)` takes a ciphertext and has no such keyword; the switch is `crypto.encryption_plaintext(..., nul_terminated=None)` → `ENCRYPTED_COMMAND_NUL_TERMINATED` (`False`)|`protocol/commands.py:350`, `protocol/crypto.py:494-520`|
|10|§3.1a: a missing `hashAlg` means SHA1; any other value fails with `hash-alg-unsupported`|missing, explicit JSON `null` **or blank** → SHA1 (measured); a field that is neither a string nor `null` → `salt-unusable`; an exact-case other name → `hash-alg-unsupported`|`protocol/crypto.py:130-146` `HashAlg.parse`, `protocol/auth.py:380-410` `parse_key_salt`|
|11|§4.5: the stored expiry is "updated from `validUntil` when the reply carries one"|a nonempty object reply **without** `validUntil` overwrites the expiry with `now` (next refresh = the 0.5 s minimum). Measured: five days left + `{"tokenRights": 4}` → `valid_until == now`, `next_refresh == now + 0.5 s`. A bare-string value and an empty object `{}` keep the stored expiry (`if not isinstance(value, Mapping) or not value`; five days → one-day cap)|`protocol/auth.py:1165-1184` `_store_reply_fields`, `:1328-1340` `_loxone_instant`|
|12|§7.7: an `fenc` reply value is decrypted; a value nothing accepts is `fenc-reply-unusable`|two shapes: the **whole envelope as one cipher** (observed 2026-11-11, which §7.7 does not describe) and the value alone; `fenc-reply-unusable` is raised only for an invalid nonempty **success** value on the routed path, a non-200 value that does not decrypt is passed through, and an undecodable whole reply is discarded as unsolicited|`transport/session.py:1376-1392` `_route_text`, `:1394-1414` `MiniserverClient._whole_fenc_reply`, `:1429-1451` `_decode_reply`; the reason word is raised in `protocol/crypto.py:551-577` `decrypt_control` and `:373-391` `SessionKey.aes_decrypt`; `LIVE-CHECKS.md` `LC-R.2a-1`|
|13|testing §2: the `?autht=` token form is "the **file family only**"|also accepted for `jdev/sys/info` (transport §5.7's `sys_info` row, owner decision 2026-11-20 / LC-L.1-1)|`testing/server.py:1847-1881` `_http_route`, `:1883-1918` `_http_file`|
|14|testing §3 (`initial_tables`): a daytimer or weather table "carries no entries today … no test can drive a non-empty identifier-4 or identifier-7 event end to end yet"|`push_weather` (`testing/server.py:903-907`) sends a live identifier-7 record and a kit scenario asserts the consumer's `WeatherEvent`; a corpus's `dir: "in"` frames replay any table. Still true: no config knob holds one, so the initial tables carry none|`testing/server.py:903-907` `push_weather`, `:1725-1737` `_table`, `:1761-1774` `_corpus_frames` (binary frames keep the entry's bytes); `tests/testing/test_kit_scenarios.py:176-215`|
|15|testing §3 (`ll_code_401`): count and clock run "from the moment the knob is set"|the clock restarts at the first token or password command that observes a newly assigned knob object, so the window can start later, never earlier|`testing/server.py:1473-1490` `_token_refusal`|
|16|testing §4.1a: `AUTH_TIMEOUT` "holds until `clear_faults()`"|arming schedules one `call_later` per open socket; `clear_faults()` empties the fault map only, so an already-scheduled deadline still answers `420` and closes|`testing/server.py:1009-1011` `inject`, `:1013-1015` `clear_faults`, `:1190-1195` `_arm_deadline`|
|17|testing §4.1a: `HTTP_STATUS` "answers the next HTTP request whose path starts with `path`"|a non-`GET` request is recorded and answered `501` before the fault is consulted, and `REFUSE_CONNECTIONS` runs before both|`testing/server.py:1820-1831` `_http`|
|18|§4.3: the client identity "is not a secret but is not logged either"|the transport logs every command at DEBUG through `command_for_log`, which masks the `getjwt` hash slot and leaves the client-uuid slot: `sent jdev/sys/getjwt/***/{user}/{perm}/{clientUuid}/{info}` reaches the log (measured)|`transport/session.py:1611` (`_LOGGER.debug("sent %s (%s)", …)` inside `_request` `:1599-1621`), `protocol/commands.py:521-552` `command_for_log`, `contract.py:263-313` `TokenData`|
|19|§4.4a: "**the first `401` to any token command**" — the section's own list of token-hash commands is `checktoken`, `authwithtoken`, `refreshjwt` and `killtoken`|the retry belongs to the three routed through `_token_command_failure`; a `kill` leaves `TOKEN_KEY` for `IDLE` when the key reply lands, so its own reply is dropped `reply-in-wrong-state` and a `401` on a kill spends no retry|`protocol/auth.py:997-1018` `_token_command_failure`, `:822-854` `_token_key_reply`|
|20|§4.8: "the local token copy is discarded and `TokenKilled` is emitted" — no order against the send|the machine returns `[Send(killtoken), Emit(TokenKilled)]` and clears its copy while building the list; the transport clears its view on the `TokenKilled` event during the drive and again after it, whether the send succeeded or raised|`protocol/auth.py:1228-1233` `_kill_locally`, `:822-854` `_token_key_reply`; `transport/session.py:1204-1215` `_on_auth_event`, `:610-621` `kill_token`|
|21|§7.6/§7.6a: the form table is the rule, and no command travels below its row|`_request(command, form)` takes the form as an argument and `_wire` builds the line from it alone, so the table constrains the auth machine's own sends: `loxappversion3` is `enc` in the map and the structure load sends it `plain` (measured on the wire)|`protocol/commands.py:93-118` `COMMAND_ENCRYPTION_FORM`, `:403-427` `command_encryption_form`; `transport/session.py:1584-1598` `_wire`, `:1599-1621` `_request`, `:1253` (`self._request(commands.loxappversion3(), "plain")`)|
|22|testing §4.1a: an armed `LL_CODE_*` with `route=` answers the first matching command, and "an HTTP `jdev/…`/`data/…` request matches too"|`_fire_command_fault` runs inside `_execute`: the HTTP `jdev/sys/getkey` answer is built in `_http_route` before it, and the socket `keepalive` is answered in `_on_text` before it, so a fault armed for either is never spent (measured: LL 200 with a key and the fault still armed; the identifier-6 header and the fault still armed)|`testing/server.py:1847-1881` `_http_route`, `:1251-1258` `_on_text`, `:1492-1512` `_fire_command_fault`|

### Spec-internal inconsistencies found on the way

Not code-vs-spec, but they make the normative text contradict itself and
the docs have to pick a side:

- `docs/spec/auth.md` §4.7's last row — "any other code (`400`, `403`,
  `420`, …), a timeout or a close … the pass fails as **retryable**" —
  is written for one command and cannot be: on `refreshjwt` the same
  code or timeout counts one refresh failure and re-enters
  `AUTHENTICATED` below the limit (§4.6, §4.10's `refreshing.fail-reply`
  row), and a non-fatal close in `IDLE` or `FAILED` only records
  `input-in-wrong-state` (§4.10's `idle.*`/`failed.*` rows). The code
  follows §4.6 and §4.10; §4.7's row needs the split L.6c 4 writes out.
- `docs/spec/auth.md` §1's diagram has no `423` row and sends "any other
  code" down the retryable path, while §4.7's table and §4.10's rows
  `token-check.423`/`refreshing.423` carry the fatal row the code
  implements. §4.7 is the table; the diagram is the stale copy.
- `docs/spec/auth.md` §2.3 and `crypto.load_miniserver_public_key`'s own
  docstring state the SPKI-only rule that row 4 above contradicts; the
  fix belongs to the code or to both texts together, not to one of them.

## Gates (run in this session)

```
$ uv run --frozen prek run --all-files
… 18 hooks, all Passed (incl. ruff, ruff format, mypy --strict,
gitleaks, protected files, agent files, provenance gate,
pytest fast subset)                            478.33 s

$ uv run --frozen pytest -q -p no:cacheprovider
3824 passed in 468.37s (0:07:48)
```

Docs-specific tests: there is no `tests/docs` and no `test_docs*`; the
doc-adjacent checks that do exist — `tests/provenance/test_citations.py`
(evidence-tag lint; `:188` asserts `docs/protocol/auth.md` is **exempt**
from the content scan) and the `tests/meta/` hygiene tests — ran inside
the full pytest above and passed. Skipped and why: the standalone
`PROVENANCE_TARGETS=… run_gate.sh` and `scripts/check_coverage.py` are
not in this brief's gate list; the provenance gate already ran inside
`prek` (report mode, Passed) and no coverage-relevant code changed (one
docstring).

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
- No code changed for any row of "code vs spec" above (the brief: report
  it instead). Rows 3, 4, 5, 8, 9, 11, 12, 13, 15, 16 and 17 are
  behaviour a fix round would have to touch; rows 2, 6, 7, 10 and 14 are
  stale spec text.
- One commit mixes two halves: `e3446c2`'s message names the public-key
  work, and the client-identity and `TokenData`-field edits landed in the
  same commit. Only commits may be added on this branch, so the mapping
  below records both halves against item 6 rather than rewriting it.

## Questions

None.

## L.6b — fix round: review items 1–16

Source: `~/github/wt/P.0/reports/L.6-review.md` ("FIX FIRST"), read in
full. Every cited code line and spec section was opened here; every
claim that can be run without I/O was run, and the measurement is in the
row. Docs only: `docs/protocol/auth.md`,
`docs/testing/fake-miniserver.md`, `docs/contract.md`, this report.

|Item|What changed|Commit|
|---|---|---|
|1|`auth.md` startup diagram gains the `423` branch (fatal `user-disabled`, token kept); the invalid-token bullet states `423` as a third kind and qualifies the close row (`4003`/`4006` any-state fatal; a close during `REFRESHING` counts a failure and can exhaust into `FAILED`). Names spec §1's diagram as the stale copy|`6b44b81`|
|2|`fenc` reply section states both shapes: the whole envelope as one cipher (observed 2026-11-11, §7.7 silent about it) and the value alone (accepted, never observed); scopes `fenc-reply-unusable` to an invalid nonempty success value and says an undecodable whole reply is discarded as unsolicited|`142705b`|
|3|Secrecy section names the persistence exception (`TokenChanged` carries `TokenData` with the raw token to `subscribe_events`), keeps the absolute no-auth-reply rule, and records the §9.1-vs-persistence-contract conflict|`d5fffde`|
|4|This report's "code vs spec" section: 17 rows, each with the spec sentence, the code's behaviour and the citation; plus the two spec-internal contradictions (L.6c adds rows 18–22 and a third contradiction)|`3916bd4`|
|5|The single-extractor claim is labelled as §7.4's requirement, and the two extractors plus the inline re-derivation are named as the existing m7 discrepancy|`42ecee0`|
|6|Public-key row: fetched on the adopted dial target (may be `https`), not plain HTTP. Loader bullet: PKCS#1 is accepted as well as SPKI (measured). Client identity: three resolution paths and `CLIENT_UUID` as the `AuthMachine` default. Secrecy: `TokenData` ships `token_rights` and `client_uuid`, §9.2's "not yet carried" named as stale|`e3446c2` (both halves)|
|7|`authwithtoken` success split by reply shape: object without `validUntil` overwrites the expiry with `now` (0.5 s refresh, measured), bare/non-object keeps the stored expiry|`33919cf`|
|8|Fault timing: `route=` reaches HTTP for `LL_CODE_*` only; `AUTH_TIMEOUT` is a scheduled deadline that survives `clear_faults()`; a non-`GET` gets `501` before `HTTP_STATUS`; `REFUSE_CONNECTIONS` first|`dd394ba`|
|9|The example gains the consumer setup (`asyncio_mode = "auto"`, why strict mode fails), imports the exported switch uuids, and awaits the response in a context manager. Verified against the fake: `200`, state `1.0`, `DeprecationWarning` promoted to an error and none raised|`ec39c2e`|
|10|`keyexchange`: the plain form is the documented one and `LC-R.2a-3`'s own record is "open" while §2.4 calls it an observation. `LC-R.2a-1` gets its recorded result and the still-open inner-control question; the unknowns list is §Improvements', not §10's|`db03a2e`|
|11|`hashAlg`: exactly `SHA1`/`SHA256`, blank → SHA1, non-string → `salt-unusable`, exact-case matching. The NUL switch is `crypto.encryption_plaintext`, not `commands.encrypted_command`|`de5b71d`|
|12|Plain forms scoped to the auth set (`io`, `enablebinstatusupdate`, `keepalive` are plain too); the first-401 retry named as the three token commands with `killtoken` bypassing it; both close ends stated; the kill order (machine clears and emits before the wire, transport clears after driving or catching)|`2bf3a43`|
|13|HTML-404 exceptions (registered files, `add_handler`); `fenc_whole_reply` scoped to encrypted successful value replies; the header rule with its deliberate fault exceptions; `on`/`off` in `echo(value=None)`; `CHANGE_LAST_MODIFIED`'s literal `+1`; corpus matching as an ordered subsequence; daytimer/weather tables empty, `push_weather` a live delta, corpus inbound frames|`f24056d`|
|14|A "Where `docs/spec/testing.md` is behind the kit" section: the `?autht=` file-family row, the weather-empty row, and the `ll_code_401` clock, each with the code that contradicts it|`379f38a`|
|15|The M17/M18 tables above: `request_kill` at `auth.py:777` with its send/discard at `:841-852` and the 401/423/477 branches at `:997-1018`; `TOKEN_REFRESH_MIN_DELAY` at `auth.py:92` and the delay code through `:377`; the `AUTH_TIMEOUT` row no longer claims "held until cleared" and cites `:1190-1201`; citations added for the file, expiry and reply-shape rules; the gate summary says `test_citations.py:188` verifies the auth page's exemption|`3916bd4`|
|16|[PRE-EXISTING] `docs/contract.md`: the callback rule states the real logging — one fixed line with `exc_info=True`, once per callback id, no redaction of the exception text, and the consequence for a callback that raises|`adbc535`|

The two pages' opening sentences ("where they disagree, the spec wins")
were no longer the whole rule once the round documented differences where
the code is ahead, so `5245719` restates them: the page describes the
code's behaviour, names the disagreement and points at where the list
lives. That commit also names `MiniserverSession._whole_fenc_reply` (L.6c 9
corrects the class name) and
imports the three names the non-pytest snippet uses.

### Gates for this round

```
$ uv run --frozen prek run --all-files
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
```

`tests/docs` does not exist in this repository (`ls tests`), so the
docs-test command from the brief has no target. The doc-adjacent tests
that do exist are `tests/provenance/` (the evidence-tag and citation
lint, whose `test_citations.py:188` asserts the auth page's exemption)
and `tests/meta/` (agent-file sync and repository hygiene); both ran:

Not re-run this round, and why: the full `pytest` suite (it is what the
`prek` hook's fast subset samples, and this round touches no Python
file) and `scripts/check_coverage.py` (no coverage-relevant change).

```
$ uv run --frozen pytest -q -p no:cacheprovider tests/provenance tests/meta
207 passed in 96.46s (0:01:36)
```

Non-vacuity: this round changes no executable behaviour, so the
`Non-vacuous: reverting … fails …` line does not apply; the proof it
does carry is that every claimed value was measured here — the PKCS#1
acceptance, the expiry overwrite and the 0.5 s refresh point, the
kill ordering, the `hashAlg` readings, and the doc example's `200` and
`1.0` against the fake.

## L.6c — fix round: review items 1–13

Source: `~/github/wt/P.0/reports/L.6b-review.md` ("FIX FIRST"), read in
full. Docs only: `docs/protocol/auth.md`,
`docs/testing/fake-miniserver.md`, `docs/contract.md`, this report. Each
item was fixed against the code line it cites; where a claim was merely
too precise, it was removed rather than qualified further. No code
changed, so there is no regression test to name.

|Item|What changed|Commit|
|---|---|---|
|1|`fake-miniserver.md`: the example builds the Basic header with `base64`, because `aiohttp.encode_basic_auth` exists only in the 3.14 line while `pyproject.toml` allows `>=3.11` (checked in the uv cache: 3.13.5 has no such name, 3.14.5 does), and `BasicAuth`/`auth=` is deprecated in 3.14. The setup paragraph now excludes `fake_miniserver_config` — synchronous, any mode — and says the strict-mode refusal and its wording depend on the pytest/pytest-asyncio versions|`6bd7081`|
|2|`auth.md`: the pre-auth `getkey` is the form function's own second case, not an exception to the table. The "no command drops below its row" claim is gone: `_request(command, form)` takes the form as an argument and `_wire` builds the line from it alone, so `loxappversion3` — `enc` in `COMMAND_ENCRYPTION_FORM` — goes out `plain` on the structure load; the `?autht=` reads are GETs with no `enc`/`fenc` wrapper on whichever scheme the dial adopted|`71acbf7`|
|3|`fake-miniserver.md`: a new bullet names the routes that never reach `_fire_command_fault` — the HTTP `jdev/sys/getkey` answer in `_http_route`, `keepalive` in `_on_text` — so a fault armed for either is never spent and stays armed (measured). The routed socket-fault limit is restated as agreement with §4.1a ("matches websocket commands only"), and the `HTTP_STATUS` row is scoped to eligible GETs, upgrade included|`899c73c`|
|4|`auth.md`: any other code or a timeout now splits by command — retryable `token-command-refused` on `authwithtoken`/`checktoken`, one counted failure with `Authenticated` and `AUTHENTICATED` below the limit on `refreshjwt`; a non-fatal close reaches only the states with something outstanding, and in `IDLE`/`FAILED` it records `input-in-wrong-state`. The report's spec-internal list gains §4.7's generic row against §§4.6 and 4.10|`c8e5fe0`|
|5|`auth.md`: the two walks agree on the **documented** forms only (measured: `dev/sys/getkey2`, `jdev/sys/getkey2`, both salt envelopes); `/dev/sys/getkey2` gives `getkey2` and an empty word, `dev//getkey2` gives `dev` and `getkey2`. Report row 8 carries the measurements|`17cafb3`|
|6|`auth.md` + report rows 10–11: an explicit JSON `null` takes the missing field's SHA1 branch (measured); `salt-unusable` is for a value that is neither a string nor `null`; an empty object reply never reaches `_store_reply_fields`, so it keeps the stored expiry exactly like a bare string|`a907d73`|
|7|`fake-miniserver.md`: the file and handler fallbacks are described after the early routes, the basic-credential check and the handler's return value, with the statuses measured here (`401` for the reserved structure route with a handler, `401` unauthenticated on a custom route, `200` with credentials and a handler value, `404` for a `None` return)|`89b2b74`|
|8|`auth.md` + report row 18: `TokenData`'s own field names (`valid_until`, `hash_alg`, `unsecure_password`, optional `token_rights`/`client_uuid`) against the reply names it is built from, and §4.3's "not logged either" corrected — `command_for_log` keeps the client-uuid slot of `getjwt` in the DEBUG send line (measured)|`4837591`|
|9|`auth.md`: `MiniserverClient` named for `__init__`, `_whole_fenc_reply` and `_on_auth_event` (`MiniserverSession` is the contract); the decode-error boundary's remaining guards (routed reply, `fenc` request, nonempty string value, session key, code `200`) and the request left outstanding that still times out|`46c4d91`|
|10|`auth.md` + report rows 19–20: the kill order as the machine builds `[Send, Emit]` and discards while building it, the transport's clear on the event and again after the drive, and the refused preliminary `getkey` that issues no kill; §4.4a's "any token command" qualified to the three that share the §4.7 handler, since that section's own list includes `killtoken`|`090b415`, rewrap `70f0d40`|
|11|`fake-miniserver.md`: echo reads a switch word in any case and a numeric action only when finite; the two `ll_code_401` start points (construction for the constructor's knob, first reading command for a later assignment — both measured with `count=0`); identifiers 4 and 7 announced header-only under `announce_empty_tables`, value and text the default set; corpus inbound text frames re-framed, binary frames keeping the entry's own bytes|`d404d19`|
|12|Report: the salt-rotation cite names `encryption_plaintext` where the envelope is replaced, the matcher cite covers the wildcard and login-slot exception above the comparison, the corpus-replay cite reaches the binary branch, and row 12 cites the crypto functions that raise the reason word plus the class that handles it. Rows 21–22 add the form-map and fault-dispatcher differences; the auth page names §4.9's shipped-builder tension; the two prose commit entries become `3916bd4` and `44cf083`|`3d7e916`|
|13|`docs/contract.md`: the guarantee covers ordinary exceptions — `_invoke` catches `Exception`, so a cancellation propagates out of the delivery|`bdd74d6`, rewrap `a654d1a`|

### Measurements behind these claims

All from this session, against `aioloxone.testing.FakeMiniserver` on
loopback and against the installed libraries; nothing on a real device.

- The documented example, with the `base64` header: HTTP `200`, state
  `1.0`, and no `DeprecationWarning` with warnings promoted to errors.
- Cached `aiohttp` 3.13.5 (in `~/.cache/uv`): no `encode_basic_auth`,
  no deprecation warning on `BasicAuth`. Installed 3.14.5: both, reversed.
- `LL_CODE_503` armed with `route="jdev/sys/getkey"` over HTTP: ordinary
  `LL` `200` carrying a key, fault still armed. The same fault with
  `route="keepalive"`: the identifier-6 header, fault still armed.
- Handlers over HTTP: `401` for `data/LoxAPP3.json` with a matching
  handler, `401` for an unauthenticated custom route, `200` with
  credentials and the handler's value, `404` for a `None` return.
- `echo` with `action=None`: `ON` → `1.0`, `Off` → `0.0`, `50` → `50.0`,
  `nan` and `inf` → no fire.
- `initial_tables` with identifiers 4 and 7 and `announce_empty_tables`:
  three groups, the first with header and body, the two others one
  eight-byte frame each.
- `ll_code_401` with `count=0, seconds=0.2`: a constructor knob reads
  "no refusal" after 0.3 s (window started at construction), a knob
  assigned later answers `401` at its first read after the same delay.
- `ll.command_word_of_control` against
  `commands.command_word_of_control`: identical on the documented forms;
  `/dev/sys/getkey2` → `getkey2` / `""`, `dev//getkey2` → `dev` /
  `getkey2`.
- `parse_key_salt`: `hashAlg` missing, `null` or `"  "` → SHA1; `5` →
  `salt-unusable`; `"sha1"` → `hash-alg-unsupported`.
- `commands.command_for_log` on a synthetic
  `jdev/sys/getjwt/{hash}/{user}/4/{uuid}/aioloxone`: the hash becomes
  `***` and the uuid survives.

### Gates for this round

```
$ TERM=dumb uv run --frozen prek run --all-files
check yaml...................................................................................Passed
check json...................................................................................Passed
check toml...................................................................................Passed
check for broken symlinks....................................................................Passed
check for added large files..................................................................Passed
detect private key...........................................................................Passed
fix end of files.............................................................................Passed
trim trailing whitespace.....................................................................Passed
ruff check...................................................................................Passed
ruff format..................................................................................Passed
Detect hardcoded secrets.....................................................................Passed
mypy --strict................................................................................Passed
protected files (owner-only list, licence, policy, released CHANGELOG).......................Passed
guard parity (scripts/guard/* against PARITY.sha256).........................................Passed
agent files in sync with AGENTS.md...........................................................Passed
agent files meta test........................................................................Passed
provenance gate (report-only until WP-R R.3).................................................Passed
pytest (fast subset, no network).............................................................Passed
```

Not run, and why: `uv run --frozen pytest` on the full suite and
`scripts/check_coverage.py` — this round changes four Markdown files and
no Python file, and the brief's gate is the hook run above, which
includes the fast subset.

### Not done (deliberate)

- No code changed for any row of "code vs spec": items 2, 3, 5, 8 and 10
  document the difference and cite it, as the earlier rounds did. Rows
  18–22 are the ones that touch rules a fix round would have to settle.
- `LIVE-CHECKS.md` is untouched: no item here turns on hardware
  behaviour, and nothing was measured on a device.
- `CHANGELOG.md` is untouched: the brief restricts writes to `docs/`,
  and no user-visible behaviour changed.

## L.6d — trimmed by the orchestrator (owner ruling: say less rather than something wrong)

The scoped L.6c review found seven new inaccuracies in the more detailed sentences
(token-command outcomes by state, the plain pre-auth `getkey` reason, the kill-path
clear order, the `fenc` error guards, the token record's field sources, the DEBUG send
log's scope, the fake's file/handler precedence). Instead of a fourth round the
over-precise passages were cut back to short statements that point at the spec section
and the functions that decide the behaviour (`docs/protocol/auth.md`,
`docs/testing/fake-miniserver.md`). Where this report's earlier rows (L.6b items) state
the removed detail, the docs are authoritative.
