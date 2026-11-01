# Run WP-R.2d: transport and testing-kit specs, live-check annotations, prompt clean-up

Repo `aioloxone` · WP-R phase R.2 (spec team) · depends on R.2a/b/c merged ·
size M · runs **without** `CLEAN_ROOM` (the spec team reads the reference on
purpose). Must be merged before any R.3 lane starts.

Paste everything below the line into a fresh coding agent.

---

You are the **spec team** for phase **R.2d** of WP-R, the clean-room rewrite of
the Loxone Miniserver rework. Repository: **aioloxone** (`~/github/aioloxone`),
private remote `origin`; you never push, tag or publish. You never contact the
owner's live Miniserver or Home Assistant, and never use any `mcp__loxone__*`
tool.

**Your role is the same as R.2a's.** Read `docs/rework/queue/RUN-R.2a.md`: its
paragraphs "Your role (WP-R §3, spec-team row — binding)" — what you may read,
what you may write, no code, no old-project identifiers, the forbidden words,
the evidence tags and the [I] + live-check rule — and the vector-file
convention in its deliverable 3 apply to you **verbatim**, with `R.2d` in place
of `R.2a`. One extension: deliverable 4 below lets you edit the six package
prompts it names (and nothing else outside `docs/spec/`).

**Work in your own worktree** (inside the repository if `opencode.json` blocks
writes outside it, as R.2a did):

```bash
cd ~/github/aioloxone
git worktree add .wt/R.2d -b wp/R.2d-transport-testing-spec main
cd .wt/R.2d
```

**Read first:** `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md`
(§3, §4 R.2/R.3, §5, §7 including §7.3); `docs/provenance/contract-gate.md`
including "Owner decisions"; the merged specs `docs/spec/*.md` and
`docs/spec/controls/*.md`; `docs/contract.md`, `docs/corpus.md`; the package
prompts `WP-A.5`, `WP-A.6`, `WP-A.7` (their reference maps are your inputs);
`LIVE-CHECKS.md`.

**Deliverables (all on your branch):**

1. `docs/spec/transport.md` — what A.6 and A.7 build, as behaviour: the
   caller-injected HTTP session and websocket (never created by the library),
   URL forms and schemes (local, TLS, the port-443-may-be-plain case, the
   Remote Connect v17 resolution and the cloud redirect that keeps the scheme),
   the bootstrap order (version/API info, key exchange, auth, structure
   download with caching by `lastModified`, enabling the status stream) and its
   timeouts, liveness (Loxone keepalive interval and the watchdog; no library
   ping), reconnect and back-off policy, close-code handling at the transport
   (which codes are fatal — refer to `auth.md` for their meaning, state the
   transport's action), token persistence handed to the caller, the supervisor
   states mapped to `ConnectionState`, callback invocation per CG-1 (await an
   awaitable; a raising callback is logged and never ends the session or
   starves other subscribers), and where diagnostics returned by `protocol/`
   are logged (owner decision N5). Vectors where a crisp answer exists (URL
   normalisation, back-off sequence, close-code → action) in
   `docs/spec/vectors/transport.json`.
2. `docs/spec/testing.md` — the test kit as a public API and a behaviour: what
   the fake Miniserver must simulate (by reference to the rules in
   `protocol.md`, `auth.md`, `transport.md` — state which rules it honours and
   which knobs deviate on purpose), its configuration knobs, corpus replay and
   the `{hash}` wildcard (CG-4, stated as a corpus-author rule), the pytest
   plugin pairing (owner decision N1: accepted as is), and the integration
   harness that ships in `aioloxone.testing` and is imported, never copied, by
   the integration (owner decision N2).
3. **CG-6 across every spec** (`docs/spec/*.md`, `docs/spec/controls/*.md`):
   each rule that rests on an unrun live check names the check id inline, or
   is `[I]` with a named helper. Fix the dangling 2009-base pointer at
   `protocol.md` around line 391 (the controls spec it points to must hold the
   rule, or the pointer goes). Report the count of annotated rules per file.
4. **Prompt clean-up for the implementers.** In `WP-A.6`, `WP-A.7`, `WP-A.13`,
   `WP-A.14`, `WP-A.15`, `WP-A.16` and their `queue/RUN-*.md`: remove every
   remaining reference-implementation pointer — the "reference map" / "Port
   from" blocks, file paths and `file:line` citations of the old project, "the
   fork's discipline", "fork #527", "bodies citing fork lines", semantics-table
   source cells that cite old code — and replace each with the spec section
   that now carries the rule (`docs/spec/transport.md §…`, `auth.md §…`) or a
   Loxone page. Add CG-3's rule to WP-A.15: the recorder always produces a
   redacted payload, with a test that fails when a personal field leaks. After
   your edit `grep -niE 'fork|d266d8e|pyloxone_api|custom_components/loxone|connection\.py|helpers\.py' `
   on those twelve files prints only the clean-room rule sentences that name
   what is forbidden; list what remains in the report.

**Out of scope:** any code or test, `docs/contract.md`, `schema/`, protected
files, the integration repository, `CHANGELOG.md`, rebuilding anything.

**Before reporting, run the full verification; everything must be green:**

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python scripts/check_coverage.py
uv run prek run --all-files
uv run python scripts/provenance/citations.py docs/spec
grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec
python3 -m json.tool --quiet docs/spec/vectors/*.json
```

**Report** (`docs/rework/reports/WP-R.2d.md`, committed and printed): rule count
per tag for the two new specs; old-code-only rules and their disposition; the
CG-6 annotation counts; the prompt clean-up with what remains per file; vector
inventory and how each group was computed; exact commands with results; what
R.3 needs first. Verify every commit hash you cite against `git log`. Do not
merge; leave `wp/R.2d-transport-testing-spec` for review with
`queue/REVIEW-template.md` plus the R.2 checks "no code, no old-project
identifiers" and "every rule has a non-code source".
