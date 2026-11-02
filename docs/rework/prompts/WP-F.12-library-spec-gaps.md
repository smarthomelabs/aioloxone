# WP-F.12: Library spec and contract gaps the integration depends on

| | |
|---|---|
| Repository | **`aioloxone`** (library spec-team work: writes only under `docs/spec/` and, through the contract gate, `docs/contract.md`) |
| Branch | `wp/F.12-integration-facing-spec` off `main` |
| Depends on | – (coordinate with the running R.2d/R.3 lanes; do not touch `src/`) |
| Must merge before | integration B.3 (blocking), B.20, B.22, B.24, B.25, B.29, and the R.3 lanes for `testing`, `transport` and `contract`; integration WP-F.10 cites its names |
| Runs in parallel with | integration F.6–F.9 (different repository) |
| Size | M (≈ 1.5–2 days) |
| Owner | contract-gate approval for the additive contract items (MINOR) before merge |

    R=~/github/aioloxone
    git -C $R fetch --all --prune
    git -C $R worktree add ~/github/aioloxone/.wt/F.12 -b wp/F.12-integration-facing-spec main
    cd ~/github/aioloxone/.wt/F.12

The shared checkout is on another branch; work only in this worktree.

Read first: `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §5.2
and §7.3; `docs/provenance/contract-gate.md` (CG-3 ruling); `docs/contract.md`;
`docs/spec/testing.md`, `transport.md`, `structure.md`, and `controls/lighting.md`,
`shading.md`, `README.md`; the integration's
`docs/rework/prompts/WP-B.3`, `WP-B.20`, `WP-B.22`, `WP-B.24`, `WP-B.25` and `WP-B.29`
(what they need: read them, change nothing there); this folder's `FINDINGS.md`
E-31, E-42, E-70, E-71, E-87, E-91 and E-92.

## Deliverables

1. **Harness names** (E-91, `testing.md` §8). A names table for what the
   integration imports:
   - the harness class or fixture;
   - broadcast `push`/`push_text` (and that `feed` does not broadcast);
   - recorded commands `sent`;
   - fault injection `inject(Fault.DROP_TCP | STALL | CLOSE_<code>)`;
   - the pytest fixture name and how a consumer's conftest extends it without
     shadowing it.

   Name the R.3 lane that ships it (N2 ruling).
2. **Bootstrap split** (E-91, `transport.md` §3.1/§3.2, contract). One order. Proposed:
   1. `connect()`: probe, key exchange, auth, structure;
   2. the caller sets up its platforms;
   3. `start_updates()`: `enablebinstatusupdate`; the first `ConnectionChanged(CONNECTED)` follows.

   Public names, the ordering guarantee and the rule that nothing is
   pushed before step 3. Mark it an additive contract item for the gate.
3. **CG-3 redaction** (E-92, `structure.md` SR-7.6 and Improvements 1, `contract.md`
   Serialisation). State the accepted names exactly: `aioloxone.redaction`,
   `PERSONAL_FIELDS`, `redacted_payload(obj)`, `to_jsonable(obj, *, redact=…)`
   (default off for general callers). Add the ruling that the recorder and the
   integration's diagnostics always redact. Add `lastid` to SR-7.1 and to the
   contract's ordering guarantee 5.
4. **Contract operations** (E-92, E-87), additive:
   - `secured_command(cmd, code)` documented, with its error mapping;
   - a file fetch for `camimage/…` and intercom stills
     (`fetch_file(path) -> (bytes, content_type)`), never logged;
   - `sys_info()` (or a documented way to obtain `/jdev/sys/info` through the session);
   - the token's rights on `TokenData` or the session;
   - a public minimum-firmware constant;
   - the probe's `httpsStatus` on the session;
   - after `StructureChanged`: how the consumer reads the new structure, the
     `modifications` push forcing a re-fetch, and a persistent structure-store
     seam like the token store;
   - the diff field name `last_modified_changed`.
5. **Control specs:**
   - E-71: new `docs/spec/controls/irrigation.md`:
     - states: `currentZone` (8 = all), `zones`, `rainActive`,
       `expectedPrecipitation`, `maxExpectedPrecipitation`, `rainTime`;
     - commands, including the `select` base as [I] with an `LC-F.12-<n>`;
     - frozen public names;
     - a README family entry;
     - the R.3 lane that implements it.
   - E-42 (`lighting.md`): the mood-id type (string ids allowed, or the evidence that they are ints).
   - E-70 (`shading.md`): animation 6, with a page reference or explicitly unsupported.
   - E-31: vector `ctl-in-005` — say whether −1 on an analog value is "no reading",
     and how a genuine −1 is told apart ([I] + LC).

## Rules

- Clean room (WP-R §3): you write behaviour specs and vectors; no `src/` edits.
  Never open `legacy/` or the legacy project.
- Contract changes are additive (MINOR) and go to the owner's contract gate. Stop
  with the gate list if the owner has not approved; do not merge contract text
  without it.
- Never push, tag or open PRs. No AI attribution trailers, no `Signed-off-by`.

## Verification

    uv run --no-sync python scripts/provenance/citations.py docs/spec docs/contract.md --report-only
    uv run python -m json.tool docs/spec/vectors/*.json > /dev/null   # any vector you touched stays valid
    uv run prek run --all-files

## Report

The names table (harness, bootstrap, redaction, new operations) exactly as the
integration must import them; the contract-gate list; the R.3 lane per
deliverable; the new LC ids.
