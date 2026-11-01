# Gate passed: contract reviewed by the owner (2026-11-01)

The owner reviewed `docs/contract.md` and `docs/corpus.md` after WP-A.2 was
merged (`607714c`). Decisions, recorded in `docs/contract.md` ("Decisions
from the owner's contract review") and `docs/rework/prompts/README.md` §5:

- `secured_details(uuid)` is a fourth contract operation (A.6/A.7 implement, additive).
- D7: token permission 4 (app), persisted, kept across reloads, killed on removal.
- No `send_raw` in v1; unverified sends go through `Command` with `verify=None`.
- D19: loxstudio captures may be anonymised into `tests/corpus/`, reviewed once per batch.

Chores bundled into A.16: untrack the seeded `__pycache__`; sync the
`AGENTS.md` repository map and `api-contract.md` (`subscribe_connection`
delivers `ConnectionChanged`).

Wave 2 (A.3, A.8) may start.
