# Contract gate list for WP-R

WP-R §5.2 keeps every API change in this rewrite additive and gated, "as the A.2
review did". This is the list for the next gate, collected by R.1: the §5.2 items,
owner decision N3 from §7.1, and two items R.1 found while auditing. Each row is
a **proposal** — the owner decides, an agent never applies a contract change.

Anchors are `main` at the R.1 base. `contract.py` line numbers are the merged A.2
session contract.

| id | proposal | shape of the change | compatibility note |
|---|---|---|---|
| CG-1 | Callbacks accept a coroutine function as well as a plain one: `cb: Callable[[StateValue], None \| Awaitable[None]]`, awaited when it returns an awaitable | widen the four `subscribe*` parameters (`contract.py:496-512`) and the transport that invokes them | additive for every existing caller (a plain function still satisfies the wider type); strict mypy users get a new error only if they pass a callable returning something else than `None` or an awaitable. Fixes REVIEW-A.2 finding 3, "async by convention" |
| CG-2 | `to_jsonable` rejects `set` and `frozenset` the way it rejects `bytes` | `contract.py:549` raises `LoxoneSerializationError` (or the contract's existing serialisation error) instead of emitting `list(obj)` | behaviour change only for payloads that were already non-deterministic: a set serialised in arbitrary order, so no consumer can depend on it. State it in the docstring and the CHANGELOG. Fixes REVIEW-A.2 finding 4 |
| CG-3 | One redaction hook: personal fields are marked in the model and one function produces a shareable payload | new `src/aioloxone/redaction.py` with `PERSONAL_FIELDS` (`serial_nr`, `project_name`, `location`, user names — see `structure/model.py:142-144`), `redacted_payload(...)` and `to_jsonable(obj, *, redact=...)` defaulting to `None`; `structure/model.py:323` keeps its method | additive: today `to_jsonable` emits the typed serial and project fields (night report N4, REVIEW-A.8 finding 3). The default keeps the current output, so nothing breaks until a caller asks for a shareable payload — the A.15 recorder and the integration's `diagnostics.py` are the two consumers named in §5.2 |
| CG-4 | N3: the corpus `{hash}` wildcard stays contract | keep `testing/corpus.py:347-350` as a schema-level rule (a secured-command entry's `wire` must address `jdev/sps/io/{uuid}` or use `{hash}`) and `server.py:141` as the matching placeholder, and cite `schema/corpus-v1.json` from `docs/spec/` | confirming, not changing. R.2 writes it as behaviour so a corpus author learns the rule from the spec and not from a validator message. The 9 shipped corpus entries already obey it (AUDIT.md, corpus claim) |
| CG-5 | Restate the reference mentions in the merged A.2 files: `contract.py` (one reference `file:line` citation, four prose mentions), `errors.py` (three mentions), `tests/corpus/*/meta.json` (three mentions, one with a reference `file:line`), `tests/fixtures/controls/A.9.json`, `A.11.json` | comments and note text only; no signature, no field, no behaviour | **needs an explicit nod** because it edits files a gate already approved. R-D1 says Exposed counts as Ported, which read literally would rebuild `contract.py` — the audit says these are sentences, not code, and asks for the narrower ruling (AUDIT.md, "Clean inputs that are not clean yet"). Until the owner rules, R.3 leaves them alone and the gate reports them |
| CG-6 | Record which live checks a spec rule depends on | not an API change: `docs/spec/` gains one line per rule naming its `LC-A.*` id, or `[I]` plus a named helper | protects the contract from the 41 unrun `LC-A.*` entries (§7.1): a rule resting on an unrun check is marked, so R.3 does not harden an assumption into the API |

## What this list deliberately does not contain

- Any renaming, any removed parameter, any changed default beyond CG-2.
  Breaking changes are out of WP-R (§5.2).
- The brightness `or`-chain fix (N7) and the other §5.1 defect fixes: they change
  what the library *sends* for an explicit 0 %, which is behaviour the spec owns,
  not the contract. They go through R.2/R.3 with a live check.
- The `set_timer`/`automatic` naming (N6) — prompts follow the shipped names, and
  that is R.5's work in the integration repository.

## Owner decisions (2026-11-01)

The owner accepted the list with the following rulings. Agents implement them
in R.3; nobody applies a contract change outside an R.3 lane.

| id | ruling | implemented by |
|---|---|---|
| CG-1 | **Accepted.** A callback may return an awaitable; the transport awaits it. An exception raised by a callback (sync or async) is logged by the transport and never ends the session or stops delivery to other subscribers. | R.3 lane `contract` (types), A.6/A.7 (invocation) |
| CG-2 | **Accepted.** `set`/`frozenset` raise the contract's serialisation error; docstring and CHANGELOG say so. | R.3 lane `contract` |
| CG-3 | **Accepted, one change:** `redact=` defaults to off for general callers, but the two named consumers must always redact — the A.15 recorder (library) and the integration's `diagnostics.py` (B.29). Their package prompts carry it as a rule with a test that fails when a personal field leaks. | R.3 lane `contract`; A.15, B.29 prompts |
| CG-4 | **Accepted** (confirming): the `{hash}` wildcard is contract; `docs/spec/` states it as behaviour. | R.2d (spec text), R.3 lane `testing` (keeps it) |
| CG-5 | **Middle route.** `errors.py`, `tests/corpus/*/meta.json` and the fixtures `A.9.json`/`A.11.json`: restate only the sentences that mention the reference implementation (interface and data, no rebuild). `contract.py`: every public signature, dataclass field and name stays; its **implementation** (`to_jsonable`, helpers, validation) is rebuilt by a clean-room R.3 agent, together with CG-1–CG-3, which change that code anyway. | R.3 lane `contract` |
| CG-6 | **Accepted.** Every spec rule that rests on an unrun live check names the check id, or is `[I]` with a named helper. | R.2d (all specs) |

## Owner ruling on the CG-G10 list (2026-11-04)

The CG-F12 list was superseded by `docs/spec/contract-pending.md` (CG-G10-1 …
CG-G10-14, WP-G.10). The owner accepted every default there; contract v1 is
ruled unreleased, so its meaning changes are v1 corrections; the opt-in
`structure_check_interval` (CG-G10-11) stays on hold. Applying the texts to
`docs/contract.md` and the interface snapshot is WP-H.1.

## Item from work package P.6 (2026-12-05), ruled 2026-12-06

`docs/spec/contract-pending.md` §CG-P6-1 proposed three things. It replaces
the contract's §"Callback rule" so that the sentence matches the CG-1
ruling above, and states that a callback may await its own session. It
also states what `close()` does from a callback and under cancellation.
No name or signature moves.

**Owner ruling, 2026-12-06:** Q1 keep CG-1 (sync and async callbacks; any
awaitable a callback returns is awaited; a failing callback is logged and
never ends the session). Q2 a cancelled `close()` drops the undelivered
events, the final `CLOSED` included, and re-raises the cancellation. Q3 an
unbounded subscriber queue, no new `SessionStats` field. Q4 apply the
proposed text to `docs/contract.md` as a v1 correction: done in the P.6
build.
