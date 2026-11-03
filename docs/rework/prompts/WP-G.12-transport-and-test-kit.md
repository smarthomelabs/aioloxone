# WP-G.12: Transport and test-kit spec — the wrong vector, the policy schema, the fake's missing behaviours

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/G.12-transport-and-test-kit` off `main` |
| Depends on | nothing to start; mirror G.11's §6.7/§3.6 rules (T-24, T-25) — if G.11 has not merged, write them with "per protocol §… (WP-G.11)" and rebase before review |
| Runs in parallel with | G.10, G.11, G.13, G.14 — this package is the only writer of `transport.md`, `testing.md`, `transport.json` |
| Size | M–L (≈ 2 days) |
| Blocking | **Must merge before R.3 lanes `testing` and the proposed `transport` lane** (T-7, T-8, T-10, T-12 transport halves) |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add $R/.wt/G.12 -b wp/G.12-transport-and-test-kit main
cd $R/.wt/G.12
```

Read first: `AGENTS.md`; `RUN-R.2a.md` "Your role"; `docs/spec/transport.md`, `docs/spec/testing.md`, `docs/spec/auth.md` §4, §7.6, §8; `docs/spec/protocol.md` §3, §6; vector `transport.json`; `LIVE-CHECKS.md` LC-A.5-1, LC-A.5-2, LC-F.8-1, LC-F.12-4, LC-F.12-5, F#11; v16 p. 8-13, 16-17, 22, 26-27, 30-31, 34-35; `lxcommunicator` @ `8cba727` `modules/WebSocket.js`, `modules/HttpRequest.js`, `modules/WebSocketConfig.js` as [X]; WP-G.10's CG-G10 list (this review's G.10 prompt).

**Files this package may edit:** `docs/spec/transport.md`, `docs/spec/testing.md`, `docs/spec/vectors/transport.json`, appended `LIVE-CHECKS.md` entries (plus dated notes under LC-A.5-1, LC-A.5-2, LC-F.8-1), and your report.

## Goal

A transport implementer and the fake's author must be able to build the same machine from these two files, and every transport vector must pass against the prose.

## Findings

- **T-7 — blocking.** `remote-002` (transport.json:151) dials TLS at a bare IP with no serial, against transport.md:197-210.
- **T-8, T-10, T-12** — transport halves:
  - §3.7 must say who starts the supervisor (CG-G10-1).
  - The structure store seam must match CG-G10-3 (transport.md:312-315).
  - §4/§5 must make `secured_command` the only secured write, and `command()` on `isSecured` must refuse (CG-G10-4).
- **T-13 / T-40.** No class for "configuration error". 423 maps two ways (http-003 vs close 4006). `connect()` raises more classes than the contract names. 429 is unmapped. The 477 row raises nothing. Remote Connect codes cite a nonexistent contract table.
- **T-24, T-25** — mirror protocol's file-identifier and envelope-less routing rules in §3.4/§4.2.
- **T-29** — 477 "next pass" vs auth "this pass"; :639 "token check first".
- **T-32** — §5.7 `token_rights` "no document names the bits" is false (v16 p.16-17, 30) → `int | None`.
- **T-34** — :259 still offers `getcertificate`.
- **T-35** — TLS decision owners and the spelling of "no choice".
- **T-36** — §7.2 vs §7.5 on a credentials rejection.
- **T-37** — `fetch_file`: the auth form is unspecified, enc vs plain is unclear, `MAX_FETCH_BYTES` has no value.
- **T-38** — the close-policy row schema ≠ the vector keys.
- **T-39** — the fake's missing faults and behaviours; enum call-style ambiguity; `push_text`; `config=`.
- **T-64, T-72…T-76** — minors.
- **T-5 (testing half).** testing.md:303 requires sync with `docs/testing/fake-miniserver.md`, which contradicts it (HTTP structure download :73-74, gate off :82-85, "harness not shipped" :215, p.34 citation :202).

## Fix

1. **T-7:** `remote-002` gets `"serial":"001122334455"` and expects `198-51-100-7.001122334455.dyndns.loxonecloud.com:443`. Add `remote-013` without a serial → configuration error. State in §2.6 whether `apply_redirect_target` performs the rebuild or a later step does, and align `redirect-001`.
2. **§3.7:**
   - `start_updates()` starts the supervisor;
   - the state between the two calls is CONNECTING;
   - `run()` = `connect()` + `start_updates()`;
   - pointer to CG-G10-1.
   - §3.4: the store seam `load() -> (bytes, last_modified) | None`, `save(body, last_modified)` (CG-G10-3).
3. **§4/§5:**
   - `command()` never rides `ios`. On a control with `isSecured` it raises `LoxoneUnsupportedError(reason="secured-control")` before sending.
   - `secured_command(cmd, code)` is the only secured write (CG-G10-4).
   - Mirror G.11's envelope-less rule in §4.2.
   - Fix :451 ("only `dev/` is observed").
4. **§3.6 + §7.4 error map:**
   - one row per HTTP code, LL code and close code: 401, 403, 423 → `LoxoneUserDisabledError`, 429, 477, 500, 503, 901, Remote Connect 400/404/500/504;
   - configuration words → CG-G10-8 class;
   - state the subclassing that lets `connect()` raise them under the contract's two names.
5. **§7.4 schema (T-38):**
   - one row schema;
   - every `close-*`/`code-*` vector rewritten to exactly those keys;
   - a sentence on matching (exact);
   - `min_delay` given everywhere;
   - `reset_backoff` stated in prose where a vector sets it.
6. **T-36:** §7.2 reads "…a credentials rejection that §7.5's escalation predicate has escalated".
7. **T-29:** 477 → one password login in this pass; :639 → "token authentication (`authwithtoken`) first".
8. **T-35:** `decide_tls(scheme, ssl, https_status)`:
   - an explicit `https://`/`wss://` scheme or `ssl` context is the user choice;
   - a scheme-less host plus `ssl=None` is "no choice", and then the probe decides;
   - vectors for each branch; fix tls-003/004.
9. **T-37:** specify `fetch_file`'s auth:
   - recommended: `?autht={tokenHash}&user={user}` with a fresh `getkey` per request, `hashAlg` from `TokenData`, plain because v16 p.26 lists `camimage` as not encryptable — tag [D + I LC-F.12-5];
   - `MAX_FETCH_BYTES = 8 MiB` [P];
   - add it and the other constants to the §6.4 tuning list (T-76).
10. **T-32:** `token_rights: int | None`, [D v16 p.16-17, 30], carried undecoded [P].
11. **T-34:** delete "(or getcertificate)" at :259; `keyexchange 401` per G.11 (connection class, repair after the limit).
12. **testing.md (T-39):**
    - Fresh-key-per-token-command and one-time key in the fake.
    - Knobs: `stale_key_401_after`, `keyexchange_401`, `ll_code_401(count|seconds)`, `announce_empty_tables`, `ack_after_tables`, `file_identifier` (0|1).
    - Routes `jdev/sys/getPublicKey` and `getcertificate` (the latter answers but is never used).
    - An HTTP `autht` gate.
    - `Fault.OVERSIZED_FRAME`.
    - One call style: `inject(Fault.CLOSE_CODE, code=…)`.
    - `push_text(uuid, text, *, icon_uuid=DEFAULT_ICON_UUID)` owned by §5.2.
    - `run_harness(config=)` defined as the fake's config.
    - `anonymise_official` added to the forbidden names.
    - LC-A.5-1 items 5/6 specified.
    - Each knob backed by one transport vector or one testing-spec example.
13. **T-5 (testing half):** testing.md:303's sync clause becomes: "`docs/testing/fake-miniserver.md` is non-normative history; nothing syncs it" (pointer to G.10's precedence rule).
14. **Minors T-72…T-76:**
    - tags: §2.5 [O]→[I] F#11; :657; :244; "[O-class]"; :746 → [P]; testing.md:88 (4003 only);
    - escalate vectors use the helper's arguments;
    - dyndns-002 wording;
    - remote-001 → https;
    - remote-003 [X] → [D];
    - `structure_change_push_seen` described as a gate flag, not a flip point.

## Tests / verification of the fix

- Re-derive every changed or added `transport.json` case from the prose with a stdlib script, and record it.
- Every `close-*`/`code-*` expect has exactly the §7.4 keys (python one-liner).
- Every fault in §3 maps to a §7.4 row; print the table.
- `grep -n getcertificate docs/spec/transport.md` shows only the "never used" sentence.

## Out of scope

- `protocol.md`/`auth.md` (G.11), `structure.md` (G.13), controls (G.14), `docs/contract.md`, `docs/testing/fake-miniserver.md` (owner patch via G.10).
- Code.

## Rules

- Spec-team rules apply in full. Write only the files listed; stdlib or `openssl` for expected values, with the command recorded; every rule source-tagged; no old-project identifiers or names; `lxcommunicator` read and cited, never transcribed.
- No Miniserver, Home Assistant or Loxone cloud contact; no `mcp__loxone__*`; placeholders only.
- Commits are conventional; **no AI attribution trailers**, no `Signed-off-by` added by you; **never push**.

## Verification commands

```bash
cd ~/github/aioloxone/.wt/G.12
python3 -m json.tool docs/spec/vectors/transport.json >/dev/null
python3 - <<'PY'
import json; d=json.load(open('docs/spec/vectors/transport.json'))
print({c['id'] for c in d['cases'] if 'error' in c})            # must print set()
PY
uv run --no-sync python scripts/provenance/citations.py docs/spec --report-only
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-G.12.md`, committed and printed. It contains:
- each finding id and its disposition;
- the error map table;
- the §7.4 schema;
- every vector changed, with its derivation;
- the new knobs and faults;
- the CG-G10 ids cited;
- a statement that `lxcommunicator` was read for behaviour only.

Do not merge.
