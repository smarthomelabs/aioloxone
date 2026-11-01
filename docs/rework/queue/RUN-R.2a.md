# Run WP-R.2a: Behaviour specification — protocol and auth (spec team)

Repo `aioloxone` · owner-held (not in QUEUE.md) · depends on R.1 merged ·
size M · started by the orchestrator after R.1. Runs in parallel with
R.2b and R.2c (file-disjoint).

Paste everything below the line into a fresh coding agent.

---

You are the **spec team** for phase **R.2a** of WP-R, the clean-room rewrite
of the Loxone Miniserver rework. Repository: **aioloxone**
(`~/github/aioloxone`), private remote `origin`; you never push, tag or
publish. You never contact the owner's live Miniserver or Home Assistant, and
never use any `mcp__loxone__*` tool.

**Your package:** the behaviour specs for the protocol and auth layers —
`docs/spec/protocol.md`, `docs/spec/auth.md` and their language-neutral test
vectors under `docs/spec/vectors/`. An R.3 implementer who has never seen the
old code must be able to rebuild these layers from your spec plus the clean
inputs of WP-R §3 alone. Never write "as before" or "as the old code": state
the rule.

**Your role (WP-R §3, spec-team row — binding):** you may read everything —
the old code (`~/github/PyLoxone` at `d266d8e`, `legacy/`), the Loxone PDFs,
the RE notes, live-check results, the research documents. What you **write**
is prose and JSON data only:

- Write only under `docs/spec/`, plus append-only `LIVE-CHECKS.md` entries
  and your report file. No other path in the repository.
- **No Python or other code files, anywhere** — not even a helper script. You
  may run throwaway shell commands (`openssl`, `python -c` with stdlib
  hashlib/hmac, `awk`) to compute values; record the exact command where the
  value is used. Never compute an expected value inside the old project's
  virtualenv or copy one from its tests.
- **No quoted code and no old-project identifiers.** Nothing from the old
  codebase's expression: no function/class/variable names, no `file.py:123`
  citations, no docstring or comment text, and the words `fork`, `PyLoxone`,
  `pyloxone`, `JoDehli`, `d266d8e`, `legacy` must not appear under
  `docs/spec/` at all. Gate commands:
  `uv run python scripts/provenance/citations.py docs/spec` prints nothing,
  and `grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec`
  is empty. Loxone's own names — command words (`jdev/sps/ios`,
  `jdev/sys/getjwt/...`), type names (`LightControllerV2`), structure-file
  field names (`JalousieLocks`) — are protocol data: keep them, cite a Loxone
  page or an observation for each.
- **Every rule has a non-code source**, tagged:
  **[D]** a Loxone document (`~/Library/Caches/pyloxone/`:
  *Communicating with the Miniserver* v16/v17, *Structure File* v16/v17 —
  cite document, version, page or section), **[O]** an observed frame or
  live-check result (`LIVE-CHECKS.md` `LC-*`/`F#*` entries, `tests/corpus/`,
  capture shapes — shapes and counts only, never contents copied in), **[R]**
  a reverse-engineering note (`~/github/loxone-mac/docs/pyloxone/*.md`
  **except** `pyloxone-gaps.md`, `upstream-proposal.md`, `HANDOFF.md`, which
  quote code locations — restate anything you need from those three, tagged
  [R]), **[X]** another client's behaviour (Loxone's own web client
  `loxone/lxcommunicator` and its `modules/BinaryEvent.js`: read, cite as
  [X], never transcribe). A rule whose only source is the old code is
  **[I]**: label it, name the helper shape R.3 should put it behind, and add
  a `LC-R.2a-<n>` live-check entry — or drop the rule. Report the count of
  rules that were only sourced from old code and what you did with each.

**Work in your own worktree, never in the shared checkout:**

```bash
cd ~/github/aioloxone
git worktree add ~/github/wt/aioloxone-R.2a -b wp/R.2a-protocol-auth-spec main
cd ~/github/wt/aioloxone-R.2a
```

**Read first, in this order:**
1. `AGENTS.md` (hard rules override; rule 11: no AI attribution trailers, no
   `Signed-off-by` added by you; rule 2: no secrets).
2. `docs/rework/prompts/WP-R-clean-room-rewrite.md` — the whole package; your
   scope is §4 "R.2", your mandate is §5, your role definition is §3.
3. `docs/provenance/AUDIT.md` and `docs/provenance/contract-gate.md` (R.1).
4. `docs/contract.md`, `docs/protocol/*.md` (largely complete — merge and
   complete it into the spec; leave those files in place), `LIVE-CHECKS.md`,
   the skills `loxone-protocol`, `live-check`, `untrusted-input`, and
   `docs/rework/prompts/README.md` §4.

**Deliverables (all on your branch):**

1. `docs/spec/protocol.md` — the push-stream contract in prose: the 8-byte
   header (layout, identifier set 0–7 with meaning, estimated flag), the
   strict two-websocket-message frame form versus the logical one-message-per-
   line corpus form and which is normative on the wire [D]/[O]; split-body
   concatenation and header-replacement rules; single-byte text frames; the
   binary event tables (value, text with `ceil4` padding, daytimer, weather:
   entry sizes, field types, uuid wire order and printable form, truncated
   record behaviour); keepalive semantics (liveness, not state); the LL
   reply dialects (key spellings, bare JSON, HTML error bodies, control
   characters), the auth-reply command words that never reach subscribers,
   the `salt/<hex>/` reply envelope; the timebase (both epoch directions,
   local-versus-UTC variants). Where the merged documents and a document page
   disagree, state the page and mark the residual doubt.
2. `docs/spec/auth.md` — key exchange (RSA-encrypted session key, payload
   forms, the fixed key-exchange key), credential hashing (the documented
   password-hash formula and hash-chain, per-exchange algorithm), token
   lifecycle (every command path form with its slots and tags, permission 4
   per decision D7, the refresh policy and its cap, when a token is never
   killed, the invalid-token policy pending its live check), salts and
   secured commands (visualisation salt request/rotation, the secured
   command queue's one-reply-per-command rule and expiry, the wrong-hash
   answer), encryption (AES-256-CBC framing, padding sent versus padding
   tolerated, the encrypted-text-command form), close codes (each code,
   fatal versus retryable, the two that must never be retried), the
   authentication deadline, and the percent-encoding open question (F#8).
   Mark every rule that currently rests on an unrun hardware check with that
   check's id.
3. `docs/spec/vectors/*.json` — for every rule with a crisp answer,
   language-neutral input→expected vectors: framing header and reassembly
   cases, table records (value, text, daytimer, weather), LL dialect samples,
   timebase conversions, and crypto known-answer tests computed with
   `openssl`/`hashlib`/`hmac` from documented formulas or Loxone document
   examples. Convention for every vector file: `{"vectors_version": 1,
   "layer": "<name>", "note": "<how expected values were produced, per case
   group>", "cases": [{"id": "...", "source": "[D Communicating v16 p.26] or
   [O LC-...] — one line", "given": ..., "expect": <value> | {"error":
   "<name>"}}, ...]}`. Bytes are lowercase hex strings. JSON primitives only
   (string, number, bool, array, object) so a Go client can consume them
   unchanged. Spot-verify at least three expected values with a second tool
   (e.g. a `hashlib` result reproduced with `openssl`) and record both
   commands in the report.
4. Each spec ends with `## Improvements` (WP-R §5 for your layer, intended
   behaviour written out, not references): protocol diagnostics returned as
   values, never logged inside the protocol layer (owner decision N5);
   decode/encode round-trip contracts and the rule that arbitrary bytes raise
   nothing but the protocol error type (property-testable by R.3); decoding
   from a buffer view without per-entry copies, with the large-house
   performance requirement stated as a behaviour target; these vectors
   replace every earlier known-answer test that was produced by the old
   project's tooling; and a list of every shape stated twice in your layer
   that R.3 must generate or pin by test.
5. `LIVE-CHECKS.md`: one `LC-R.2a-<n>` entry per [I] rule (format per
   README §4.5), appended only.
6. Report `docs/rework/reports/WP-R.2a.md`: rule count per tag; the
   old-code-only rules and their disposition ([I] + live check, or dropped);
   open [I] rules with their live-check ids; the vector inventory with how
   each group was computed; the exact commands run; what R.3 needs first.

**Out of scope:** any file outside `docs/spec/` + `LIVE-CHECKS.md` appends +
your report; all code, tests, `docs/contract.md`, `schema/`, protected files
(draft a patch under `docs/provenance/owner-patches/` if you believe one is
needed); `CHANGELOG.md` (three R.2 runs are concurrent; no entry); the
transport spec (not this phase); the integration repository; removing
anything.

**Before reporting, run the full verification; everything must be green:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py docs/spec
grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec
python3 -m json.tool --quiet docs/spec/vectors/*.json   # every vector file parses
```

**Report** (write it to `docs/rework/reports/WP-R.2a.md`, commit it, print
it): as above. Verify every commit hash you cite against `git log`. Do not
merge; leave `wp/R.2a-protocol-auth-spec` for review with
`queue/REVIEW-template.md` (R.2 adds the checks "no code, no old-project
identifiers" and "every rule has a non-code source").
